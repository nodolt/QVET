# QVET Traffic (discontinued)

**Status:** discontinued. Traffic was QVET's first application and is no longer in active development. The code is kept for reference only.

QVET's product is environmental and behavioural intelligence for autonomous machines; start with the [README](../../README.md).

**Safety:** this is simulation and reference software. It must not be connected to live signals. Its 500 ms fallback depends on incoming radar frames, and it does not enforce pedestrian clearance. Releasing control stops at the first failed write.

## What it was

QVET Traffic explored signal control that runs at the intersection and coordinates with its neighbours. A roadside node used 77 GHz radar, with an optional camera, to estimate queues and approach speeds. Each node chose its next signal phase locally, and neighbouring nodes exchanged short messages about approaching traffic. Selected 60-second summaries could be committed to Solana as hashes. Signal decisions never waited for a blockchain.

## What was shown in simulation

In simulation, coordinated control achieved 34% lower congestion than fixed-time signals.

![Reference image for the simulated city road network](simulation-example.png)

- **Corridor control:** SUMO runs compare adaptive control with fixed-time signals on the same network, demand and seed. Scenarios cover a 4x4 grid and a 16-signal district of Ingolstadt. Its map data comes from OpenStreetMap contributors.
- **City mesh:** nodes exchange signed messages under seeded packet loss and latency.
- **Cabinet loopback:** simulated cabinet hardware runs in virtual time with injected faults and conflicting phase requests.
- **State commitments:** Python and TypeScript produce the same SHA-256 commitments, which a mock ledger or a Solana cluster can record.

## Where the code is

| Path                             | Contents                                                       |
| -------------------------------- | -------------------------------------------------------------- |
| `qvet_demo/perception/`          | Radar decoding, clustering, tracking and camera-radar fusion   |
| `qvet_demo/decision_engine/`     | Pressure-based control, green waves and learning experiments   |
| `qvet_demo/network/`             | Messages between intersections and the simulated city mesh     |
| `qvet_demo/integration/`         | NTCIP 1202 controller gateway, cabinet I/O and phase checks    |
| `qvet_demo/simulation/`          | SUMO scenarios and runners                                     |
| `qvet_demo/telemetry/`           | Reports, live stream and state commitments                     |
| `solana/programs/qvet_protocol/` | Node registration, commitments and challenges                  |
| `deploy/`                        | Edge container and service files, alongside the autonomy files |

Autonomy reuses the radar data types in `qvet_demo/perception/radar/models.py`. The messages between intersections use unauthenticated UDP; the signed messages exist only in the simulated mesh.

## Run the demo

Use Python 3.12 from the repository root. The [traffic requirements](../../requirements.txt) include SUMO and its Python bindings.

```sh
python -m pip install -r requirements.txt
python -m qvet_demo.cli.qvet simulate --scenario 4x4 --mode adaptive --duration 60
python -m scripts.verify_sumo_demo
```

The second command runs one adaptive simulation. The third runs both scenarios, builds the comparison report in `outputs/` and checks the live stream. The camera commands need a video you supply; see the [camera profile guide](../../qvet_demo/config/camera_profiles/README.md).

```sh
python -m qvet_demo.cli.qvet mesh emergency-demo --route NODE-01,NODE-05,NODE-09
python -m qvet_demo.cli.qvet hil run --hours 72 --fail-safe-check
```

These run the city mesh and the cabinet loopback. The 72 hours are virtual time.

## Run the tests

```sh
python -m unittest tests.test_ntcip_gateway tests.test_cabinet_hardware tests.test_corridor_network
python -m unittest tests.test_simulation_runner tests.test_mesh_network tests.test_solana_attestation
```

These cover the controller gateway, cabinet loopback, messaging, simulation and commitments. The full Python suite also runs them.

## Maintenance

The code and its tests stay in the repository and receive no new features. The [Demo 1.5.0 release](https://github.com/z12ob/qvet/releases/tag/v1.5.0) is the packaged version of this work.
