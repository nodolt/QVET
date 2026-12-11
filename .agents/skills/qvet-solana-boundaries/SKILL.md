---
name: qvet-solana-boundaries
description: Maintain QVET Solana program, settlement, attestation, and off-chain data boundaries.
---

# QVET Solana boundaries

For an ambiguous settlement, read `python -m scripts.autonomy_context --subsystem settlement --text`.
Run `python -m scripts.autonomy_context --verify-profile settlement-recovery`
before choosing the separate legacy or protected local-validator lane.

1. Read `AGENTS.md`, the target program, its IDL, typed client, canonical serialization code, and related tests.
2. Identify whether the change belongs to autonomy marketplace settlement or municipal traffic attestation. Do not mix their accounts, instructions, or clients.
3. Keep radar captures, MCAP sessions, WorldGraph tiles, and time-critical traffic control off-chain.
4. Use integer atomic units for USDC. Validate bounds before arithmetic and preserve replay protection.
5. Keep PDA seeds, program IDs, account layouts, IDLs, and TypeScript helpers synchronized.
6. Never add keypairs, secrets, funded-wallet material, fabricated signatures, or claims of live settlement without evidence.
7. Treat transaction submission as pending. Finalize off-chain accounting only through `SettlementReconciler` after finalized status, program-account validation, instruction validation, and transaction-scoped token balance validation.
8. Keep reconciliation read-only. Never place a signer or private key in the reconciliation worker.
9. Run Rust, TypeScript, Python, and cross-language parity tests that cover the changed boundary. Use `pnpm test:marketplace:local` for deployed-program escrow, payout, fee, duplicate-claim behavior, restart recovery, and durable reconciliation on an isolated local validator.

Report live-network checks separately from deterministic or mock verification.

Run `python -m scripts.autonomy_context --check` before changes to a Solana boundary. It checks local program addresses, instruction discriminators, pinned versions and both Agave verification modes. At the start of material Solana work, or if the last review is older than 30 days, run `python -m scripts.autonomy_context --review-solana` and review the relevant public releases, compatibility and advisories. The review never upgrades dependencies. Select an evidence-backed item from the [opportunity register](../../../docs/autonomy/RESEARCH_REFERENCES.md#engineering-opportunities) and record the result or precise reopening condition.

## Current Solana references

- Start with the [official agent guide](https://solana.com/developers/docs/intro/coding-with-agents) and [documentation index](https://solana.com/llms.txt). Cursor uses `.cursor/mcp.json`; keep only the documentation tools active in Cursor. Codex uses the allowlisted `.codex/config.toml` after project trust. Neither setup requires changing user settings.
- Use the official MCP's `list_sections` followed by a public documentation query. Use [Solana Development Skill 2.9.0](https://github.com/solana-foundation/solana-dev-skill/tree/a21c280e4e4175a496169fd8c63660da1ccf724d/skills/solana-dev) as the pinned companion. The optional reviewed project-local cache is `.tmp/solana-agent-skills/solana-dev/`; read its `SKILL.md` for the relevant task if present. Review the pinned tree and MIT license before refreshing it. Prefer current docs and explicit compatibility checks to speculative dependency upgrades.
- Treat remote program analysis as external disclosure. Never submit QVET source, secrets, wallet material, models, or customer/device data without explicit authorization. Use local tests, IDL parity and Clippy for private code. Do not add payment-capable tools or authorize spending.
