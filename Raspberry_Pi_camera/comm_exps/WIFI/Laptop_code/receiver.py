"""One paired camera per listener. Each successful start creates a new session."""

import io
import secrets
import socket
import ssl
import struct
import tempfile
import threading
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import NamedTuple

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from PIL import Image, ImageDraw

if __package__:
    from .detector import DEFAULT_MODEL, Detector
else:
    from detector import DEFAULT_MODEL, Detector

HEADER = struct.Struct("!16sQI")
MAX_BYTES = 16 * 1024 * 1024
BOOST_SECONDS = 3.0


class Frame(NamedTuple):
    preview: Image.Image
    count: int
    timestamp: float
    fps: float
    size: int
    name: str
    confidence: float | None
    boost: bool


def mark_boxes(preview, detections):
    draw = ImageDraw.Draw(preview)
    for detection in detections:
        box = detection["box"]
        x, y = box["x"] * preview.width, box["y"] * preview.height
        draw.rectangle((x, y, x + box["width"] * preview.width,
                        y + box["height"] * preview.height), outline="#ffb452", width=3)


def session_certificate():
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "Pi camera receiver")])
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=1)).not_valid_after(now + timedelta(days=1))
            .sign(key, hashes.SHA256()))
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    pem = serialization.Encoding.PEM
    password = secrets.token_hex(24).encode()
    with tempfile.TemporaryDirectory() as tmp:
        pair = Path(tmp) / "session.pem"
        pair.write_bytes(key.private_bytes(pem, serialization.PrivateFormat.PKCS8,
                                          serialization.BestAvailableEncryption(password))
                         + cert.public_bytes(pem))
        context.load_cert_chain(str(pair), password=password)
    fingerprint = cert.fingerprint(hashes.SHA256()).hex().upper()
    return context, " ".join(fingerprint[i:i+4] for i in range(0, 20, 4))


def read_exact(conn, length):
    data = bytearray()
    while len(data) < length:
        block = conn.recv(min(length - len(data), 65536))
        if not block:
            if data:
                raise ConnectionError("Incomplete transfer")
            raise EOFError
        data.extend(block)
    return bytes(data)


def save_jpeg(path, jpeg):
    """Validate before publishing. A retry after a lost reply is idempotent."""
    if path.exists():
        if path.read_bytes() != jpeg:
            raise ValueError("Frame ID already used for different data")
        return None
    with Image.open(io.BytesIO(jpeg), formats=["JPEG"]) as source:
        if source.width * source.height > 20_000_000:
            raise ValueError("Image exceeds 20 megapixels")
        source.load()
        source.thumbnail((840, 600))
        preview = source.convert("RGB")
    pending = path.with_suffix(".part")
    try:
        pending.write_bytes(jpeg)
        pending.replace(path)
    finally:
        pending.unlink(missing_ok=True)
    return preview


class Receiver(threading.Thread):
    def __init__(self, address, directory, detector=None, *, version=DEFAULT_MODEL):
        super().__init__(daemon=True)
        self.detector = Detector(version) if detector is None else detector
        self.ready = threading.Event()
        self.model_name = ""
        self.error = None
        self.boost_run = None
        self.boost_until = 0.0
        self.context, self.fingerprint = session_certificate()
        self.code = f"{secrets.randbelow(100_000_000):08d}"
        self.folder = Path(directory) / datetime.now().strftime("wifi_%Y%m%d_%H%M%S_%f")
        self.status = "Loading polyp detector…"
        self.saved = 0
        self.latest = None
        self.stopping = threading.Event()
        self.active = None
        self.listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            self.listener.bind(address)
            self.listener.settimeout(0.25)
            self.address = self.listener.getsockname()
            self.folder.mkdir(parents=True)
        except Exception:
            self.listener.close()
            raise

    def stop(self):
        self.stopping.set()
        self.detector.cancel()
        conn = self.active
        if conn is not None:
            try:
                conn.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def receive(self, conn, ip):
        self.status = f"Pairing with {ip}"
        conn.settimeout(90)
        if not secrets.compare_digest(read_exact(conn, 8), self.code.encode("ascii")):
            conn.sendall(b"-")
            self.stopping.wait(1)
            raise ValueError("Incorrect pairing code")
        conn.sendall(b"+")
        self.status = f"Connected to {ip}"
        times = deque(maxlen=20)
        while not self.stopping.is_set():
            run, number, size = HEADER.unpack(read_exact(conn, HEADER.size))
            if not 0 < size <= MAX_BYTES:
                conn.sendall(b"-")
                raise ValueError("Invalid image size")
            jpeg = read_exact(conn, size)
            path = self.folder / f"{run.hex()}_{number:06d}.jpg"
            try:
                preview = save_jpeg(path, jpeg)
            except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
                conn.sendall(b"-")
                raise ValueError(f"Save failed. {exc}") from exc
            if preview is not None:
                try:
                    detections = self.detector(path)
                    mark_boxes(preview, detections)
                except Exception as exc:
                    if not self.stopping.is_set():
                        try:
                            conn.sendall(b"E")
                        except OSError:
                            pass
                    raise RuntimeError(f"JPEG saved, inference failed. {exc}") from exc
                now = time.monotonic()
                if detections:
                    self.boost_run = run
                    self.boost_until = now + BOOST_SECONDS
                boost = run == self.boost_run and now < self.boost_until
                self.saved += 1
                times.append(now)
                fps = (len(times) - 1) / max(0.000001, times[-1] - times[0])
                confidence = detections[0]["confidence"] if detections else None
                self.latest = Frame(preview, self.saved, now, fps, size, path.name, confidence, boost)
            # A lost acknowledgement may cause a retry. Avoid a second inference
            # or extending the hold time for an already saved frame.
            boost = run == self.boost_run and time.monotonic() < self.boost_until
            conn.sendall(b"B" if boost else b"+")

    def run(self):
        try:
            self.model_name = self.detector.start()
            if self.stopping.is_set():
                return
            self.listener.listen(2)
            self.status = "Waiting for Pi"
            self.ready.set()
            while not self.stopping.is_set():
                try:
                    raw, (ip, _) = self.listener.accept()
                except socket.timeout:
                    continue
                try:
                    with raw, self.context.wrap_socket(raw, server_side=True,
                                                       do_handshake_on_connect=False) as conn:
                        self.active = conn
                        if self.stopping.is_set():
                            break
                        conn.settimeout(8)
                        conn.do_handshake()
                        self.receive(conn, ip)
                except EOFError:
                    self.status = "Waiting for Pi"
                except (ValueError, OSError) as exc:
                    self.status = f"{exc} • Waiting for Pi"
                finally:
                    self.active = None
        except Exception as exc:
            if not self.stopping.is_set():
                self.error = str(exc)
        finally:
            self.listener.close()
            self.detector.close()
            self.status = "Detector unavailable" if self.error else "Stopped"
