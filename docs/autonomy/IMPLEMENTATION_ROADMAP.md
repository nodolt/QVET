# Roadmap

This page owns what comes next. [Research decisions](RESEARCH_REFERENCES.md) hold the measurements behind each step.

## Next steps

1. **Establish repeat-visit accuracy.** Test registration candidates across independent corridors. WorldGraph keeps pose-only updates until a method passes tests for calibration uncertainty, false matches and late observations.
2. **Deliver a field release with cleared rights.** On a corridor a customer cares about, measure calibration, position uncertainty, coverage gaps and usefulness. This comes before new formats or tracked road users.
3. **Prove the payment rail with outside clients.** Test independent Solana clients, sponsor policy and recovery from unknown outcomes in an authorized environment. Real sales open after those checks pass.
4. **Measure operations.** Benchmark varied geography and entitlements. Track publication delay and payment recovery without logging customer locations or raw trajectories.

## Delivered

- A working hardware prototype of the [sensor device](HARDWARE_SOFTWARE_INTERFACE.md).
- Deterministic MCAP capture, replay, WorldGraph tiles, behavior events and freshness.
- Signed, resumable uploads through a tenant-scoped API and capture worker.
- Funded missions, reward quotes and campaign accounting that survives restarts.
- A USDC escrow program and device registry, tested on a local validator.
- Pinned corridor releases with paid delivery, repeat retrieval and version comparison.
- ROS 2 and GeoJSON exports, a browser demo and an offline evidence package.

## Later options

Each option waits for a measured need.

| Option                            | Add it when                                                         |
| --------------------------------- | ------------------------------------------------------------------- |
| PostgreSQL with PostGIS           | SQLite writers contend, or buyers need exact-shape queries          |
| Object storage                    | Captures or releases outgrow one service host                       |
| Event queue                       | Several workers must share capture processing across hosts          |
| Columnar store such as ClickHouse | Trajectory analytics outgrow Parquet and DuckDB                     |
| NDS.Live or OpenDRIVE export      | A named customer needs the format and the required road data exists |
| Shared radar package              | A second product needs the radar data types                         |

## How work ships

Prefer small vertical changes: a contract with its fixture, parser and tests, or one program instruction with its client and tests. Keep existing checks passing and move one subsystem at a time.
