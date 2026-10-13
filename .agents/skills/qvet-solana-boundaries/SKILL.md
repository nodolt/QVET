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
7. Run Rust, TypeScript, Python, and cross-language parity tests that cover the changed boundary.

Report live-network checks separately from deterministic or mock verification.
