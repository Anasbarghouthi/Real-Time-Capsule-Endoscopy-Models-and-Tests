"""Shared one-way, packetized JPEG link for two ADALM-Pluto radios."""

import struct
import time
from collections import OrderedDict
from zlib import crc32

import numpy as np


URI = "ip:192.168.2.1"
SAMPLE_RATE = 2_000_000
SPS = 4  # Samples per bit. The phase discriminator below sums four products.
CHUNK = 256
MAX_BYTES = 2_000_000
GROUP = 8
PARITY = 0x8000
HEADER = struct.Struct(">IIIIH")  # session, frame, JPEG bytes, image CRC, index
CHECK = struct.Struct(">I")
PACKET = HEADER.size + CHUNK + CHECK.size
SYNC = bytes.fromhex("d391c5a7b0832df4a9ce592c18f6")
SYNC_SIGNS = np.unpackbits(np.frombuffer(SYNC, np.uint8)).astype(np.float32) * 2 - 1
SYNC_FILTER = (SYNC_SIGNS - SYNC_SIGNS.mean()) / len(SYNC_SIGNS)
PREAMBLE = b"\xaa" * 12 + SYNC
GUARD = 96
BURST = 8
SLOT = (len(PREAMBLE) + PACKET) * 8 * SPS + GUARD * 2
LEVELS = (12000 * np.exp(1j * np.arange(8) * np.pi / 4)).astype(np.complex64)


def open_radio(uri, frequency, *, transmit=False, gain=-30):
    try:
        import adi
    except (ImportError, OSError) as exc:
        raise RuntimeError(f"Install native libiio and pyadi-iio. {exc}") from exc
    radio = adi.Pluto(uri=uri)
    radio.sample_rate = SAMPLE_RATE
    if transmit:
        radio.tx_enabled_channels = [0]
        radio.tx_hardwaregain_chan0 = gain
        radio.tx_lo = frequency
        radio.tx_rf_bandwidth = 1_500_000
        radio.tx_cyclic_buffer = False
    else:
        radio.rx_enabled_channels = [0]
        radio.rx_lo = frequency
        radio.rx_rf_bandwidth = 1_500_000
        radio.gain_control_mode_chan0 = "slow_attack"
        radio.rx_buffer_size = 65536
    return radio


