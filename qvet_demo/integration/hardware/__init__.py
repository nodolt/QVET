"""Cabinet detector-rack and NEMA TS2 BIU hardware integration."""

from qvet_demo.integration.hardware.cabinet_io import (
    CabinetIoAdapter,
    FieldCabinetBackend,
    HardwareConflictError,
    HilReport,
    InMemoryCabinetBackend,
    SdlcBiuFrame,
    run_hil_simulation,
)

__all__ = [
    "CabinetIoAdapter",
    "FieldCabinetBackend",
    "HardwareConflictError",
    "HilReport",
    "InMemoryCabinetBackend",
    "SdlcBiuFrame",
    "run_hil_simulation",
]
