---
name: qvet-solana-boundaries
description: "Start here for any QVET Solana change: programs, settlement, attestation and off-chain data. Then solana-dev for general methods."
metadata:
  group: backend
---

# QVET Solana boundaries

For an ambiguous settlement, read `python -m scripts.autonomy_context --subsystem settlement --text`.
Run `python -m scripts.autonomy_context --verify-profile settlement-recovery`
before choosing the separate legacy or protected local-validator lane.

1. Read `AGENTS.md`, the target program, its IDL, typed client, canonical serialization code, and related tests.
2. Identify whether the change belongs to autonomy marketplace settlement or legacy municipal attestation. Do not mix their accounts, instructions, or clients.
3. Keep radar captures, MCAP sessions, WorldGraph tiles, and legacy control decisions off-chain.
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
- Use the official MCP's `list_sections` followed by a public documentation query. Use the pinned [solana-dev skill](../solana-dev/SKILL.md) for general methods. These boundaries win over it: it installs tools, shows deploy commands, defaults some lookups to mainnet and describes hosted signers. Refresh it only with `python -m scripts.skill_library solana-foundation`, then review the diff and its MIT license. Prefer current docs and explicit compatibility checks to speculative dependency upgrades.
- Treat remote program analysis as external disclosure. Never submit QVET source, secrets, wallet material, models, or customer/device data without explicit authorization. Use local tests, IDL parity and Clippy for private code. Do not add payment-capable tools or authorize spending.
