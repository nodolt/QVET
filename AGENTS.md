# QVET engineering guide

Read this file before editing. Keep changes focused, typed, testable, and consistent with the product boundaries below.

## Current product and code map

QVET collects fleet radar observations, plans coverage, versions map data in WorldGraph and delivers purchased releases to autonomy teams. Traffic control is discontinued. Keep historical material, legacy code and its regression tests intact.

- `qvet_autonomy/` owns capture, deterministic replay, missions, WorldGraph, freshness and exports. Keep radar captures, MCAP sessions and WorldGraph off-chain.
- `qvet_autonomy/api/` owns the enterprise boundary. Follow [state ownership and the API contract](docs/autonomy/ENTERPRISE_API.md) and keep `schemas/` consistent.
- `solana/programs/qvet_marketplace/` handles campaign escrow and integer USDC settlement. `solana/programs/qvet_device_registry/` handles device epochs, rotation and protected eligibility.
- `qvet_demo/` and `solana/programs/qvet_protocol/` contain legacy simulation and attestations. Keep these separate from autonomy.
- `app/`, `components/` and `content/` contain the website and operator interfaces.

Label synthetic fixtures, recorded replay, independent field measurements and hosted CI separately. A signed capture proves origin and integrity. It does not establish physical accuracy. Attribute hosted results to the exact tested commit. Never invent claims of deployments, performance, customers or certifications.

## Change decisions

Run from the repository root in Python 3.12. Use Node 22 and the pnpm version in `package.json`. Use native Linux or Windows PowerShell with Ubuntu WSL for the isolated validator. In a fresh disposable checkout use `python -m scripts.release_checks prepare`, then activate the resulting virtual environment. Keep keys, private recordings and reports outside the source tree.

| Change           | First check                                                | Broader check                                                                         | Required result                                                                                                        |
| ---------------- | ---------------------------------------------------------- | ------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------- |
| Upload or replay | `python -m unittest tests.autonomy.test_release_restart`   | [Release fixtures](#verification)                                                     | A repeated signed completion publishes once. Retain the device source until approval.                                  |
| Permissions      | `python -m unittest tests.autonomy.test_api_matrix`        | [Release fixtures](#verification)                                                     | Match the policy, registered routes and exported contract. Keep denied state unchanged and private values out of logs. |
| Map versions     | `python -m unittest tests.autonomy.test_world_store`       | `python -m unittest tests.autonomy.test_corridor_releases` and full discovery         | A correction creates a new version. Old bytes and lineage remain available.                                            |
| Purchases        | `python -m unittest tests.autonomy.test_corridor_checkout` | [Local validator](docs/autonomy/RELEASE.md) and release fixtures                      | One debit per purchase. A retry returns the original receipt and bytes.                                                |
| Recovery         | `python -m unittest tests.autonomy.test_pilot_recovery`    | [Two fresh legacy drills](docs/autonomy/AGENT_TOOLING.md) and the protected validator | Restore seven publications without duplicates and both paid releases. Preserve refusal controls.                       |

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

Run the focused checks above before the broader suite. Release fixtures use a new private output directory on each run. Run the paired commands on the same source.

```sh
python -m scripts.release_gate run ../qvet-fixtures
python -m scripts.release_gate verify ../qvet-fixtures
```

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
legacy compatibility, dependency, or Solana verification work. Keep mock settlement,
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
