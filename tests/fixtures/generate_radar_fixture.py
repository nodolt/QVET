"""Generate the deterministic physical radar packet fixture."""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

from qvet_demo.perception.radar.hardware_driver import (
    CAN_FD_TARGET_PREFIX,
    CAN_KINEMATICS_PREFIX,
    CAN_QUALITY_PREFIX,
    RADAR_CAPTURE_CAN_ENVELOPE,
    RADAR_CAPTURE_CAN_FD_TAG,
    RADAR_CAPTURE_CAN_TAG,
    RADAR_CAPTURE_HEADER,
    RADAR_CAPTURE_MAGIC,
    RADAR_CAPTURE_RECORD_CRC,
    RADAR_CAPTURE_RECORD_PREFIX,
    RADAR_CAPTURE_TI_TAG,
    RADAR_CAPTURE_VERSION,
    TI_HEADER,
    TI_MAGIC_WORD,
    TI_RCS_TLV_TYPE,
)


def ti_packet() -> bytes:
    coordinates = struct.pack(
        "<ffffffff",
        18.25,
        -3.5,
        0.75,
        7.25,
        42.0,
        5.25,
        1.2,
        -2.5,
    )
    side_info = struct.pack("<hhhh", 215, 62, 178, 71)
    rcs = struct.pack("<ff", 10.25, 15.5)
    tlvs = b"".join(
        (
            struct.pack("<II", 1, len(coordinates)) + coordinates,
            struct.pack("<II", 7, len(side_info)) + side_info,
            struct.pack("<II", TI_RCS_TLV_TYPE, len(rcs)) + rcs,
        )
    )
    return TI_HEADER.pack(
        TI_MAGIC_WORD,
        0x05050002,
        TI_HEADER.size + len(tlvs),
        0xA6843,
        7_201,
        8_400_000,
        2,
        3,
        0,
    ) + tlvs


def can_payload(arbitration_id: int, data: bytes, *, is_fd: bool) -> bytes:
    flags = 1 if is_fd else 0
    return RADAR_CAPTURE_CAN_ENVELOPE.pack(
        arbitration_id, len(data), flags
    ) + data


def record(
    tag: bytes,
    record_type: int,
    flags: int,
    timestamp_us: int,
    payload: bytes,
) -> bytes:
    prefix = RADAR_CAPTURE_RECORD_PREFIX.pack(
        tag,
        record_type,
        flags,
        0,
        timestamp_us,
        len(payload),
    )
    checksum = zlib.crc32(prefix + payload) & 0xFFFFFFFF
    return prefix + RADAR_CAPTURE_RECORD_CRC.pack(checksum) + payload


def build_fixture() -> bytes:
    target_41_kinematics = struct.pack("<HHhh", 41, 6_840, -725, 910)
    target_41_quality = struct.pack("<Hhhh", 41, 150, 221, 84)
    target_73 = struct.pack("<HHhhhhh", 73, 12_340, 1_250, -175, -320, 184, 95)
    records = (
        record(RADAR_CAPTURE_TI_TAG, 1, 0, 8_400_000, ti_packet()),
        record(
            RADAR_CAPTURE_CAN_TAG,
            2,
            0,
            8_401_000,
            can_payload(
                CAN_KINEMATICS_PREFIX | 41,
                target_41_kinematics,
                is_fd=False,
            ),
        ),
        record(
            RADAR_CAPTURE_CAN_TAG,
            2,
            0,
            8_401_010,
            can_payload(
                CAN_QUALITY_PREFIX | 41,
                target_41_quality,
                is_fd=False,
            ),
        ),
        record(
            RADAR_CAPTURE_CAN_FD_TAG,
            3,
            1,
            8_402_000,
            can_payload(CAN_FD_TARGET_PREFIX | 73, target_73, is_fd=True),
        ),
    )
    return RADAR_CAPTURE_HEADER.pack(
        RADAR_CAPTURE_MAGIC,
        RADAR_CAPTURE_VERSION,
        RADAR_CAPTURE_HEADER.size,
        len(records),
    ) + b"".join(records)


def main() -> None:
    output = Path(__file__).with_name("radar_packets_raw.bin")
    output.write_bytes(build_fixture())


if __name__ == "__main__":
    main()
