# System architecture

QVET turns mobile radar observations into versioned environment data. This page owns the overall design. Linked guides own the details of each part.

## Data flow

```text
QVET Mobile or a recorded session
  76-81 GHz radar, GNSS, IMU, device health
        |
        |  signed, checksummed chunks
        v
Enterprise API  ------------------->  chunk files (immutable)
        |
        v
Capture worker
  validate -> align time and pose -> calibrated transforms
        |
        +--> static radar landmarks --> WorldGraph tile version
        |
        +--> ego trajectory ---------> behavior events
        |
        v
Capture dataset, coverage and freshness
        |
        +--> buyers: tiles, datasets and pinned corridor releases
        |
        +--> missions: reward quote --> USDC payout on Solana
```

## Packages

`qvet_autonomy` is one Python application with separate packages. It imports only the radar data types from the [discontinued traffic code](../legacy/TRAFFIC.md), and `tests/autonomy/test_boundary.py` enforces that boundary.

| Package                   | Responsibility                                                         |
| ------------------------- | ---------------------------------------------------------------------- |
| `contracts/`              | Typed, versioned records shared by every other package                 |
| `collection/`             | Capture packaging, the upload spool, device health and upload advice   |
| `replay/`, `ingest/`      | MCAP reading and writing, chunk ingestion, Boreas dataset adapters     |
| `localization/`           | WGS84 to local ENU conversion, pose interpolation, corridor matching   |
| `perception/`             | Radar normalization, static landmarks, synchrony and research fusion   |
| `world/`                  | Tile building, version storage, change evidence and corridor history   |
| `behavior/`, `freshness/` | Behavior events and time-based freshness scores                        |
| `missions/`, `rewards/`   | Mission terms, reward quotes and settlement receipts                   |
| `workflow/`               | Durable campaign accounting and on-chain reconciliation                |
| `api/`                    | Tenant access, uploads, capture worker, corridor releases and checkout |
| `adapters/`, `cli/`       | ROS 2 and GeoJSON exports, and the command line                        |
| `demo/`                   | The deterministic browser demo bundle                                  |

## Capture and upload

The device records, timestamps, signs, buffers and uploads. Perception, scoring and payment run off the device. Uploads are chunked, resumable and idempotent, so a lost response is retried from the same local queue. The [hardware interface](HARDWARE_SOFTWARE_INTERFACE.md) owns the device side, and the [enterprise API](ENTERPRISE_API.md) owns the upload rules.

## Processing

The worker rejects malformed schemas, broken sequences, out-of-range values and unsupported configurations. It keeps the device clock, UTC and time uncertainty separate. Calibration is versioned data pinned by digest, and every transform names its frames.

A capture produces static radar landmarks, the ego trajectory and rule-based behavior events. Each output records its input sessions, chunks, algorithm version and confidence. The same input produces the same output.

LiDAR, learned perception and joint tracking run in offline research paths. See [research decisions](RESEARCH_REFERENCES.md).

## WorldGraph

WorldGraph is a versioned spatial model made of tiles. `WorldGraphStore` keeps immutable `WorldTileV1` versions in SQLite. One write transaction publishes a version, updates the latest pointer, records session and chunk lineage, and updates the spatial index.

The store:

- assigns sequential versions with explicit parents;
- merges features that share a stable ID, keeping observation counts and lineage;
- keeps earlier versions queryable;
- rejects altered payloads that reuse a source ID;
- lets a publisher require the parent version it read.

Coverage lookup finds tiles by origin or by the bounds of their published features. Results describe tiles, not a surveyed footprint. H3 cells handle coverage, freshness and mission allocation; geometry stays in local ENU coordinates.

## State and recovery

Three SQLite stores each own their transactions: enterprise access and captures, WorldGraph versions, and campaign settlement. The [state ownership table](ENTERPRISE_API.md#state-ownership) lists what belongs where. The worker publishes under a lease. If it stops between stores, replay binds the capture to the version already published instead of creating a second one.

See [pilot recovery](PILOT_RECOVERY.md) for backup and restore.

## Missions and payments

A sponsor funds a campaign and sets target cells, a time window, minimum quality and price limits. QVET quotes accepted coverage and reserves budget before any payout. [Solana payments](SOLANA_PAYMENTS.md) owns settlement and reconciliation.

The [guarded ray and blind resurvey flow](ray-evidence-flow.html) is a separate research path. It returns a shadow result or an unfunded mission draft and never creates a quote.

## Security boundaries

- External data is validated at the boundary and never executed.
- Tenants see only their own or purchased data; a cross-tenant read looks like a missing resource.
- Reconciliation reads chain state without a signer.
- Settlement keys stay out of the browser, the device and the repository.
- Rate limits, request sizes and decompression are bounded.
