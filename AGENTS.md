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

This guide and the [brand guide](docs/marketing/BRAND_AND_CONTENT.md) win over any skill. A skill never allows committing, pushing, deploying, installing packages, enabling hooks or using secrets; ask the owner first. Use the fewest skills that fit the task.

| Work                                         | Start with                                                                                                              | Then, if needed                                                                                                                                                                                                                                                                                      |
| -------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Plan a substantial change                    | [dev-discipline](.agents/skills/dev-discipline/SKILL.md)                                                                | [to-spec](.agents/skills/to-spec/SKILL.md), [agent-orchestration](.agents/skills/agent-orchestration/SKILL.md)                                                                                                                                                                                       |
| Dependency, dataset or algorithm             | [technology research](.agents/skills/qvet-technology-research/SKILL.md)                                                 | [agent tooling](docs/autonomy/AGENT_TOOLING.md) for skills and MCP servers                                                                                                                                                                                                                           |
| Backend, contracts, scripts                  | [backend verification](.agents/skills/qvet-backend-verification/SKILL.md)                                               | [trust-boundary review](.agents/skills/qvet-trust-boundary-review/SKILL.md)                                                                                                                                                                                                                          |
| Timing, calibration, perception              | [sensor replay](.agents/skills/qvet-sensor-replay/SKILL.md)                                                             | None                                                                                                                                                                                                                                                                                                 |
| Solana programs and settlement               | [Solana boundaries](.agents/skills/qvet-solana-boundaries/SKILL.md)                                                     | [solana-dev](.agents/skills/solana-dev/SKILL.md) for general methods, [trust-boundary review](.agents/skills/qvet-trust-boundary-review/SKILL.md)                                                                                                                                                    |
| Security                                     | [trust-boundary review](.agents/skills/qvet-trust-boundary-review/SKILL.md)                                             | [security-hardening](.agents/skills/security-hardening/SKILL.md)                                                                                                                                                                                                                                     |
| QVET page or section                         | [editorial web](.agents/skills/qvet-editorial-web/SKILL.md) with the [brand guide](docs/marketing/BRAND_AND_CONTENT.md) | [visual QA](.agents/skills/qvet-visual-qa/SKILL.md), [claims audit](.agents/skills/qvet-claims-audit/SKILL.md)                                                                                                                                                                                       |
| Design direction and restraint               | [anti-slop](.agents/skills/anti-slop/SKILL.md)                                                                          | [headline-copy](.agents/skills/headline-copy/SKILL.md), [design-polish](.agents/skills/design-polish/SKILL.md)                                                                                                                                                                                       |
| CSS and visual detail                        | [css-craft](.agents/skills/css-craft/SKILL.md)                                                                          | [interaction-precision](.agents/skills/interaction-precision/SKILL.md), [native-feel](.agents/skills/native-feel/SKILL.md), [dark-surfaces](.agents/skills/dark-surfaces/SKILL.md), [design-polish](.agents/skills/design-polish/SKILL.md), [ui-stress-test](.agents/skills/ui-stress-test/SKILL.md) |
| Motion                                       | [motion-design](.agents/skills/motion-design/SKILL.md)                                                                  | [motion-code](.agents/skills/motion-code/SKILL.md), [microinteractions](.agents/skills/microinteractions/SKILL.md)                                                                                                                                                                                   |
| UX and flows                                 | [ux-laws](.agents/skills/ux-laws/SKILL.md)                                                                              | [ux-behavior](.agents/skills/ux-behavior/SKILL.md), [site-features](.agents/skills/site-features/SKILL.md)                                                                                                                                                                                           |
| Accessibility                                | [accessibility](.agents/skills/accessibility/SKILL.md)                                                                  | [web-design-guidelines](.agents/skills/web-design-guidelines/SKILL.md) for a code review                                                                                                                                                                                                             |
| Charts, maps and data diagrams               | [data-visualization](.agents/skills/data-visualization/SKILL.md)                                                        | [accessibility](.agents/skills/accessibility/SKILL.md), [claims audit](.agents/skills/qvet-claims-audit/SKILL.md)                                                                                                                                                                                    |
| Next.js, React and speed                     | [vercel-react-best-practices](.agents/skills/vercel-react-best-practices/SKILL.md)                                      | [perceived-speed](.agents/skills/perceived-speed/SKILL.md)                                                                                                                                                                                                                                           |
| Copy                                         | [headline-copy](.agents/skills/headline-copy/SKILL.md)                                                                  | [claims audit](.agents/skills/qvet-claims-audit/SKILL.md)                                                                                                                                                                                                                                            |
| Search visibility                            | [technical-seo](.agents/skills/technical-seo/SKILL.md)                                                                  | [headline-copy](.agents/skills/headline-copy/SKILL.md)                                                                                                                                                                                                                                               |
| Website release check                        | [website-qa](.agents/skills/website-qa/SKILL.md)                                                                        | [visual QA](.agents/skills/qvet-visual-qa/SKILL.md), [accessibility](.agents/skills/accessibility/SKILL.md), [webapp-testing](.agents/skills/webapp-testing/SKILL.md), [e2e-tester](.agents/skills/e2e-tester/SKILL.md)                                                                              |
| Debugging                                    | [systematic-debugging](.agents/skills/systematic-debugging/SKILL.md)                                                    | [verification-before-completion](.agents/skills/verification-before-completion/SKILL.md)                                                                                                                                                                                                             |
| Code review                                  | [surgeon-reviewer](.agents/skills/surgeon-reviewer/SKILL.md)                                                            | [verification-before-completion](.agents/skills/verification-before-completion/SKILL.md)                                                                                                                                                                                                             |
| Anything else, or a skill named by the owner | [find-skill](.agents/skills/find-skill/SKILL.md)                                                                        | [skill index](.agents/library/INDEX.md)                                                                                                                                                                                                                                                              |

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
