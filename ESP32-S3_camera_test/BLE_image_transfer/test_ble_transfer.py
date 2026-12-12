"""Offline tests for the BLE image protocol; no camera or Bluetooth needed."""
import contextlib
import asyncio
import io
import struct
import tempfile
import unittest
from unittest.mock import AsyncMock, patch
import zlib
from pathlib import Path

from PIL import Image
from receive_image import CONTROL, DATA, STATUS, STATUS_FORMAT, capture_continuously, capture_session, receive_frame, save_frame


class FakeCamera:
    def __init__(self, frame, width, height, *, bad_crc=False, fast=False, truncate=False):
        self.frame = frame
        self.width = width
        self.height = height
        self.crc = zlib.crc32(frame) ^ (1 if bad_crc else 0)
        self.offset = 0
        self.first_chunk_read = False
        self.requests = []
        self.fast = fast
        self.truncate = truncate
        self.chunk_size = 16

    async def write_gatt_char(self, uuid, data, response=False):
        assert uuid == CONTROL and response
        self.requests.append(bytes(data))
        if data[:1] in (b"R", b"L"):
            self.offset = struct.unpack("<I", data[1:])[0]
            self.chunk_size = 244 if data[:1] == b"L" and not self.truncate else 16
            self.first_chunk_read = True

    async def read_gatt_char(self, uuid):
        if uuid == STATUS:
            return STATUS_FORMAT.pack(2, 2 if self.fast else 1, self.width, self.height, len(self.frame), self.crc)
        assert uuid == DATA
        if self.first_chunk_read:
            self.first_chunk_read = False
            return b"\xff\xff\xff\xff"
        return struct.pack("<I", self.offset) + self.frame[self.offset:self.offset + self.chunk_size]


class TransferTests(unittest.IsolatedAsyncioTestCase):
    async def test_larger_chunks_preserve_frame_and_reduce_requests(self):
        frame = bytes(range(250)) * 2
        client = FakeCamera(frame, 25, 10, fast=True)
        with contextlib.redirect_stdout(io.StringIO()):
            result, width, height = await receive_frame(client)
        self.assertEqual((result, width, height), (frame, 25, 10))
        self.assertEqual([req[:1] for req in client.requests], [b'C', b'L', b'L', b'L'])

    async def test_truncated_long_read_falls_back_to_legacy_chunks(self):
        frame = bytes(range(100))
        client = FakeCamera(frame, 10, 5, fast=True, truncate=True)
        with contextlib.redirect_stdout(io.StringIO()):
            result, _, _ = await receive_frame(client)
        self.assertEqual(result, frame)
        self.assertEqual([req[:1] for req in client.requests[:3]], [b'C', b'L', b'R'])

    async def test_continuous_capture_retries_connection_failure(self):
        args = type('Args', (), {'output': Path('unused')})()
        session = AsyncMock(side_effect=[RuntimeError('disconnected'), asyncio.CancelledError()])
        with patch('receive_image.capture_session', session), \
             patch('receive_image.asyncio.sleep', new_callable=AsyncMock) as sleep, \
             contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(asyncio.CancelledError):
                await capture_continuously(args, None, None, ConnectionError)
        self.assertEqual(session.await_count, 2)
        sleep.assert_awaited_once_with(3)

    async def test_session_reuses_connection_and_saves_multiple_frames(self):
        args = type('Args', (), {'output': Path('unused'), 'timeout': 5})()
        class Client:
            connections = 0
            def __init__(self, device, timeout):
                Client.connections += 1
            async def __aenter__(self):
                return self
            async def __aexit__(self, *args):
                pass
        receive = AsyncMock(side_effect=[(b'one', 1, 1), (b'two', 1, 1), asyncio.CancelledError()])
        with patch('receive_image.find_camera', new=AsyncMock(return_value='camera')), \
             patch('receive_image.receive_frame', receive), \
             patch('receive_image.save_frame', side_effect=[Path('one.png'), Path('two.png')]) as save, \
             patch('receive_image.asyncio.sleep', new_callable=AsyncMock), \
             contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(asyncio.CancelledError):
                await capture_session(args, None, Client)
        self.assertEqual(Client.connections, 1)
        self.assertEqual([call.args[0] for call in save.call_args_list], [b'one', b'two'])

    async def test_receive_reassembles_and_saves_verified_image(self):
        frame = bytes(range(20))
        client = FakeCamera(frame, 5, 2)
        with contextlib.redirect_stdout(io.StringIO()):
            result, width, height = await receive_frame(client)
        self.assertEqual(result, frame)
        self.assertEqual((width, height), (5, 2))
        self.assertEqual(client.requests, [b"C", b"R" + struct.pack("<I", 0), b"R" + struct.pack("<I", 16)])
        with tempfile.TemporaryDirectory() as temp:
            saved = save_frame(result, width, height, Path(temp))
            self.assertTrue(saved.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))

    async def test_corrupted_frame_is_rejected(self):
        client = FakeCamera(bytes(range(20)), 5, 2, bad_crc=True)
        with contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(ValueError, "checksum mismatch"):
                await receive_frame(client)

    async def test_invalid_dimensions_are_rejected(self):
        client = FakeCamera(bytes(range(20)), 7, 2)
        with self.assertRaisesRegex(ValueError, "dimensions"):
            await receive_frame(client)

    async def test_missing_chunk_times_out(self):
        class StaleCamera(FakeCamera):
            async def read_gatt_char(self, uuid):
                if uuid == DATA:
                    return b"\xff\xff\xff\xff"
                return await super().read_gatt_char(uuid)

        client = StaleCamera(bytes(range(20)), 5, 2)
        with self.assertRaisesRegex(TimeoutError, "offset"):
            await receive_frame(client, chunk_timeout=0.03)

    async def test_rgb565_primary_colors(self):
        with tempfile.TemporaryDirectory() as temp:
            saved = save_frame(bytes.fromhex("f80007e0001f"), 3, 1, Path(temp))
            with Image.open(saved) as image:
                self.assertEqual(list(image.getdata()), [(255, 0, 0), (0, 255, 0), (0, 0, 255)])


if __name__ == "__main__":
    unittest.main()