def packets(jpeg, session, frame):
    if not 0 < len(jpeg) <= MAX_BYTES:
        raise ValueError(f"JPEG size must be 1 to {MAX_BYTES} bytes")
    checksum = crc32(jpeg)
    result = []

    def add(index, payload):
        raw = HEADER.pack(session, frame, len(jpeg), checksum, index) + payload
        result.append(raw + CHECK.pack(crc32(raw)))

    chunks = [jpeg[i:i + CHUNK].ljust(CHUNK, b"\0") for i in range(0, len(jpeg), CHUNK)]
    for i, chunk in enumerate(chunks):
        add(i, chunk)
    # Put parity after the data so that short dropouts need not erase both.
    for start in range(0, len(chunks), GROUP):
        group = chunks[start:start + GROUP]
        parity = np.frombuffer(b"".join(group), np.uint8).reshape(-1, CHUNK)
        add(PARITY | (start // GROUP), np.bitwise_xor.reduce(parity, axis=0).tobytes())
    return result


def bursts(jpeg, session, frame, repeats):
    """Fixed-size buffers. Continuous-phase binary FSK, ±250 kHz at 2 MS/s."""
    parts = packets(jpeg, session, frame)
    for repeat in range(repeats):
        ordered = parts if repeat % 2 == 0 else parts[::-1]
        for start in range(0, len(parts), BURST):
            batch = ordered[start:start + BURST]
            raw = b"".join(PREAMBLE + part for part in batch)
            bits = np.unpackbits(np.frombuffer(raw, np.uint8)).reshape(len(batch), -1)
            steps = np.repeat(bits.astype(np.int8) * 2 - 1, SPS, axis=1)
            phase = np.cumsum(steps, axis=1, dtype=np.int32) & 7
            samples = np.zeros((BURST, SLOT), dtype=np.complex64)
            samples[:len(batch), GUARD:-GUARD] = LEVELS[phase]
            yield samples.ravel()


class Demodulator:
    """Keep incomplete packets across rx() calls and estimate carrier bias per packet."""

    def __init__(self):
        self.tail = np.empty(0, np.complex64)
        self.bad = 0

    def feed(self, samples):
        iq = np.concatenate((self.tail, np.asarray(samples, dtype=np.complex64)))
        needed = (len(SYNC) + PACKET) * 8 * SPS
        # Include the sample preceding sync for the phase discriminator.
        n = len(iq) - needed
        self.tail = iq[max(0, n):].copy()
        if n <= 0:
            return
        delta = iq[1:] * iq[:-1].conj()
        symbols = np.angle(delta[:-3] + delta[1:-2] + delta[2:-1] + delta[3:])
        # Correlate at all four sampling phases, then choose local timing peaks.
        # Idle RF noise has nearly uniform phase over ±pi. Limit its influence
        # on correlation without clipping the actual payload discriminator.
        clipped = np.clip(symbols, -1.15, 1.15)
        scores = np.empty(n, np.float32)
        for phase in range(min(n, SPS)):
            out = scores[phase::SPS]
            out[:] = np.correlate(clipped[phase::SPS], SYNC_FILTER, "valid")[:len(out)]
        hits = np.flatnonzero(scores > 0.54)
        if not len(hits):
            return
        for group in np.split(hits, np.where(np.diff(hits) > SPS)[0] + 1):
            for pos in group[np.argsort(-scores[group])]:
                signal = symbols[pos:pos + needed:SPS]
                bias = (signal[:len(SYNC_SIGNS)] - SYNC_SIGNS * (np.pi / 4)).mean()
                raw = np.packbits(signal[len(SYNC_SIGNS):] > bias).tobytes()
                if crc32(raw[:-4]) == CHECK.unpack(raw[-4:])[0]:
                    yield raw[:-4]
                    break
            else:
                self.bad += 1


class Receiver:
    """Bounded reassembly with one lost packet recoverable per eight data packets."""

    def __init__(self):
        self.modem = Demodulator()
        self.pending = OrderedDict()
        self.done = OrderedDict()
        self.valid = self.expired = self.recovered = self.failed = 0
        self.progress = None
        self.last_packet = None

    def expire(self, now):
        while self.pending and now - next(iter(self.pending.values()))[0] > 5:
            self.pending.popitem(last=False)
            self.expired += 1
        if not self.pending:
            self.progress = None

    def feed(self, samples):
        now = time.monotonic()
        self.expire(now)
        for raw in self.modem.feed(samples):
            session, frame, size, checksum, index = HEADER.unpack_from(raw)
            if not 0 < size <= MAX_BYTES:
                continue
            count = (size + CHUNK - 1) // CHUNK
            group = index ^ PARITY if index & PARITY else index // GROUP
            if group * GROUP >= count or (index < PARITY and index >= count):
                continue
            self.valid += 1
            self.last_packet = now
            key = (session, frame, size, checksum)
            if key in self.done:
                continue
            _, pieces, total = self.pending.pop(key, (now, {}, 0))
            if index not in pieces:
                pieces[index] = raw[HEADER.size:]
                total += int(index < PARITY)
                parity = PARITY | group
                if parity in pieces:
                    indices = range(group * GROUP, min(count, (group + 1) * GROUP))
                    missing = [i for i in indices if i not in pieces]
                    if len(missing) == 1:
                        data = np.frombuffer(pieces[parity], np.uint8).copy()
                        for i in indices:
                            if i in pieces:
                                data ^= np.frombuffer(pieces[i], np.uint8)
                        pieces[missing[0]] = data.tobytes()
                        total += 1
                        self.recovered += 1
            self.progress = (frame, total, count)
            if total < count:
                self.pending[key] = (now, pieces, total)
                if len(self.pending) > 8:
                    self.pending.popitem(last=False)
                    self.expired += 1
                continue
            jpeg = b"".join(pieces[i] for i in range(count))[:size]
            if crc32(jpeg) != checksum:
                self.failed += 1
                continue
            self.done[key] = True
            if len(self.done) > 128:
                self.done.popitem(last=False)
            yield session, frame, jpeg
