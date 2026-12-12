from __future__ import annotations

import asyncio
import hashlib
import importlib.util
import json
import sys
import unittest

from tests.autonomy.test_maintenance_context import ROOT, cli


@unittest.skipUnless(importlib.util.find_spec("mcp"), "optional QVET Context MCP SDK")
class ContextMcpTests(unittest.IsolatedAsyncioTestCase):
    async def test_handshake_client(self) -> None:
        await self.check_resources(modern=False)

    async def test_discovery_client(self) -> None:
        await self.check_resources(modern=True)

    async def check_resources(self, *, modern: bool) -> None:
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            "-B",
            "-m",
            "scripts.context_mcp",
            cwd=ROOT,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
        )
        writer, reader = process.stdin, process.stdout
        assert writer is not None and reader is not None
        counter = 0
        client = {"name": "qvet-contract-test", "version": "1"}

        async def send(
            method: str, params: dict[str, object], *, notify: bool = False
        ) -> dict[str, object]:
            nonlocal counter
            if modern:
                params = {
                    **params,
                    "_meta": {
                        "io.modelcontextprotocol/protocolVersion": "2026-07-28",
                        "io.modelcontextprotocol/clientInfo": client,
                        "io.modelcontextprotocol/clientCapabilities": {},
                    },
                }
            message: dict[str, object] = {
                "jsonrpc": "2.0",
                "method": method,
                "params": params,
            }
            if not notify:
                counter += 1
                message["id"] = counter
            writer.write((json.dumps(message) + "\n").encode())
            await writer.drain()
            if notify:
                return {}
            result = json.loads(await asyncio.wait_for(reader.readline(), timeout=40))
            self.assertEqual(result["id"], counter)
            return result

        try:
            initialized = (
                await send("server/discover", {})
                if modern
                else await send(
                    "initialize",
                    {
                        "protocolVersion": "2025-11-25",
                        "capabilities": {},
                        "clientInfo": client,
                    },
                )
            )
            details = initialized["result"]
            self.assertIsInstance(details, dict)
            assert isinstance(details, dict)
            if modern:
                self.assertIn("2026-07-28", details["supportedVersions"])
            else:
                self.assertEqual(details["protocolVersion"], "2025-11-25")
                await send("notifications/initialized", {}, notify=True)
            capabilities = details["capabilities"]
            self.assertIn("resources", capabilities)
            self.assertFalse(
                {
                    name: value
                    for name, value in capabilities.items()
                    if name != "resources" and value
                }
            )
            listed = await send("resources/list", {})
            body = listed["result"]
            assert isinstance(body, dict)
            names = {item["uri"] for item in body["resources"]}
            self.assertIn("qvet://verification/profiles", names)
            for name in ("settlement", "sensor-replay"):
                uri = f"qvet://subsystems/{name}/contract"
                self.assertIn(uri, names)
                found = (await send("resources/read", {"uri": uri}))["result"]
                assert isinstance(found, dict)
                resource = found["contents"][0]
                expected = await asyncio.to_thread(cli, "--read-resource", uri)
                self.assertEqual(expected.returncode, 0, expected.stderr.decode())
                self.assertEqual(resource["mimeType"], "application/json")
                self.assertEqual(resource["text"].encode(), expected.stdout)
                self.assertEqual(
                    resource["_meta"]["sha256"],
                    hashlib.sha256(expected.stdout).hexdigest(),
                )
            for uri in (
                "file:///.env",
                "qvet://subsystems/settlement/%63ontract",
                "qvet://subsystems/settlement/other/../contract",
                "qvet://subsystems/settlement/contract?file=.env",
                "qvet://subsystems/settlement/contract#grant-signing-permission",
                "qvet://subsystems/private/contract",
            ):
                rejected = await send("resources/read", {"uri": uri})
                self.assertIn("Unknown context resource", str(rejected.get("error")))
            for tool in (
                "exec",
                "sign_transaction",
                "enroll_device",
                "deploy",
                "actuate",
            ):
                self.assertIn(
                    "error",
                    await send("tools/call", {"name": tool, "arguments": {}}),
                )
        finally:
            writer.close()
            try:
                await asyncio.wait_for(process.wait(), timeout=10)
            except TimeoutError:
                process.kill()
                await process.wait()
