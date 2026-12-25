# QVET engineering guide

Read this file before editing. Keep changes focused, typed, testable and inside the boundaries below. The [README](README.md#documentation) lists the owner document for each topic.

## Code map

QVET turns mobile radar observations into versioned WorldGraph data for autonomous machines. Sponsors fund coverage and buyers receive pinned releases.

- `qvet_autonomy/` owns capture, replay, missions, WorldGraph, freshness and exports. `qvet_autonomy/api/` owns the [enterprise API and state](docs/autonomy/ENTERPRISE_API.md). Keep `schemas/` consistent with both.
- `solana/programs/qvet_marketplace/` handles campaign escrow and USDC settlement. `solana/programs/qvet_device_registry/` handles device registration and key rotation.
- `app/`, `components/`, `content/` and `lib/` contain the website and TypeScript clients.
- `qvet_demo/` and `solana/programs/qvet_protocol/` contain [QVET Traffic](docs/legacy/TRAFFIC.md), the first application. It is discontinued and gets no new features. Keep it, its tests and its history intact, and separate from autonomy.

## Rules

- A change to behaviour updates its owner document in the same change.
- Keep radar captures, MCAP sessions and WorldGraph off-chain.
- Use integer atomic units for USDC. Never use floating point for settlement amounts.
- Preserve deterministic seeds, canonical serialization and source lineage.
- Use strict TypeScript and complete Python type annotations. Do not use `any`, `@ts-ignore`, silent exception handling or placeholder implementations.
- Never persist raw camera frames or crops of faces or plates.
- Never add secrets, keypairs, private environment files, build output or binary releases to Git. Keep private recordings and reports outside the source tree.
- Do not use the Unicode em dash character anywhere, including UI copy and metadata.
- Do not add hosting-provider-specific configuration.
- Label synthetic fixtures, recorded replay, field measurements and hosted CI separately, and tie hosted results to the tested commit. A signature proves the origin and integrity of a capture, not its physical accuracy.
- Never invent deployments, performance, customers or certifications. Check every public claim against repository evidence.
- Do not commit or push unless the repository owner asks.

## Before editing

1. Inspect the working tree and preserve unrelated changes.
2. Read the target module, nearby tests, schemas and owner document.
3. For a page, confirm whether it is marketing, a deterministic demonstration or a live integration.

## Skills

| Work                                                  | Follow                                                                                                                                                                                                                                |
| ----------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Backend, contracts, dependencies                      | [Backend verification](.agents/skills/qvet-backend-verification/SKILL.md)                                                                                                                                                             |
| Tenant access, signed evidence, recovery, tool access | [Trust-boundary review](.agents/skills/qvet-trust-boundary-review/SKILL.md)                                                                                                                                                           |
| Timing, calibration, perception                       | [Sensor replay](.agents/skills/qvet-sensor-replay/SKILL.md)                                                                                                                                                                           |
| Solana programs and settlement                        | [Solana boundaries](.agents/skills/qvet-solana-boundaries/SKILL.md)                                                                                                                                                                   |
| New dependency, dataset or algorithm                  | [Technology research](.agents/skills/qvet-technology-research/SKILL.md)                                                                                                                                                               |
| Website and public copy                               | [Brand and content](docs/marketing/BRAND_AND_CONTENT.md), [editorial web](.agents/skills/qvet-editorial-web/SKILL.md), [visual QA](.agents/skills/qvet-visual-qa/SKILL.md), [claims audit](.agents/skills/qvet-claims-audit/SKILL.md) |
| Third-party skills and MCP servers                    | [Agent tooling](docs/autonomy/AGENT_TOOLING.md)                                                                                                                                                                                       |

## Verification

Use Python 3.12, Node 22 and the pnpm version in `package.json`, from the repository root. A fresh disposable checkout can run `python -m scripts.release_checks prepare` and activate the environment it creates.

| Change           | First check                                                | Then                                                                                            | Required result                                                                |
| ---------------- | ---------------------------------------------------------- | ----------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------ |
| Upload or replay | `python -m unittest tests.autonomy.test_release_restart`   | Release fixtures                                                                                | A repeated signed completion publishes once; the device keeps its source.      |
| Permissions      | `python -m unittest tests.autonomy.test_api_matrix`        | Release fixtures                                                                                | Policy, routes and contract match; denied state is unchanged; logs stay clean. |
| Map versions     | `python -m unittest tests.autonomy.test_world_store`       | `python -m unittest tests.autonomy.test_corridor_releases`                                      | A correction creates a new version; old bytes and lineage remain.              |
| Purchases        | `python -m unittest tests.autonomy.test_corridor_checkout` | [Local validator](docs/autonomy/RELEASE.md#reproduce) and release fixtures                      | One debit per purchase; a retry returns the original receipt and bytes.        |
| Recovery         | `python -m unittest tests.autonomy.test_pilot_recovery`    | [Two fresh drills](docs/autonomy/AGENT_TOOLING.md#two-fresh-legacy-drills), protected validator | Seven publications and both paid releases return without duplicates.           |
| Docs             | `python -m scripts.autonomy_context --check`               | `python -m scripts.autonomy_context --write-docs` when a generated table is stale               | Links, paths, commands and generated tables match the code.                    |

Release fixtures need a new private directory for each run:

```sh
python -m scripts.release_gate run ../qvet-fixtures
python -m scripts.release_gate verify ../qvet-fixtures
```

Then run the full suite:

```sh
pnpm format:check
pnpm lint
pnpm typecheck
pnpm test:solana
pnpm build
pnpm test:e2e:chromium
python -m unittest discover -s tests -p "test_*.py"
```

For a known subsystem, `python -m scripts.autonomy_context --subsystems` lists its sources, invariants and checks.
