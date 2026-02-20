"""Async UDP peer broadcast for adjacent corridor nodes."""

from __future__ import annotations

import asyncio
import socket
from collections.abc import Callable

from qvet_demo.network.messages import CorridorSyncMessage


class _GossipProtocol(asyncio.DatagramProtocol):
    def __init__(
        self, receiver: Callable[[CorridorSyncMessage, tuple[str, int]], None]
    ) -> None:
        self._receiver = receiver

    def datagram_received(self, data: bytes, address: tuple[str, int]) -> None:
        try:
            message = CorridorSyncMessage.from_bytes(data)
        except (UnicodeDecodeError, ValueError, TypeError):
            return
        self._receiver(message, address)


class UdpGossipNode:
    def __init__(
        self,
        *,
        peers: tuple[tuple[str, int], ...],
        receiver: Callable[[CorridorSyncMessage, tuple[str, int]], None],
    ) -> None:
        self._peers = peers
        self._receiver = receiver
        self._transport: asyncio.DatagramTransport | None = None

    async def start(self, *, host: str = "0.0.0.0", port: int = 0) -> tuple[str, int]:
        loop = asyncio.get_running_loop()
        transport, _ = await loop.create_datagram_endpoint(
            lambda: _GossipProtocol(self._receiver),
            local_addr=(host, port),
            family=socket.AF_INET,
        )
        self._transport = transport
        address = transport.get_extra_info("sockname")
        if not isinstance(address, tuple) or len(address) < 2:
            raise RuntimeError("UDP transport did not provide a socket address")
        return str(address[0]), int(address[1])

    def publish(self, message: CorridorSyncMessage) -> None:
        if self._transport is None:
            raise RuntimeError("gossip node has not been started")
        payload = message.to_bytes()
        for peer in self._peers:
            self._transport.sendto(payload, peer)

    def close(self) -> None:
        if self._transport is not None:
            self._transport.close()
            self._transport = None
