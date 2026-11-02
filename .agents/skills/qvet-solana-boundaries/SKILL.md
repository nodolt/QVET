---
name: qvet-solana-boundaries
description: Maintain QVET Solana program, settlement, attestation, and off-chain data boundaries.
---

# QVET Solana boundaries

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
