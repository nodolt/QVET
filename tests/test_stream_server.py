from __future__ import annotations

import asyncio
import base64
import json
import unittest

from qvet_demo.telemetry.stream_server import (
    DigitalTwinStreamServer,
    deterministic_snapshot,
)


class StreamServerTests(unittest.TestCase):
    def test_deterministic_snapshot_contains_privacy_safe_telemetry(self) -> None:
        first = deterministic_snapshot(scenario="4x4", sequence=12, seed=42)
        second = deterministic_snapshot(scenario="4x4", sequence=12, seed=42)

        self.assertEqual(first, second)
        self.assertEqual(first.schema, "qvet.digital-twin.v1")
        self.assertGreater(len(first.targets), 0)
        self.assertTrue(0.0 <= first.corridor_pressure <= 1.0)
        self.assertNotIn("frame", first.to_json())
        self.assertNotIn("pixel", first.to_json())

    def test_websocket_server_completes_handshake_and_streams_json(self) -> None:
        async def exercise() -> None:
            server = DigitalTwinStreamServer(
                host="127.0.0.1", port=0, scenario="4x4", seed=3, rate_hz=10
            )
            port = await server.start()
            reader, writer = await asyncio.open_connection("127.0.0.1", port)
            key = base64.b64encode(b"qvet-websocket-key").decode("ascii")
            writer.write(
                (
                    "GET / HTTP/1.1\r\n"
                    f"Host: 127.0.0.1:{port}\r\n"
                    "Upgrade: websocket\r\n"
                    "Connection: Upgrade\r\n"
                    f"Sec-WebSocket-Key: {key}\r\n"
                    "Sec-WebSocket-Version: 13\r\n\r\n"
                ).encode("ascii")
            )
            await writer.drain()
            response = await reader.readuntil(b"\r\n\r\n")
            self.assertIn(b"101 Switching Protocols", response)

            first_two = await asyncio.wait_for(reader.readexactly(2), timeout=1.0)
            length = first_two[1] & 0x7F
            if length == 126:
                length = int.from_bytes(await reader.readexactly(2), "big")
            payload = await reader.readexactly(length)
            decoded = json.loads(payload.decode("utf-8"))
            self.assertEqual(decoded["schema"], "qvet.digital-twin.v1")
            self.assertEqual(decoded["source"], "simulated")

            writer.close()
            await writer.wait_closed()
            await server.stop()

        asyncio.run(exercise())


if __name__ == "__main__":
    unittest.main()
