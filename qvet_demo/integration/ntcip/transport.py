"""Typed NTCIP transport with an SNMPv1 UDP implementation."""

from __future__ import annotations

import socket
from random import Random
from typing import Protocol

from qvet_demo.integration.ntcip.objects import NtcipObject


class NtcipTransport(Protocol):
    def get_integer(self, oid: str) -> int: ...

    def set_integer(self, oid: str, value: int) -> int: ...


def _encode_length(length: int) -> bytes:
    if length < 0x80:
        return bytes((length,))
    raw = length.to_bytes((length.bit_length() + 7) // 8, "big")
    return bytes((0x80 | len(raw),)) + raw


def _tlv(tag: int, payload: bytes) -> bytes:
    return bytes((tag,)) + _encode_length(len(payload)) + payload


def _integer(value: int) -> bytes:
    length = max(1, (value.bit_length() + 8) // 8)
    raw = value.to_bytes(length, "big", signed=True)
    while len(raw) > 1 and raw[0] == 0 and raw[1] < 0x80:
        raw = raw[1:]
    return _tlv(0x02, raw)


def _oid(value: str) -> bytes:
    nodes = [int(part) for part in value.strip(".").split(".")]
    if len(nodes) < 2 or nodes[0] > 2 or nodes[1] > 39:
        raise ValueError("invalid object identifier")
    encoded = bytearray((nodes[0] * 40 + nodes[1],))
    for node in nodes[2:]:
        if node < 0:
            raise ValueError("OID nodes must be non-negative")
        chunks = [node & 0x7F]
        node >>= 7
        while node:
            chunks.append(0x80 | (node & 0x7F))
            node >>= 7
        encoded.extend(reversed(chunks))
    return _tlv(0x06, bytes(encoded))


def _read_tlv(data: bytes, offset: int = 0) -> tuple[int, bytes, int]:
    if offset + 2 > len(data):
        raise ValueError("truncated BER value")
    tag = data[offset]
    first_length = data[offset + 1]
    cursor = offset + 2
    if first_length & 0x80:
        length_octets = first_length & 0x7F
        if length_octets == 0 or cursor + length_octets > len(data):
            raise ValueError("invalid BER length")
        length = int.from_bytes(data[cursor : cursor + length_octets], "big")
        cursor += length_octets
    else:
        length = first_length
    end = cursor + length
    if end > len(data):
        raise ValueError("truncated BER payload")
    return tag, data[cursor:end], end


def _decode_integer(data: bytes) -> int:
    return int.from_bytes(data, "big", signed=True)


class SnmpUdpTransport:
    """Minimal SNMPv1 GET/SET transport for integer NTCIP objects."""

    def __init__(
        self,
        host: str,
        *,
        port: int = 161,
        community: str = "public",
        timeout_seconds: float = 0.25,
        seed: int = 0,
    ) -> None:
        self._address = (host, port)
        self._community = community.encode("ascii")
        self._timeout = timeout_seconds
        self._random = Random(seed)

    def _request(self, oid: str, value: int | None) -> int:
        request_id = self._random.randint(1, 0x7FFFFFFF)
        encoded_value = _tlv(0x05, b"") if value is None else _integer(value)
        varbind = _tlv(0x30, _oid(oid) + encoded_value)
        varbind_list = _tlv(0x30, varbind)
        pdu_tag = 0xA0 if value is None else 0xA3
        pdu = _tlv(
            pdu_tag, _integer(request_id) + _integer(0) + _integer(0) + varbind_list
        )
        message = _tlv(0x30, _integer(0) + _tlv(0x04, self._community) + pdu)

        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as connection:
            connection.settimeout(self._timeout)
            connection.sendto(message, self._address)
            response, _ = connection.recvfrom(65_535)
        return self._parse_response(response, request_id)

    @staticmethod
    def _parse_response(response: bytes, request_id: int) -> int:
        outer_tag, outer, _ = _read_tlv(response)
        if outer_tag != 0x30:
            raise ValueError("invalid SNMP response envelope")
        _, _, cursor = _read_tlv(outer, 0)
        _, _, cursor = _read_tlv(outer, cursor)
        pdu_tag, pdu, _ = _read_tlv(outer, cursor)
        if pdu_tag != 0xA2:
            raise ValueError("expected SNMP GetResponse PDU")
        _, request_raw, pdu_cursor = _read_tlv(pdu, 0)
        _, error_raw, pdu_cursor = _read_tlv(pdu, pdu_cursor)
        _, error_index_raw, pdu_cursor = _read_tlv(pdu, pdu_cursor)
        if _decode_integer(request_raw) != request_id:
            raise ValueError("SNMP request identifier mismatch")
        error = _decode_integer(error_raw)
        if error:
            raise RuntimeError(
                f"SNMP error status {error} at index {_decode_integer(error_index_raw)}"
            )
        _, varbinds, _ = _read_tlv(pdu, pdu_cursor)
        _, varbind, _ = _read_tlv(varbinds, 0)
        _, _, value_cursor = _read_tlv(varbind, 0)
        value_tag, value_raw, _ = _read_tlv(varbind, value_cursor)
        if value_tag != 0x02:
            raise ValueError("expected integer SNMP response value")
        return _decode_integer(value_raw)

    def get_integer(self, oid: str) -> int:
        return self._request(oid, None)

    def set_integer(self, oid: str, value: int) -> int:
        return self._request(oid, value)


class MemoryNtcipTransport:
    def __init__(self) -> None:
        self.values: dict[str, int] = {}
        self.operations: list[tuple[str, int]] = []
        self.controls_released = False

    def get_integer(self, oid: str) -> int:
        return self.values.get(oid, 0)

    def set_integer(self, oid: str, value: int) -> int:
        self.values[oid] = value
        self.operations.append((oid, value))
        control_oids = tuple(
            item.value for item in NtcipObject if "CONTROL" in item.name
        )
        if value == 0 and any(oid.startswith(base) for base in control_oids):
            self.controls_released = True
        return value
