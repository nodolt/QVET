# Agent tooling

QVET keeps project instructions in [AGENTS.md](../../AGENTS.md) and recurring workflows in [.agents/skills](../../.agents/skills). Other agent entrypoints route to the same instructions. The repo's dependencies, product runtime, and CI do not require an agent plugin.

## Verification from the repository root

Use the [change matrix](../../AGENTS.md) and [API reference](ENTERPRISE_API.md). Run `python -m scripts.autonomy_context --check` to check local paths, modules, package scripts and validator wiring without executing commands from Markdown.

### Two fresh legacy drills

Use the [release environment](RELEASE.md) with the project interpreter active. Repeat in two empty disposable working directories. The read-only recovery guard requires a directory under the current checkout's `.tmp`. Keep purchase data separate from the staged delivery. On PowerShell set `$env:QVET_PILOT_RUN = ".tmp/recovery"` and create the directory with `New-Item -ItemType Directory .tmp/recovery`. In Bash use the sequence below.

```sh
export QVET_PILOT_RUN=.tmp/recovery
mkdir -p "$QVET_PILOT_RUN"
pnpm test:marketplace:local --evidence-dir .tmp/ci-evidence
python -m scripts.release_rehearsal "$QVET_PILOT_RUN"
unset QVET_PILOT_RUN
pnpm test:marketplace:local --device-proof --useful-coverage --evidence-dir .tmp/ci-device-evidence
```

Stop at the first failed command. The accounting step needs both `purchase.json` and `recovery/results.json` inside the rehearsal directory. Clear the variable before running protected coverage. On PowerShell use `Remove-Item Env:QVET_PILOT_RUN`.

## Subsystem maintenance

[Maintenance contracts](maintenance-contracts.json) identify the source of truth, owners by component, upstream references and verification profiles. The CLI generates packets from the registry and current source fingerprints. No generated packet needs to be checked in. Use the same commands in a shell, editor or local model harness. If a client does not load the root instructions or support MCP resources, invoke the CLI explicitly.

```sh
python -m scripts.autonomy_context --subsystems
python -m scripts.autonomy_context --subsystem settlement --text
python -m scripts.autonomy_context --subsystem sensor-replay
python -m scripts.autonomy_context --read-resource qvet://verification/profiles
python -m scripts.autonomy_context --verify-profile settlement-recovery
python -m scripts.autonomy_context --verify-profile sensor-evidence
python -m scripts.autonomy_context --check
```

Settlement recovery uses an isolated SQLite journal and RPC fixtures: finalized status without transaction history retains the original signature and reservation. Once complete evidence arrives, a new worker finalizes the receipt once. Sensor evidence checks a stale, occluded and incompatible revisit without retracting prior evidence. It also runs the pinned radar protocol vectors and tenant-scoped corridor consumer. Neither profile uses funded wallets, physical devices or public networks. The settlement packet lists the separate legacy, protected Agave and compiled-program lanes with their prerequisites.

Add or update a registry reference alongside its owning source, schema or tests. Invariant IDs bind to reviewed profile IDs; profile selectors and limits live in [the fixed verification catalog](../../scripts/maintenance_context.py). CI verifies links, selectors, fixture digests, program and toolchain agreement, and both profiles. The command returns status 0 on success, 1 on invalid checked metadata or failed tests, and 2 for an unknown ID, incorrect arguments or a blocked runner. Treat packet hashes as checkout fingerprints, not signatures or proof of production state.

### Optional local MCP

Install [the pinned optional dependencies](../../requirements-context-mcp.txt) in a separate environment. Launch its Python with `-B -m scripts.context_mcp` from the QVET checkout. Use a root-relative project working directory in clients that support it. Do not auto-register it in global settings.

The stdio service lists and reads named JSON resources only. Examples: `qvet://subsystems/settlement/invariants`, `qvet://subsystems/sensor-replay/contract` and `qvet://subsystems/worldgraph/schemas`. The client receives the same bytes as the CLI and a SHA-256 checksum. Schema resources contain paths and checksums, not arbitrary file contents. There are no callable tools, prompt templates, network requests, journal reads or wallet operations. Keep these engineering packets in an approved local trust boundary; choosing a local server does not prevent a cloud-backed client from forwarding its response.

```sh
python -m unittest tests.autonomy.test_context_mcp
```

