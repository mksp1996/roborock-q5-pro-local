"""Offline regression tests, including a simulated LAN vacuum."""
import asyncio
import importlib.util
import json
from pathlib import Path
import struct
import unittest

SPEC = importlib.util.spec_from_file_location(
    "local_protocol", Path(__file__).parents[1] / "custom_components/roborock_q5_local/protocol.py"
)
p = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(p)
KEY = "test-key-1234567"  # fictitious, 16 ASCII characters


class Frames(unittest.TestCase):
    def test_roundtrip(self):
        data = b'{"test":1}'
        frame = p.pack_frame(KEY, 4, 33, 99, 1740000000, data)
        self.assertEqual(struct.unpack(">I", frame[:4])[0], len(frame) - 4)
        self.assertEqual(p.unpack_frame(KEY, frame[4:]), (4, 33, data))

    def test_checksum(self):
        frame = bytearray(p.pack_frame(KEY, 4, 33, 99, 1740000000, b"example"))
        frame[-6] ^= 1
        with self.assertRaises(p.InvalidResponse):
            p.unpack_frame(KEY, bytes(frame[4:]))

    def test_wrong_key(self):
        frame = p.pack_frame(KEY, 4, 33, 99, 1740000000, b"example")
        with self.assertRaises(p.InvalidResponse):
            p.unpack_frame("abcdefghijklmnop", frame[4:])

    def test_hello(self):
        frame = p.pack_frame(KEY, 0, 1, 0, 0)
        self.assertEqual(len(frame), 25)
        self.assertEqual(p.unpack_frame(KEY, frame[4:]), (0, 1, None))

    def test_bad_version(self):
        with self.assertRaises(p.InvalidResponse):
            p.unpack_frame(KEY, b"B01" + bytes(18))


class LanClient(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.calls = []
        self.server = await asyncio.start_server(self.handle, "127.0.0.1", 0)
        port = self.server.sockets[0].getsockname()[1]
        self.client = p.LocalClient("127.0.0.1", KEY, port, timeout=1)

    async def asyncTearDown(self):
        self.server.close()
        await self.server.wait_closed()

    async def handle(self, reader, writer):
        try:
            protocol, seq, _ = await self.client._read(reader)
            assert protocol == 0
            writer.write(p.pack_frame(KEY, 1, seq, 3, 1740000000))
            await writer.drain()
            protocol, _, data = await self.client._read(reader)
            assert protocol == 4
            request = json.loads(json.loads(data)["dps"]["101"])
            self.calls.append(request["method"])
            reply = {"id": request["id"], "result": [{"battery": 100, "state": 8}]}
            if request["method"] == "error":
                reply = {"id": request["id"], "error": {"code": -1}}
            elif request["method"] == "app_start":
                reply["result"] = ["ok"]
            # Ignore a different request ID, and support fragmented TCP frames.
            stray = {"id": request["id"] + 1, "result": ["wrong"]}
            for item in (stray, reply):
                data = json.dumps({"dps": {"102": json.dumps(item)}}).encode()
                message = p.pack_frame(KEY, 4, 7, 3, 1740000000, data)
                writer.write(message[:5])
                await writer.drain()
                writer.write(message[5:])
                await writer.drain()
        finally:
            writer.close()
            await writer.wait_closed()

    async def test_get_status(self):
        self.assertEqual(await self.client.status(), {"battery": 100, "state": 8})

    async def test_control(self):
        self.assertEqual(await self.client.call("app_start"), "ok")
        self.assertEqual(self.calls, ["app_start"])

    async def test_command_error(self):
        with self.assertRaises(p.CommandRejected):
            await self.client.call("error")

    async def test_concurrent_commands(self):
        await asyncio.gather(self.client.status(), self.client.call("app_start"))
        self.assertEqual(len(self.calls), 2)

    async def test_server_unavailable(self):
        self.server.close()
        await self.server.wait_closed()
        with self.assertRaises(p.ConnectionFailed):
            await self.client.status()


class UpstreamLanClient(unittest.IsolatedAsyncioTestCase):
    """Use python-roborock's real wire codec as the independent peer."""

    async def asyncSetUp(self):
        self.mode = b"L01"
        self.cross_version_hello = False
        self.reject_rpc = False
        self.hello_versions = []
        self.requests = []
        self.server = await asyncio.start_server(self.handle, "127.0.0.1", 0)
        self.client = p.LocalClient("127.0.0.1", KEY, self.server.sockets[0].getsockname()[1], timeout=0.3)

    async def asyncTearDown(self):
        self.server.close()
        await self.server.wait_closed()

    async def handle(self, reader, writer):
        from roborock.protocol import MessageParser
        from roborock.roborock_message import RoborockMessage
        try:
            raw = await self.client._read_body(reader)
            version, seq, nonce_value, timestamp, protocol = p.HEADER.unpack_from(raw)
            hello = RoborockMessage(version=version, protocol=protocol, seq=seq,
                                    random=nonce_value, timestamp=timestamp)
            # Upstream's parser does not round-trip its own empty hello
            # in all versions; compare the exact wire bytes instead.
            self.assertEqual(struct.pack(">I", len(raw)) + raw,
                             MessageParser.build(hello, local_key=KEY))
            self.hello_versions.append(hello.version)
            if hello.version != self.mode and not self.cross_version_hello:
                return
            nonce = 23456
            def encode(protocol, seq, payload=None):
                return MessageParser.build(
                    RoborockMessage(version=self.mode, protocol=protocol, seq=seq,
                                    random=nonce, timestamp=1740000000, payload=payload),
                    local_key=KEY, connect_nonce=hello.random, ack_nonce=nonce)
            writer.write(encode(1, hello.seq))
            await writer.drain()
            raw = await self.client._read_body(reader)
            request_message = MessageParser.parse(
                raw, local_key=KEY, connect_nonce=hello.random, ack_nonce=nonce)[0][0]
            request = json.loads(json.loads(request_message.payload)["dps"]["101"])
            self.requests.append(request["method"])
            reply = {"id": request["id"], "result": [{"battery": 99, "state": 8}]}
            if self.reject_rpc:
                return
            payload = json.dumps({"dps": {"102": json.dumps(reply)}}).encode()
            writer.write(encode(5, 7, payload))
            await writer.drain()
        finally:
            writer.close()
            await writer.wait_closed()

    async def test_l01_fallback_and_cache(self):
        self.assertEqual(await self.client.status(), {"battery": 99, "state": 8})
        self.assertEqual(self.hello_versions, [b"1.0", b"L01"])
        await self.client.status()
        self.assertEqual(self.hello_versions, [b"1.0", b"L01", b"L01"])

    async def test_l01_response_to_v1_hello(self):
        self.cross_version_hello = True
        await self.client.status()
        self.assertEqual(self.hello_versions, [b"1.0"])
        self.assertEqual(self.client._version, b"L01")

    async def test_v1_real_codec(self):
        self.mode = b"1.0"
        await self.client.status()
        self.assertEqual(self.hello_versions, [b"1.0"])

    async def test_control_not_replayed(self):
        await self.client.status()
        self.reject_rpc = True
        with self.assertRaises(p.ConnectionFailed):
            await self.client.call("app_start")
        self.assertEqual(self.requests, ["get_status", "app_start"])

    def test_l01_rejects_wrong_nonce(self):
        frame = p.pack_frame(KEY, 5, 4, 3, 1740000000, b"example",
                             version=b"L01", connect_nonce=10000, ack_nonce=20000)
        with self.assertRaises(p.InvalidResponse):
            p.unpack_frame(KEY, frame[4:], connect_nonce=10000, ack_nonce=20001)
