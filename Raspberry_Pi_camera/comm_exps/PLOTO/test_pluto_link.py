"""Run with python -m unittest -v test_pluto_link. No SDR or camera required."""

import tempfile
import threading
import unittest
from pathlib import Path
from queue import SimpleQueue
from unittest.mock import Mock, patch

import numpy as np
from PIL import Image

from Laptop_code import pluto_link as link
from Laptop_code.laptop_receiver import save_image
from Respberry_code import pi_transmitter
from Respberry_code import pluto_link as tx_link


class LinkTests(unittest.TestCase):
    def test_deployed_modems_match(self):
        self.assertEqual(Path(link.__file__).read_bytes(), Path(tx_link.__file__).read_bytes())

    def setUp(self):
        self.rng = np.random.default_rng(217)
        self.data = self.rng.bytes(4675)
        self.rx = link.Receiver()

    def waveform(self, repeats=1):
        return np.concatenate(list(link.bursts(self.data, 123, 42, repeats)))

    def decode(self, samples, block=65536):
        return [item for pos in range(0, len(samples), block)
                for item in self.rx.feed(samples[pos:pos + block])]

    def test_frequency_error_noise_timing_skew_and_repeats(self):
        samples = self.waveform(2)
        t = np.arange(samples.size)
        samples = np.interp(t * 1.000032 + 0.36, t, samples)
        samples *= np.exp(0.26j * t)
        samples += 450 * (self.rng.normal(size=len(t)) + 1j * self.rng.normal(size=len(t)))
        self.assertEqual(self.decode(samples, 12563), [(123, 42, self.data)])

    def test_recover_one_corrupt_chunk(self):
        samples = self.waveform()
        offset = 2 * link.SLOT + link.GUARD + 4000
        samples[offset:offset + 80] = 0
        self.assertEqual(self.decode(samples), [(123, 42, self.data)])
        self.assertEqual(self.rx.recovered, 1)
        self.assertGreater(self.rx.modem.bad, 0)

    def test_two_missing_chunks_expire_without_output(self):
        samples = self.waveform()
        samples[:2 * link.SLOT] = 0
        self.assertEqual(self.decode(samples), [])
        self.rx.expire(self.rx.last_packet + 6)
        self.assertEqual(self.rx.expired, 1)

    def test_noise_only(self):
        samples = self.rng.normal(size=300000) + 1j * self.rng.normal(size=300000)
        self.assertEqual(self.decode(samples), [])
        self.assertEqual(self.rx.valid, 0)
        self.assertLess(self.rx.modem.bad, 3)

    def test_image_checksum_rejects_mixed_payload(self):
        parts = link.packets(self.data, 1, 2)
        raw = bytearray(parts[0][:-4])
        raw[-1] ^= 1
        parts[0] = bytes(raw) + link.CHECK.pack(link.crc32(raw))
        with patch.object(link, "packets", return_value=parts):
            self.assertEqual(self.decode(self.waveform()), [])
        self.assertEqual(self.rx.failed, 1)

    @patch.object(pi_transmitter, "sleep")
    def test_sender_to_laptop_file(self, _sleep):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            image = Image.fromarray(self.rng.integers(256, size=(240, 320, 3), dtype=np.uint8))
            original = folder / "test.jpg"
            image.save(original, quality=75)
            queue = SimpleQueue()
            queue.put(original)
            queue.put(None)
            radio = Mock()
            pi_transmitter.transmit(radio, queue, threading.Event(), 2)
            iq = np.concatenate([call.args[0] for call in radio.tx.call_args_list])
            (session, frame, jpeg), = self.decode(iq)
            name, preview = save_image(folder, session, frame, jpeg)
            self.assertEqual(preview.size, image.size)
            self.assertEqual((folder / name).read_bytes(), original.read_bytes())
            with self.assertRaises(OSError):
                save_image(folder, session, 2, b"invalid")
            self.assertEqual(len(list(folder.glob("*.jpg"))), 2)


if __name__ == "__main__":
    unittest.main()
