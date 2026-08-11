# QVET: Decentralized Physical Infrastructure Specification & Protocol Architecture

> **Track**: Infrastructure / DePIN / AI Agents
> **Project**: QVET (Quantum Verse Edge Transit)
> **Tagline**: Radar-Powered Edge AI and Solana-Native DePIN for Coordinated City Traffic
> **Production Platform & Digital Twin**: [https://qvet.ai](https://qvet.ai)

---

## 1. Executive Summary

Urban traffic congestion costs global metropolitan economies over $300 billion annually in wasted fuel, delayed emergency response times, and excess carbon emissions. Traditional traffic management is crippled by two extremes:

1. **Legacy Centralized Systems (SCATS/SCOOT)**: Require millions in trenching, inductive road loops, and fragile fiber lines connected to centralized municipal servers with static timing plans.
2. **Camera-Only Vision Systems**: Experience acute failure in adverse weather (fog, heavy rain, headlight glare, nighttime) while generating severe civil liberties and GDPR compliance liabilities by capturing citizen biometric and vehicle license plate data.

**QVET** solves urban transit gridlock through a three-layer architecture:

- **Privacy-Preserving Edge Sensing**: Solid-state 77 GHz radar nodes measure vehicle density, approach speed, and queue length at the intersection. No video or biometric identifiers are captured or stored.
- **Quantum Verse Edge AI**: A decentralized multi-agent optimization engine running locally on edge compute. Adjacent intersections communicate via low-latency links to dynamically balance queue pressure and maintain arterial green waves within fail-safe controller boundaries.
- **Solana-Native DePIN Shared State**: Solana provides the authenticated, verifiable network layer connecting isolated physical intersections into an auditable urban network. Nodes register cryptographic hardware credentials, anchor deterministic corridor state commitments, and provide municipal transport authorities with tamper-evident performance audits.

---

## 2. Why Solana

Traffic control is mission-critical municipal infrastructure. Signal changes directly govern pedestrian crossing safety, emergency vehicle preemption, and transit authority SLAs.

Solana is the foundational infrastructure layer for QVET because:

1. **Micro-Fee State Anchoring**: Anchoring corridor optimization digests every 10 to 60 seconds across thousands of city intersections requires high-throughput, sub-cent transaction economics.
2. **Cryptographic Node Identity**: Every physical QVET Node has an on-chain identity derived via Program Derived Address (`[b"node", node_pubkey]`). Municipalities and operators verify that signal recommendations originate from authentic, bonded edge hardware rather than spoofed network inputs.
3. **Privacy-Preserving Municipal Audits**: Instead of transmitting petabytes of raw sensor data to cloud servers, nodes compute deterministic SHA-256 state roots and action digests. Independent transit auditors verify historic signal actions against municipal congestion targets on Solana without exposing vehicle movements or citizen tracking.
4. **Decentralized Infrastructure (DePIN)**: Enables municipal transit authorities, regional transport operators, and private infrastructure partners to jointly deploy and operate urban corridor networks under shared verifiable rules.

---

## 3. System Architecture

```text
Physical Intersection (Radar / Sensors)
       │
       ▼
Edge Perception Pipeline (YOLOv8 + ByteTrack + Density Estimation)
       │
       ▼
Normalized TrafficState (Source-agnostic representation)
       │
       ▼
Quantum Verse Decision Engine (Queue-pressure heuristic controller)
       │
       ├──► Signal Phase Action ──► SUMO Simulation / NTCIP Controller Stub
       │
       ├──► Local Telemetry ──► Streamlit Dashboard & demo_report.md
       │
       └──► Solana DePIN Anchor Protocol (solana/programs/qvet_protocol/)
              │
              ├── Node Registration PDA: [b"node", node_pubkey]
              └── Corridor State Commitment PDA: [b"state_commitment", node_account, epoch]
```

### Layer Breakdown

1. **Perception and Tracking (`qvet_demo/perception/`)**:
   - Edge-computed vehicle tracking and lane queue estimation.
   - Perspective projection transforms 2D camera or radar coordinates into metric corridor depths.
   - Ephemeral memory: raw frames and crops are discarded immediately after feature extraction.

2. **State Normalization (`qvet_demo/state/`)**:
   - Decouples physical sensing hardware from decision algorithms via typed `TrafficState`.
   - Normalizes lane queue lengths, approach densities, flow rates, and sensor confidence.

3. **Quantum Verse Decision Engine (`qvet_demo/decision_engine/`)**:
   - Adaptive queue-pressure model evaluates starvation indices across conflicting approaches.
   - Dynamically extends arterial green phases or triggers phase transitions within safe minimum/maximum controller limits.
   - Benchmarked in SUMO microscopic simulation against standard fixed-time controllers.

4. **Solana Anchor Protocol (`solana/programs/qvet_protocol/`)**:
   - **`initialize_network`**: Sets up global DePIN governance and operator authority.
   - **`register_node`**: Registers hardware ID hashes, municipal jurisdiction codes (e.g. `TBILISI-GEO`), geographic coordinates, firmware versions, and bonded node collateral to derive node PDAs.
   - **`commit_corridor_state`**: Anchors deterministic epoch state roots, action digests, and telemetry summaries.
   - **`verify_corridor_audit`**: Enables municipal auditors to certify corridor compliance and records node uptime credit.
   - **`challenge_commitment`**: Lets the municipal operator or an active adjacent node flag a conflicting state root, slash collateral, and degrade or suspend the target identity.

5. **Web Application and 3D Visualizer (`app/`, `components/`)**:
   - Production Next.js App Router platform and digital twin visualizer.
   - Interactive Three.js WebGL canvas displaying the multi-radar QVET Node design with responsive camera controls.
   - On-chain corridor explorer with devnet polling, Node PDA and signature search, and canonical state-root verification.
   - Verified commercial proofs, regional government partner directories, and TRL progression matrix.

---

## 4. Verification and Reproducibility

Every layer of the QVET monorepo can be validated locally in under 5 minutes:

### A. Solana Protocol and Client Unit Tests

```bash
npm run test:solana
```

Validates deterministic canonical JSON serialization, 32-byte SHA-256 state root generation, action plan digests, and PDA derivation seeds.

### B. Full Web Platform and E2E Smoke Tests

```bash
npm run format:check
npm run lint
npm run typecheck
npm run build
npm run test:e2e:chromium
```

Validates strict TypeScript compilation, ESLint Next.js core web vitals, static build generation, and all 22 Playwright end-to-end browser specifications.

### C. Python Decision Engine and SUMO Simulation

```bash
# Setup Python environment
python -m venv .venv
source .venv/bin/activate  # or .venv\Scripts\Activate.ps1 on Windows
pip install -r requirements.txt

# Run full multi-stage demo sequence
python -m qvet_demo.cli.qvet demo-sequence

# Run adaptive corridor simulation benchmark
python -m qvet_demo.cli.qvet simulate --scenario 4x4 --duration 120

# Launch municipal telemetry dashboard
streamlit run qvet_demo/dashboard/app.py
```

---

## 5. Technology Readiness and Roadmap

- **TRL 1 to 4 (Complete)**: Foundational queue-pressure algorithms, camera/radar perception pipeline, state normalization, and offline simulation benchmarking.
- **TRL 5 (Current Status)**: End-to-end software validated in microscopic SUMO multi-intersection simulation; Solana on-chain anchor protocol specified and client-tested; interactive WebGL digital twin operational.
- **TRL 6 (Next Milestone)**: Bounded field corridor trial across 5 to 10 intersections with regional municipal partners (e.g. Tbilisi corridor) using hardware-in-the-loop NTCIP controller gateways and devnet state anchoring.