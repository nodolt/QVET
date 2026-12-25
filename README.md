# QVET

QVET provides environmental and behavioural intelligence for autonomous machines. It turns mobile radar observations into WorldGraph: versioned map data that records what was seen, how vehicles moved and how recent each observation is. Sponsors fund the coverage they need, contributors are paid in USDC through Solana, and sensor data stays off-chain.

Open the [autonomy demo](https://www.qvet.ai/autonomy/demo) to see the full flow on a deterministic fixture. It needs no wallet.

## How it works

```text
QVET Mobile or a recorded session
76-81 GHz radar + GNSS + IMU
        |
        v
Signed capture  -->  Enterprise API  -->  Capture worker
                                              |
                                              v
                       WorldGraph tiles + behavior events + freshness
                              |                          |
                              v                          v
                     Pinned corridor releases    Funded mapping missions
                     for buyers                  and contributor rewards
                              |                          |
                              +------------+-------------+
                                           v
                              USDC settlement on Solana
```

Radar measures range, bearing and relative speed directly. It works in darkness, rain, fog and glare, and it records no images, faces or licence plates.

## What works today

| Capability                                                        | Evidence                                          |
| ----------------------------------------------------------------- | ------------------------------------------------- |
| MCAP capture, replay and validation                               | Deterministic fixtures and recorded Boreas data   |
| WorldGraph tiles, static landmarks, behavior events and freshness | Deterministic fixtures                            |
| Signed, resumable uploads and tenant-scoped API                   | Automated tests on a local service                |
| Missions, reward quotes and durable campaign accounting           | Automated tests                                   |
| USDC escrow, payouts, device registry and paid corridor releases  | Isolated local Solana validator with a test token |
| ROS 2 and GeoJSON exports                                         | Automated tests                                   |
| LiDAR fusion, localization and learned perception                 | Offline research on recorded data                 |
| QVET Mobile sensor pod                                            | Working hardware prototype                        |

## Quickstart

Use Python 3.12 and Node 22 with the pnpm version in `package.json`.

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\Activate.ps1
python -m pip install -r requirements-autonomy.txt
python -m scripts.verify_autonomy_demo
```

The last command rebuilds the browser demo and checks its capture digest, quote and fee split. It never signs or submits a transaction.

Run the pipeline step by step:

```bash
python -m qvet_autonomy.cli capture-fixture --output outputs/autonomy/session.mcap
python -m qvet_autonomy.cli build-world --input outputs/autonomy/session.mcap --output outputs/autonomy/tile.json
python -m qvet_autonomy.cli export-geojson --input-tile outputs/autonomy/tile.json --output outputs/autonomy/tile.geojson
python -m qvet_autonomy.cli run-workflow --input outputs/autonomy/session.mcap --state-db outputs/autonomy/workflow.sqlite3 --output outputs/autonomy/workflow.json
```

`run-workflow` takes the session from mission to a simulated settlement receipt. Running it again returns the same receipt and allocates no more funds. `python -m qvet_autonomy.cli --help` lists every command.

Run the website and demo locally:

```bash
pnpm install --frozen-lockfile
pnpm dev
```

`pnpm test:marketplace:local` builds the Solana program and runs funding, payout and paid delivery on an isolated local validator. The [release guide](docs/autonomy/RELEASE.md#reproduce) lists its prerequisites. You can also [download the corridor review](docs/autonomy/RELEASE.md#download-the-corridor-review) and compare two purchased versions without running a validator.

### Python environments

| File                                                                     | Use                                                   |
| ------------------------------------------------------------------------ | ----------------------------------------------------- |
| [requirements-autonomy.txt](requirements-autonomy.txt)                   | Autonomy runtime and tests                            |
| [requirements-release.txt](requirements-release.txt)                     | Pinned environment for the full test suite            |
| [requirements-autonomy-research.txt](requirements-autonomy-research.txt) | Offline perception research                           |
| [requirements-autonomy-rust.txt](requirements-autonomy-rust.txt)         | Optional faster MCAP schema validation                |
| [requirements-context-mcp.txt](requirements-context-mcp.txt)             | Optional local resource server for coding tools       |
| [requirements.txt](requirements.txt)                                     | Discontinued traffic simulation and demo              |
| [requirements-dev.txt](requirements-dev.txt)                             | Traffic requirements plus the linter and type checker |

## Documentation

Each topic has one owner document.

| Topic                                               | Owner                                                                              |
| --------------------------------------------------- | ---------------------------------------------------------------------------------- |
| Direction, customers and principles                 | [Masterplan](AUTONOMY_MASTERPLAN.md)                                               |
| Next steps and later options                        | [Roadmap](docs/autonomy/IMPLEMENTATION_ROADMAP.md)                                 |
| System design                                       | [Architecture](docs/autonomy/ARCHITECTURE.md)                                      |
| Schemas, units and identifiers                      | [Data contracts](docs/autonomy/DATA_CONTRACTS.md)                                  |
| API, state ownership and paid delivery              | [Enterprise API](docs/autonomy/ENTERPRISE_API.md)                                  |
| Programs, settlement and reconciliation             | [Solana payments](docs/autonomy/SOLANA_PAYMENTS.md)                                |
| Sensor pod, recording format and signed capture     | [Hardware interface](docs/autonomy/HARDWARE_SOFTWARE_INTERFACE.md)                 |
| Device registration, signed updates and field gates | [Device trust](docs/autonomy/MULTIMODAL_AND_DEVICE_TRUST.md)                       |
| Sensor fusion and protected contributions           | [Fusion and contribution](docs/autonomy/FUSION_AND_CONTRIBUTION.md)                |
| Device health, uploads and corridor history         | [Collection intelligence](docs/autonomy/INTELLIGENCE.md)                           |
| Research results and technology decisions           | [Research references](docs/autonomy/RESEARCH_REFERENCES.md)                        |
| Release evidence and public network checks          | [Release guide](docs/autonomy/RELEASE.md)                                          |
| Backup, restore and local pilot exercise            | [Pilot recovery](docs/autonomy/PILOT_RECOVERY.md)                                  |
| Commands in `scripts/`                              | [Script index](scripts/README.md)                                                  |
| Project history                                     | [History](docs/autonomy/LINEAGE_AND_PROVENANCE.md)                                 |
| Website source media                                | [Source media](docs/source-media/README.md)                                        |
| Brand and public copy                               | [Brand and content](docs/marketing/BRAND_AND_CONTENT.md)                           |
| Contributing and coding agents                      | [Engineering guide](AGENTS.md) and [agent tooling](docs/autonomy/AGENT_TOOLING.md) |

## Releases

- **Autonomy 1.6.0** is the current candidate. The [release guide](docs/autonomy/RELEASE.md) explains how to build and verify its evidence package.
- **[Demo 1.5.0](https://github.com/z12ob/qvet/releases/tag/v1.5.0)** is the last release of the discontinued traffic application.

## Discontinued: traffic

Traffic signal coordination was QVET's first application. It is discontinued and no longer in active development. The code in `qvet_demo/` and `solana/programs/qvet_protocol/` is kept for reference. See [QVET Traffic](docs/legacy/TRAFFIC.md) for what it did and its simulation result.

## Contact

QVET is developed by QVET Intelligence Inc. For partnerships, sensor integration and data access, write to `contact@qvet.ai`.
