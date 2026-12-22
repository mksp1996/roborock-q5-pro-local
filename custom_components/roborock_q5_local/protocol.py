"""Small, LAN-only Roborock 1.0 TCP client; no account or MQTT code."""
from __future__ import annotations

import asyncio
import hashlib
import json
import secrets
import struct
import time
import zlib
from typing import Any

from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

PORT = 58867
HEADER = struct.Struct(">3sIIIH")
MAX_FRAME = 65557


class LocalError(Exception):
    """Base error (never includes credentials or raw payloads)."""


class ConnectionFailed(LocalError):
    """Local connection failed."""


class InvalidResponse(LocalError):
    """Packet invalid or cannot be decrypted."""


class CommandRejected(LocalError):
    """Vacuum declined an RPC or returned no usable result."""


def _session_key(key: str, timestamp: int) -> bytes:
    stamp = f"{timestamp:08x}"
    scrambled = "".join(stamp[n] for n in (5, 6, 3, 7, 1, 2, 0, 4))
    return hashlib.md5(scrambled.encode() + key.encode() + b"TXdfu$jyZ#TZHsg4", usedforsecurity=False).digest()


def pack_frame(key: str, protocol: int, sequence: int, nonce: int,
               timestamp: int, payload: bytes | None = None) -> bytes:
    packet = HEADER.pack(b"1.0", sequence, nonce, timestamp, protocol)
    if payload is not None:
        padder = padding.PKCS7(128).padder()
        padded = padder.update(payload) + padder.finalize()
        cipher = Cipher(algorithms.AES(_session_key(key, timestamp)), modes.ECB()).encryptor()
        encrypted = cipher.update(padded) + cipher.finalize()
        packet += struct.pack(">H", len(encrypted)) + encrypted
    packet += struct.pack(">I", zlib.crc32(packet))
    return struct.pack(">I", len(packet)) + packet


def unpack_frame(key: str, packet: bytes) -> tuple[int, int, bytes | None]:
    """Decode a frame body, excluding the four-byte TCP length prefix."""
    if len(packet) < HEADER.size:
        raise InvalidResponse("Short packet")
    version, sequence, _, timestamp, protocol = HEADER.unpack_from(packet)
    if version != b"1.0":
        raise InvalidResponse("Unsupported protocol version")
    remainder = packet[HEADER.size:]
    # Control frames occur with no payload, sometimes with a checksum
    # or explicit zero length. Never interpret these as an RPC response.
    if len(remainder) in (0, 4) and protocol in (0, 1, 2, 3):
        return protocol, sequence, None
    if len(remainder) == 6 and remainder[:2] == b"\0\0" and protocol in (0, 1, 2, 3):
        return protocol, sequence, None
    if len(remainder) < 6:
        raise InvalidResponse("Bad payload length")
    length = struct.unpack_from(">H", remainder)[0]
    if length <= 0 or length % 16 or len(remainder) != length + 6:
        raise InvalidResponse("Bad encrypted payload length")
    if zlib.crc32(packet[:-4]) != struct.unpack(">I", packet[-4:])[0]:
        raise InvalidResponse("Checksum mismatch")
    try:
        cipher = Cipher(algorithms.AES(_session_key(key, timestamp)), modes.ECB()).decryptor()
        padded = cipher.update(remainder[2:-4]) + cipher.finalize()
        unpadder = padding.PKCS7(128).unpadder()
        return protocol, sequence, unpadder.update(padded) + unpadder.finalize()
    except ValueError as exc:
        raise InvalidResponse("Decryption failed (check local key)") from exc


def _json(value: Any) -> bytes:
    return json.dumps(value, separators=(",", ":"), ensure_ascii=True).encode()


class LocalClient:
    """Serialize RPC calls; reconnect for each call and close even on cancellation."""

    def __init__(self, host: str, local_key: str, port: int = PORT, timeout: float = 10):
        self.host = host
        self.port = port
        self.timeout = timeout
        self._key = local_key
        self._lock = asyncio.Lock()

    async def _read(self, reader: asyncio.StreamReader) -> tuple[int, int, bytes | None]:
        length = struct.unpack(">I", await reader.readexactly(4))[0]
        if not HEADER.size <= length <= MAX_FRAME:
            raise InvalidResponse("Invalid TCP frame length")
        return unpack_frame(self._key, await reader.readexactly(length))

    async def _send(self, writer: asyncio.StreamWriter, protocol: int, seq: int,
                    payload: bytes | None = None, timestamp: int | None = None) -> None:
        writer.write(pack_frame(self._key, protocol, seq, secrets.randbits(32),
                                int(time.time()) if timestamp is None else timestamp, payload))
        await writer.drain()

    async def call(self, method: str, params: Any = None) -> Any:
        async with self._lock:
            writer = None
            try:
                async with asyncio.timeout(self.timeout):
                    reader, writer = await asyncio.open_connection(self.host, self.port)
                    await self._send(writer, 0, 1)
                    while True:
                        protocol, seq, _ = await self._read(reader)
                        if protocol == 1 and seq == 1:
                            break
                    request_id = 10000 + secrets.randbelow(22768)
                    timestamp = int(time.time())
                    inner = {"id": request_id, "method": method,
                             "params": [] if params is None else params}
                    payload = _json({"dps": {"101": _json(inner).decode()}, "t": timestamp})
                    await self._send(writer, 4, secrets.randbits(31), payload, timestamp)
                    while True:
                        protocol, _, payload = await self._read(reader)
                        if protocol not in (4, 5, 102) or not payload:
                            continue
                        try:
                            data = json.loads(payload)
                            response = data.get("dps", {}).get("102")
                            if response is None:
                                continue
                            reply = json.loads(response) if isinstance(response, str) else response
                            if not isinstance(reply, dict):
                                raise ValueError
                        except (ValueError, TypeError, AttributeError) as exc:
                            raise InvalidResponse("Invalid RPC response") from exc
                        if reply.get("id") != request_id:
                            continue
                        if reply.get("error") or "result" not in reply:
                            raise CommandRejected("Command rejected by vacuum")
                        result = reply["result"]
                        if result == "retry":
                            raise CommandRejected("Vacuum requested a retry; please try again")
                        return result[0] if isinstance(result, list) and len(result) == 1 else result
            except (TimeoutError, OSError, asyncio.IncompleteReadError) as exc:
                raise ConnectionFailed("Vacuum not reachable via LAN") from exc
            finally:
                if writer is not None:
                    writer.close()
                    try:
                        await asyncio.wait_for(writer.wait_closed(), timeout=1)
                    except (TimeoutError, OSError):
                        pass

    async def status(self) -> dict[str, Any]:
        result = await self.call("get_status")
        if not isinstance(result, dict) or type(result.get("state")) is not int:
            raise InvalidResponse("Unexpected status response")
        return result
