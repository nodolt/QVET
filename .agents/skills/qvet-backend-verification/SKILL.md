---
name: qvet-backend-verification
description: Verify and review QVET backend changes across qvet_autonomy, qvet_demo, solana, schemas, lib, tests, and scripts. Use for backend implementation, contract changes, legacy compatibility, Solana settlement work, dependency changes, or technical due diligence.
---

# QVET backend verification

## Establish scope

1. Read `AGENTS.md` and the nearest architecture or subsystem document.
2. Inspect `git status`, the changed files, adjacent tests, and shared schemas.
3. Classify each change as autonomy, legacy simulation, Solana, or shared infrastructure.
4. Keep marketing routes and components out of scope unless the request names them.

## Preserve invariants

### Autonomy

- Use canonical JSON and domain-separated deterministic identifiers.
- Preserve observation lineage from session through chunk, contribution, quote, and receipt.
- Keep JSON USDC values in positive safe integer atomic units that also fit unsigned 64-bit limits.
- Reject malformed collections instead of filtering invalid entries. Do not coerce booleans, numeric strings or fractions into integer fields.
- Update Python contracts, JSON schemas, fixtures, and consumers together.

### Discontinued traffic code

- Read [QVET Traffic](../../../docs/legacy/TRAFFIC.md) for its status and safety limits.
- Leave `qvet_demo/` and `solana/programs/qvet_protocol/` unchanged unless the request names them.
- Run the traffic tests when a change touches the shared radar data types.
- Treat direct corridor UDP messages as unauthenticated.
- Never send commands to a physical controller during tests.

### Solana

- Read `.agents/skills/qvet-solana-boundaries/SKILL.md` before settlement or program changes.
- Preserve signer, PDA seed, mint, vault, token authority, replay, and arithmetic checks.
- Keep off-chain IDs compatible with the 32-byte on-chain identifier limit.
- Never broadcast, fund wallets, or execute live settlement during verification.

## Run focused checks first

Use the [change matrix](../../../AGENTS.md) from a project virtual environment. For permissions, run `python -m unittest tests.autonomy.test_api_matrix`. For publication or recovery, run `python -m unittest tests.autonomy.test_release_restart tests.autonomy.test_pilot_recovery` before the isolated [rehearsals](../../../docs/autonomy/AGENT_TOOLING.md). Preserve failed attempts and separate fixture, local-validator and hosted outcomes.

```powershell
.\.venv\Scripts\ruff.exe format --check qvet_autonomy\api tests\autonomy\test_enterprise_api.py tests\autonomy\test_enterprise_api_cli.py tests\autonomy\test_ingestion_store.py
.\.venv\Scripts\ruff.exe check qvet_autonomy\api tests\autonomy\test_enterprise_api.py tests\autonomy\test_enterprise_api_cli.py tests\autonomy\test_ingestion_store.py
.\.venv\Scripts\mypy.exe --strict --follow-imports=silent qvet_autonomy\api
.\.venv\Scripts\python.exe -m unittest tests.autonomy.test_enterprise_api tests.autonomy.test_enterprise_api_cli tests.autonomy.test_ingestion_store tests.autonomy.test_workflow_store tests.autonomy.test_world_store tests.autonomy.test_settlement_reconciler
.\.venv\Scripts\python.exe -m unittest tests.autonomy.test_contracts tests.autonomy.test_missions tests.autonomy.test_rewards tests.autonomy.test_settlement
.\.venv\Scripts\python.exe -m unittest tests.autonomy.test_workflow_store tests.autonomy.test_workflow_cli tests.autonomy.test_demo_bundle
.\.venv\Scripts\python.exe -m unittest tests.autonomy.test_capture_processing tests.autonomy.test_capture_rewards
.\.venv\Scripts\python.exe -m unittest tests.test_corridor_network tests.test_ntcip_gateway tests.test_cabinet_hardware
pnpm test:solana
pnpm test:marketplace:local
```

For Rust or Anchor changes:

```powershell
cargo fmt --all --manifest-path solana\Cargo.toml -- --check
cargo test --locked --workspace --all-targets --manifest-path solana\Cargo.toml
cargo clippy --locked --workspace --all-targets --manifest-path solana\Cargo.toml -- -D warnings
```

## Run repository gates

```powershell
pnpm install --frozen-lockfile
pnpm audit --audit-level moderate
pnpm format:check
pnpm lint
pnpm typecheck
pnpm build
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"
```

Run browser tests only when integration contracts, dependency updates, or public routes changed. Keep hardware, live-chain, and external-service checks separate from local passes.

## Report evidence

List passed, failed, blocked, skipped, and externally unverified checks separately. Name the exact command and failure boundary. Do not infer production readiness from deterministic tests or mocks.