Run this command in the optional MCP environment. The independent stdio client verifies both discovery (2026-07-28) and handshake (2025-11-25), byte parity and refusal of unknown resources and tool calls. Restart the server after source or registry edits to load an updated snapshot.

## Use the existing verification paths

| Task                                   | First stop                                                                                                                                                                                                                         | Add an external tool only when                                                                                                                               |
| -------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Sensor capture and offline perception  | [Sensor replay](../../.agents/skills/qvet-sensor-replay/SKILL.md)                                                                                                                                                                  | An authorized recording or partner format exposes a specific adapter or verification gap.                                                                    |
| Backend, tenant isolation and recovery | [Trust-boundary review](../../.agents/skills/qvet-trust-boundary-review/SKILL.md) and [backend verification](../../.agents/skills/qvet-backend-verification/SKILL.md)                                                              | An explicitly scoped review needs a fuller threat model than the local checklist.                                                                            |
| Solana, registry and settlement        | [Solana boundaries](../../.agents/skills/qvet-solana-boundaries/SKILL.md) and the [Solana Foundation skill](https://github.com/solana-foundation/solana-dev-skill/tree/a21c280e4e4175a496169fd8c63660da1ccf724d/skills/solana-dev) | The official guidance solves a current gap and passes QVET's pinned toolchain and local execution gates. The repo keeps no second copy of upstream guidance. |
| Public copy and web UI                 | [Claims audit](../../.agents/skills/qvet-claims-audit/SKILL.md), [editorial web](../../.agents/skills/qvet-editorial-web/SKILL.md), [visual QA](../../.agents/skills/qvet-visual-qa/SKILL.md)                                      | Existing Playwright tests or direct copy review cannot answer a specific design or verification question.                                                    |

## Candidate decisions

These are source-review decisions, not tool execution results. Links pin the reviewed source where applicable.

| Candidate                                                                                                                                              | QVET use                                                                                                                                                                                                                                                     | Decision                                                                                                                                                                                                                                                                                  |
| ------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| [OpenAI mcpfs](https://github.com/openai/mcpfs/tree/48b359f59fb58b7d679594d42dadaa205fd2e62c), Apache-2.0                                              | Give a shell-only, isolated Linux runner filesystem access to a public docs catalog or redacted fixture manifests. Reuse offline evidence bundles as the input; do not expose SQLite stores, raw captures or privileged tool endpoints.                      | **Experiment only.** The existing direct Solana docs MCP and local commands already serve agent-aware editors. No app dependency, Windows startup mount, or production service.                                                                                                           |
| [Visualize](https://github.com/Aaryan1524/Visualize/tree/688a8640815cfe7de3264bc7b822ca398dfc6089), MIT                                                | Optional standalone explainer for why occlusion does not prove removal, why a camera view is not machine state, or what a finalized payout verifies. Drive labels and numbers from a tested synthetic model; distinguish illustration from product evidence. | **Reference.** Separate HTML prototype outside Next.js. The full studio includes browser rendering, optional voice tooling and a GitHub publication workflow. Do not import the runtime, fonts or publishing scripts into QVET.                                                           |
| [Watermarks Remover](https://github.com/guillaumemeyer/watermarks-remover/tree/43f0c346102901656e83c06464a71931b5812687), MIT                          | Inspect suspicious invisible characters in authorized, human-facing Markdown before a copy edit. Treat bidirectional text and multilingual typography as contextual, not dirt.                                                                               | **Reuse the review idea, not the remover.** The service path accepts uploaded bytes and the plugin has a post-write hook. No scanning or rewriting entire trees, no detector score as proof of authorship, and no removal of attribution, disclosures, watermarks or provenance metadata. |
| [Humanizer](https://github.com/blader/humanizer/tree/a32f24407364c74c812b43c15926d638bee1e072), MIT                                                    | Optional editor reference for removing vague transitions, repetition and unsupported emphasis in public copy.                                                                                                                                                | **Local reference.** QVET's evidence requirements outrank stylistic preferences. Do not use for protected text or to conceal authorship. No plugin or CI gate.                                                                                                                            |
| [Unslop](https://github.com/heydamir/unslop/tree/896748a3220f50b16070b065941d9abba9e9b4f3), CC BY 4.0                                                  | Optional second opinion on spacing, contrast, type and interaction hierarchy.                                                                                                                                                                                | **Local reference.** QVET's editorial system and responsive contracts already own the design. Do not copy generic layout defaults or redistribute without the required attribution.                                                                                                       |
| [Diagram Design](https://github.com/cathrynlavery/diagram-design/tree/00d7c9184b119eb91205d659e19917bd97c5720e), MIT with separate third-party notices | Best fit for a static, accessible sequence diagram of tenant, device, WorldGraph, marketplace and reconciler boundaries, or for a before/after change-feed contract. Prefer it over an interactive studio when a single diagram answers the question.        | **Optional authoring aid.** Produce local output with accessible labels, no remote fonts and no private asset disclosure. Do not run issue-reporting helpers or enable auto-reporting.                                                                                                    |

Diagram Design was used for the offline [ray-evidence flow](ray-evidence-flow.html).
The static file uses QVET's monochrome palette, local font fallbacks, an
accessible SVG description and no scripts or external resources. The bundled
self-check and geometry verification passed. The issue-reporting hooks stay
unused. Visualize, Humanizer, Unslop and Watermarks Remover were not integrated.

## Highest-value mcpfs experiment

mcpfs uses Linux FUSE or virtio-fs. It projects resources and skill files into a filesystem and exposes MCP tools as executable entries. Read-only mount permissions do not prevent a tool from mutating its server. The daemon resolves tool calls and credentials; filesystem access to the mount therefore matters as much as permissions on the underlying server. Advertised skill digests verify file integrity against a manifest, not the publisher's authority or the instructions' safety. Discovery and tool calls also introduce latency and failure modes absent from reading pinned files.

Use a clean Linux runner or disposable VM with no repository secrets and the resource-only local server. The pinned experiment found `/dev/fuse` and Cargo 1.91.1 in WSL. `cargo build --locked --offline -p mcpfs-fusefs` stopped because the local index lacked `rmcp` (workspace pin 3.6.0); no filesystem mounted. Reopen if a shell-only runner needs the mount and a disposable environment already holds reviewed dependencies. Compare resource bytes, startup and retrieval against direct MCP and CLI. Do not auto-load mounted skills, execute mounted commands from untrusted servers, or mount an authenticated workspace.

## Other candidates worth keeping

- [OpenAI security threat model](https://github.com/openai/skills/tree/49f948faa9258a0c61caceaf225e179651397431/skills/.curated/security-threat-model): use on explicit request for a scoped architecture review. The narrower QVET skill guides routine tenant, capture and settlement changes. [Security best practices](https://github.com/openai/skills/tree/49f948faa9258a0c61caceaf225e179651397431/skills/.curated/security-best-practices) and [Playwright CLI](https://playwright.dev/docs/getting-started-cli) are fallback references, not replacements for local gates. Defer [Codex Action](https://github.com/openai/codex-action) until a specific CI review task warrants separate approval for credentials and source disclosure.
- [Solana skills catalog](https://solana.com/skills): use the official testing, client and program references alongside QVET's existing LiteSVM plus Agave lanes. Do not add skills that broadcast, launch tokens, or perform custody operations to the default workflow.
- [MCAP specification](https://mcap.dev/spec), [ROS frame and unit conventions](https://github.com/ros-infrastructure/rep/blob/master/rep-0103.rst), and [ROS 2 MCAP storage](https://github.com/ros2/rosbag2/tree/rolling/rosbag2_storage_mcap): references for ingest interoperability. A container does not establish units, frame semantics, range-rate sign, calibration quality, or dataset rights. Keep the QVET-specific replay skill authoritative for those checks.
- [NVIDIA NuRec skills migration](https://github.com/NVIDIA/nurec-skills): the retired repository redirects to product-specific skills. Revisit NCore conversion when a real partner needs its format, and evaluate hardware and dataset terms before adoption. No GPU stack or robotics control skill is required for the current offline replay.

## Adoption checklist

Pin the upstream revision and check the skill's own license, bundled notices, and linked references. Start with an inert download into ignored scratch storage. Read its dependencies, scripts, plugin manifests, tool declarations, hooks, and any installation or reporting paths before enabling them. A review copy is not an installed plugin and grants no permissions.

For a proposed install, verify one scoped workflow with a local synthetic fixture and record what the tool reads, writes and transmits. Keep the smallest useful project instructions in the shared skill directory. Preserve licensing and attribution for material copied beyond a citation. Never turn a skill into implicit authority to disclose private source or data, change configuration, contact an external party, or sign a transaction.
