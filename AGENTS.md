# QVET engineering guide

Read this file before editing. Keep changes focused, typed, testable, and consistent with the product boundaries below.

## Product tracks

- `app/`, `components/`, `content/`: public website and operator interfaces.
- `qvet_autonomy/`: mobile radar capture, deterministic replay, WorldGraph, behavior, freshness, missions, rewards, and export adapters.
- `qvet_demo/`: municipal traffic perception, simulation, coordination, safety, controller, and hardware interfaces.
- `solana/programs/qvet_marketplace/`: autonomy USDC campaign escrow and contributor settlement.
- `solana/programs/qvet_device_registry/`: autonomy device registration, key epochs, rotation, revocation, and protected payout eligibility.
- `solana/programs/qvet_protocol/`: municipal traffic attestations.
- `schemas/`: canonical contracts shared across runtime boundaries.

Do not merge autonomy and municipal traffic concepts into one runtime package. Shared public copy may describe both applications, but code boundaries remain explicit.

## Product truth

- Treat deterministic fixtures, simulations, and mock settlement as demonstrations, not field results.
- Keep the 34% traffic result labelled as a same-input simulation result.
- Traffic is currently TRL 5, with TRL 6 next.
- WorldGraph is a versioned spatial model, not a photorealistic city mesh.
- Radar captures, MCAP sessions, and WorldGraph data stay off-chain.
- Solana handles autonomy campaign escrow, integer USDC settlement, and replay protection.
- Time-critical traffic decisions stay at the edge and do not wait for a blockchain transaction.
- Railway and critical-infrastructure applications are exploratory until field evidence supports stronger wording.
- Do not fabricate customers, deployments, transactions, certifications, benchmarks, or hardware performance.

## Public website

- `/` is the concise company website.
- `/autonomy` is the commercial autonomous-mobility product page.
- `/autonomy/demo` is the technical deterministic demo and must keep its provenance and prototype boundaries.
- Preserve Instrument Sans, IBM Plex Mono, the near-black editorial system, square geometry, fine rules, restrained motion, and existing accessibility behavior.
- Avoid generic AI visuals, neon crypto styling, glass effects, decorative gradients, rounded card grids, fake dashboards, and controls without a real action.
- Keep editable public copy in `content/`.
- Use `next/image` for page images and preserve poster, data-saver, reduced-motion, and WebGL fallback behavior.

## Engineering rules

- TypeScript strict mode and complete Python type annotations are required.
- Do not use `any`, `@ts-ignore`, silent exception handling, or placeholder implementations.
- Use integer atomic units for USDC. Never calculate settlement currency with floating-point values.
- Preserve deterministic seeds, canonical serialization, and source lineage.
- Never persist raw camera frames or facial or plate crops.
- Never add secrets, keypairs, private environment files, generated build output, or binary releases to Git.
- Do not use the Unicode em dash character in code, comments, documentation, metadata, or UI copy.
- Do not add hosting-provider-specific configuration.

## Before editing

1. Inspect the working tree and preserve unrelated changes.
2. Read the target module, nearby tests, schemas, and relevant documentation.
3. Confirm whether the page is marketing, deterministic demonstration, or live integration.
4. Verify every public claim against repository evidence before changing it.

## Verification

Use the repository toolchain and pinned lockfile.

```bash
pnpm format:check
pnpm lint
pnpm typecheck
pnpm test:solana
pnpm test:marketplace:local
pnpm build
pnpm test:e2e:chromium
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"
```

Run focused backend checks before the full suite. For the no-wallet proof and local marketplace test, use the [autonomy release guide](docs/autonomy/RELEASE.md). Native Linux uses its installed validator toolchain; Windows uses WSL. Rust-backed MCAP validation is opt-in and does not change the contracts:

For signed device health, the upload spool, collection evaluation and policy status, use the [collection intelligence guide](docs/autonomy/INTELLIGENCE.md). Run `python -m scripts.autonomy_context` for the source-derived route and policy index, or add `--check` to verify engineering references.

```bash
.\.venv\Scripts\ruff.exe format --check qvet_autonomy\api tests\autonomy\test_enterprise_api.py tests\autonomy\test_enterprise_api_cli.py tests\autonomy\test_ingestion_store.py
.\.venv\Scripts\ruff.exe check qvet_autonomy\api tests\autonomy\test_enterprise_api.py tests\autonomy\test_enterprise_api_cli.py tests\autonomy\test_ingestion_store.py
.\.venv\Scripts\mypy.exe --strict --follow-imports=silent qvet_autonomy\api
.\.venv\Scripts\python.exe -m unittest tests.autonomy.test_enterprise_api tests.autonomy.test_enterprise_api_cli tests.autonomy.test_ingestion_store tests.autonomy.test_workflow_store tests.autonomy.test_world_store tests.autonomy.test_settlement_reconciler
.\.venv\Scripts\python.exe -m unittest tests.autonomy.test_contracts tests.autonomy.test_missions tests.autonomy.test_rewards tests.autonomy.test_settlement
.\.venv\Scripts\python.exe -m unittest tests.test_corridor_network tests.test_ntcip_gateway tests.test_cabinet_hardware
cargo fmt --all --manifest-path solana\Cargo.toml -- --check
cargo test --workspace --all-targets --manifest-path solana\Cargo.toml
cargo clippy --workspace --all-targets --manifest-path solana\Cargo.toml -- -D warnings
```

Use `.agents/skills/qvet-backend-verification/SKILL.md` for backend contract,
traffic safety, dependency, or Solana verification work. Keep mock settlement,
deterministic simulation, physical hardware, and live-chain evidence distinct.

Use `.agents/skills/qvet-technology-research/SKILL.md` when evaluating an
external dependency, dataset, algorithm, or architecture boundary for Autonomy.

Use [sensor replay](.agents/skills/qvet-sensor-replay/SKILL.md) for timing,
calibration and perception changes. Use [trust-boundary review](.agents/skills/qvet-trust-boundary-review/SKILL.md)
for changes to tenant access, signed evidence, recovery or tool permissions.
See the [agent tooling guide](docs/autonomy/AGENT_TOOLING.md) before adopting
third-party skills or MCP servers.

For subsystem maintenance, run `python -m scripts.autonomy_context --subsystems`
then `python -m scripts.autonomy_context --subsystem settlement` or
`python -m scripts.autonomy_context --subsystem sensor-replay`. Start with the
packet's fixture verification profile. Keep live and hardware gates separate.

For interface changes, also run `pnpm qa:visual` against the production build and inspect 1440, 1280, 1024, 768, 430, 390, 360, and 320 pixel widths. Confirm keyboard navigation, focus visibility, reduced motion, image fallbacks, no horizontal overflow, and a clean browser console.

Do not commit or push unless the repository owner explicitly requests it.

For Solana work, follow [QVET's Solana boundaries](.agents/skills/qvet-solana-boundaries/SKILL.md). Use live official documentation and keep proprietary material out of remote analysis tools unless the owner approves disclosure.
