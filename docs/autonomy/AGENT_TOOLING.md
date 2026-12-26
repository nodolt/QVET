# Agent tooling

QVET keeps project instructions in [AGENTS.md](../../AGENTS.md) and recurring workflows in [.agents/skills](../../.agents/skills). [Skills](#skills) explains the folders. Other agent entrypoints route to the same instructions. The repo's dependencies, product runtime, and CI do not require an agent plugin.

## Verification from the repository root

Use the [change matrix](../../AGENTS.md) and [API reference](ENTERPRISE_API.md). Run `python -m scripts.autonomy_context --check` to check every guide without running its commands. It reports broken links and headings, missing paths, unknown commands and options, API requests that differ from the application, stale generated tables, documents nobody links to and [skill problems](#skills). Refresh generated tables with `--write-docs`.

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

| Task                                   | First stop                                                                                                                                                                                    | Add an external tool only when                                                                            |
| -------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------- |
| Sensor capture and offline perception  | [Sensor replay](../../.agents/skills/qvet-sensor-replay/SKILL.md)                                                                                                                             | An authorized recording or partner format exposes a specific adapter or verification gap.                 |
| Backend, tenant isolation and recovery | [Trust-boundary review](../../.agents/skills/qvet-trust-boundary-review/SKILL.md) and [backend verification](../../.agents/skills/qvet-backend-verification/SKILL.md)                         | An explicitly scoped review needs a fuller threat model than the local checklist.                         |
| Solana, registry and settlement        | [Solana boundaries](../../.agents/skills/qvet-solana-boundaries/SKILL.md), then the pinned [solana-dev skill](../../.agents/skills/solana-dev/SKILL.md)                                       | The official guidance solves a current gap and passes QVET's pinned toolchain and local execution gates.  |
| Public copy and web UI                 | [Claims audit](../../.agents/skills/qvet-claims-audit/SKILL.md), [editorial web](../../.agents/skills/qvet-editorial-web/SKILL.md), [visual QA](../../.agents/skills/qvet-visual-qa/SKILL.md) | Existing Playwright tests or direct copy review cannot answer a specific design or verification question. |

## Skills

| Folder                      | Content                                                                                                                                                                              |
| --------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `.agents/skills`            | Active skills, one folder each. Codex, Antigravity and other clients read them here. Edit QVET's own skills only in this folder.                                                     |
| `.agents/library`           | Third-party skills by source, with licences. They load only when an agent opens one through [find-skill](../../.agents/skills/find-skill/SKILL.md). The folder may hold up to 20 MB. |
| `.agents/library/originals` | The owner's 27 notes, unchanged. A record, not skills.                                                                                                                               |
| `.claude/skills`            | Generated pointers, because Claude Code reads this folder. Do not edit them.                                                                                                         |

[INDEX.md](../../.agents/library/INDEX.md) lists every skill by type of work. [sources.json](../../.agents/library/sources.json) records each repository, commit, licence, copy date and omitted file, with QVET's notes on skills that commit, install, publish or call outside services.

After adding, renaming or editing a skill, regenerate the index and pointers, then check:

```sh
python -m scripts.agent_skills
python -m scripts.agent_skills --check
```

The documentation check includes the second command. It fails on loose files, invalid frontmatter, duplicate active names, broken links, an outdated index or pointer, a missing licence, a library over 20 MB, a lost rule from the original notes, and an active list over 8,000 characters. That total counts the name, path and description of each active skill.

- **QVET skill:** create `.agents/skills/<name>/SKILL.md` with `name`, `description` and `metadata.group`. The group must exist in [agent_skills.py](../../scripts/agent_skills.py). Put long detail in `references/` and link it. `python -m scripts.skill_originals` checks that skills still hold every rule of the [original notes](../../.agents/library/originals/README.md); its README explains how to record a reworded rule.
- **Third-party skill:** add it to sources.json with its repository, commit, licence and upstream folder, then run `python -m scripts.skill_library --recorded <source>` to copy that commit. For a pack of several skills, `entry` names the file to open first. To make a skill active, also set `active` to its folder name, and list that folder in `.gitattributes` and `.prettierignore`. The command adds its licence and `SOURCE.md`.

Update the third-party skills to their newest commits with one command:

```sh
python -m scripts.skill_library
```

Name one or more sources to update only those, and add `--dry-run` to see the changes first. The command downloads Git objects, copies the listed files unchanged and never runs them. It lists changed skills, upstream skills that are not copied, and new behaviour such as installing packages or sending data. Read the diff, write the QVET note in sources.json and run the documentation check before you keep an update. A skill with its own `commit` stays there.

Third-party text is excluded from formatting, linting and link checks, and never edited here. The `@source not` lines in [globals.css](../../app/globals.css) keep Tailwind from turning words in skill files into website CSS.

## Reviewed external tools

QVET depends on none of these. Links pin the reviewed revision.

| Tool                                                                                                                                                                                                                                                                                                       | Decision                                                                                                                                                                                                   |
| ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| [Diagram Design](https://github.com/cathrynlavery/diagram-design/tree/00d7c9184b119eb91205d659e19917bd97c5720e), MIT with third-party notices                                                                                                                                                              | Optional authoring aid. It produced the offline [ray-evidence flow](ray-evidence-flow.html). Keep output local and leave its issue-reporting hooks off.                                                    |
| [OpenAI mcpfs](https://github.com/openai/mcpfs/tree/48b359f59fb58b7d679594d42dadaa205fd2e62c), Apache-2.0                                                                                                                                                                                                  | Experiment only. Reopen if a shell-only Linux runner needs filesystem access to the resource server. Use a disposable VM without secrets; a read-only mount does not stop a tool from changing its server. |
| [Visualize](https://github.com/Aaryan1524/Visualize/tree/688a8640815cfe7de3264bc7b822ca398dfc6089), MIT                                                                                                                                                                                                    | Reference for standalone explainers. Do not import its runtime, fonts or publishing scripts.                                                                                                               |
| [Humanizer](https://github.com/blader/humanizer/tree/a32f24407364c74c812b43c15926d638bee1e072), MIT                                                                                                                                                                                                        | Reference for copy editing. QVET's evidence rules come first.                                                                                                                                              |
| [Unslop](https://github.com/heydamir/unslop/tree/896748a3220f50b16070b065941d9abba9e9b4f3), CC BY 4.0                                                                                                                                                                                                      | Reference for spacing and contrast. QVET's design system comes first.                                                                                                                                      |
| [Watermarks Remover](https://github.com/guillaumemeyer/watermarks-remover/tree/43f0c346102901656e83c06464a71931b5812687), MIT                                                                                                                                                                              | Not used. Never remove attribution, disclosures, watermarks or provenance metadata.                                                                                                                        |
| [Security threat model](https://github.com/openai/skills/tree/49f948faa9258a0c61caceaf225e179651397431/skills/.curated/security-threat-model) and [security best practices](https://github.com/openai/skills/tree/49f948faa9258a0c61caceaf225e179651397431/skills/.curated/security-best-practices) skills | Use on request for a scoped architecture review.                                                                                                                                                           |
| [Solana skills](https://solana.com/skills)                                                                                                                                                                                                                                                                 | Reference alongside the LiteSVM and Agave checks. Leave out skills that broadcast, launch tokens or handle custody.                                                                                        |
| [ROS units](https://github.com/ros-infrastructure/rep/blob/master/rep-0103.rst) and [ROS 2 MCAP storage](https://github.com/ros2/rosbag2/tree/rolling/rosbag2_storage_mcap)                                                                                                                                | Interoperability references. The sensor-replay skill owns unit, frame and calibration checks.                                                                                                              |

## Adopting a tool

1. Pin the revision and read its licence, notices, dependencies, scripts, hooks and tool declarations. Start from an inert download in ignored scratch storage.
2. Test one scoped workflow on a synthetic fixture. Record what the tool reads, writes and transmits.
3. Keep project instructions in the shared skills and preserve attribution for copied material.

A skill never grants authority to disclose private data, change configuration, contact outside parties or sign a transaction.
