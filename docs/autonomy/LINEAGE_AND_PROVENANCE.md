# Project history

QVET began with traffic. The repository opened in October 2025 with a system for sensing and coordinating signalled intersections, now described in [QVET Traffic](../legacy/TRAFFIC.md).

Autonomy work began in June 2026 with notes on mobile radar perception and the first WorldGraph tile concepts. A mobile radar adapter and typed contracts followed in July. Recorded sessions, the tile builder and behavior events were built on the `research/mobile-rf-autonomy` branch, which merged into `main` in October 2026.

The traffic application is discontinued and no longer in active development. Autonomy is QVET's product. It reuses the radar data types from the traffic code and keeps its own processing, storage and payment program. `tests/autonomy/test_boundary.py` checks that separation.

Every dataset QVET produces carries its own lineage: the input sessions, chunks, versions and digests. See [data contracts](DATA_CONTRACTS.md#identifiers-and-lineage).
