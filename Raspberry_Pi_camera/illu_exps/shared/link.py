"""One paired TLS session. A single in-flight JPEG and a numbered reply."""
import hashlib
import json
import secrets
import ssl
import struct
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from getpass import getpass
from pathlib import Path

from control import check_vector

LENGTH = struct.Struct("!I")
JPEG_LIMIT = 2 * 1024 * 1024


def read(sock, n):
    data = bytearray()
    while len(data) < n:
        chunk = sock.recv(min(n-len(data),65536))
        if not chunk:
            raise ConnectionError("Connection closed")
        data.extend(chunk)
    return bytes(data)


def send(sock, obj):
    data = json.dumps(obj, allow_nan=False).encode()
    sock.sendall(LENGTH.pack(len(data))+data)


def receive(sock):
    size, = LENGTH.unpack(read(sock,4))
    if not 0 < size <= 4096:
        raise ValueError("Bad control message length")
    obj = json.loads(read(sock,size))
    if not isinstance(obj,dict):
        raise ValueError("Expected control object")
    return obj


def fingerprint(der):
    h = hashlib.sha256(der).hexdigest()[:24].upper()
    return " ".join(h[i:i+4] for i in range(0,len(h),4))


def certificate():
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "Pi illumination")])
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now-timedelta(minutes=1)).not_valid_after(now+timedelta(hours=12))
            .sign(key, hashes.SHA256()))
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    password = secrets.token_bytes(24).hex().encode()
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp)/"pair.pem"
        p.write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,
                      serialization.BestAvailableEncryption(password))+cert.public_bytes(serialization.Encoding.PEM))
        ctx.load_cert_chain(str(p),password=password)
    return ctx, fingerprint(cert.public_bytes(serialization.Encoding.DER))


def pair(raw, mode, pin=None, code=None):
    # Pin the ephemeral server certificate out of band before sending any data.
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    conn = ctx.wrap_socket(raw)
    try:
        digest = fingerprint(conn.getpeercert(binary_form=True))
        if pin is None:
            print("PC fingerprint",digest)
            if input("Check the PC screen. Type yes only if identical: ").strip().lower() != "yes":
                raise ValueError("Pairing cancelled")
        elif not secrets.compare_digest(pin,digest):
            raise ValueError("Wrong PC certificate")
        if code is None:
            # Windows getpass reads the console even when stdin is a pipe.
            read_code = getpass if sys.stdin.isatty() else input
            code = read_code("PC pairing code: ").strip()
        send(conn, dict(code=code,mode=mode))
        if receive(conn) != {"ready": mode}:
            raise ValueError("Pairing failed. Check code and experiment.")
        return conn
    except BaseException:
        conn.close()
        raise


def request(sock, n, jpeg, old, cfg):
    send(sock,dict(frame=n,size=len(jpeg),old=old,config=cfg))
    sock.sendall(jpeg)
    reply = receive(sock)
    if reply.get("frame") != n:
        raise ValueError("Out-of-order PWM response")
    return check_vector(reply["pwm"],cfg["maximum"]),reply["means"],reply["flags"]


def authenticate(conn, mode, code):
    conn.settimeout(120)
    hello = receive(conn)
    if hello.get("mode") != mode or not secrets.compare_digest(hello.get("code",""),code):
        send(conn,{"ready":False})
        raise ValueError("Pairing failed. Use matching experiments and code.")
    send(conn,{"ready":mode})
    conn.settimeout(15)


def get_frame(conn, n):
    msg = receive(conn)
    if msg.get("frame") != n or type(msg.get("size")) != int or not 0 < msg["size"] <= JPEG_LIMIT:
        raise ValueError("Invalid frame number or size")
    return msg, read(conn,msg["size"])
