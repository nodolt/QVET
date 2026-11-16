# QVET Autonomy Solana Payments Architecture

Status: canonical Solana strategy for the autonomy track.

## 1. Core rule

Solana is primarily QVET Autonomy's economic rail.

Use it for money movement and programmable payment flows.

Do not make hardware identity, proof-of-observation, or map storage the core reason Solana exists.

## 2. Primary Solana use cases

1. Customer-funded mapping campaign escrow.
2. USDC mapping mission rewards.
3. Contributor and fleet payouts.
4. Competition and referral reward pools.
5. Fee-sponsored/gasless contributor UX.
6. Machine-to-machine paid WorldGraph/API queries.
7. Later recurring B2B billing/subscription flows.
8. Optional future collectible/achievement assets if they improve the product.

## 3. Keep these off-chain

- radar frames;
- point clouds;
- MCAP;
- WorldGraph;
- behavior events;
- customer datasets;
- SLAM;
- map fusion;
- contributor quality scoring;
- mission routing;
- XP/levels/streaks;
- heavy analytics.

Solana receives the financial result, not the sensor-processing workload.

## 4. Stablecoin-first

MVP money unit: USDC on Solana.

Principles:

- no custom QVET token required;
- monetary values are integer atomic units;
- mint is allowlisted by exact address and token program;
- devnet and mainnet configuration are separate;
- never trust token name/symbol.

Gamification:

- XP, levels, streaks, leaderboards, and most achievements live off-chain;
- monetary rewards are USDC;
- future tokenization requires a real product/economic reason.

## 5. New program, preserve the old program

Keep:

```text
solana/programs/qvet_protocol/
```

for the original traffic track.

Create:

```text
solana/programs/qvet_marketplace/
```

for autonomy economics.

Do not overload `qvet_protocol` with unrelated campaign/payment semantics.

## 6. qvet_marketplace responsibilities

The on-chain program should be intentionally small.

It should guarantee:

- campaign escrow accounting;
- authorized budget use;
- reward amount cap;
- no duplicate settlement;
- correct mint;
- correct recipient transfer;
- cancellation/withdrawal rules;
- event emission.

It should not attempt to prove:

- the contributor drove the route;
- the radar data is true;
- the map improved;
- a behavior event is correct.

Those are off-chain QVET scoring responsibilities.

## 7. Suggested accounts

### MarketplaceConfig

- admin;
- treasury;
- settlement authority;
- allowed mint;
- fee basis points if applicable;
- paused;
- version.

### Campaign

- campaign ID;
- sponsor;
- mint;
- vault;
- total funded;
- total settled;
- start/end;
- status;
- optional campaign metadata hash/URI.

### Mission

For the initial deployment, mission state may remain off-chain.

If placed on-chain:

- campaign;
- mission ID;
- max budget;
- settled amount;
- status.

Do not create an account per micro-task if it creates unnecessary rent/state growth.

### SettlementReceipt

- settlement ID;
- campaign;
- recipient;
- amount;
- contribution reference hash or short ID;
- timestamp;
- bump.

A unique PDA derived from settlement ID provides double-pay protection.

## 8. Suggested instructions

MVP:

```text
initialize_marketplace
create_campaign
fund_campaign
settle_reward
cancel_campaign
withdraw_unspent
pause_marketplace
```

Optional later:

```text
create_mission_budget
settle_batch
update_settler
update_campaign
```

Avoid on-chain complexity unless it creates a product or security advantage.

## 9. Settlement authority model

The QVET off-chain reward engine evaluates the contribution and produces an approved `RewardQuoteV1`.

An authorized settlement service submits:

```text
settlement_id
campaign
recipient
amount_atomic
contribution_reference
```

The program enforces financial rules and transfers from the campaign vault.

The current Anchor instruction authorizes settlement through the configured `settlement_authority` signer and the campaign/config account relationships. The instruction carries the quote ID, atomic amount, and expiry. It does not accept a separate opaque approval-signature byte array. Off-chain services must validate quote lineage before the authorized signer submits the transaction.

### Marketplace governance

- The current upgrade authority initializes the marketplace and signs alongside the admin. The program validates the executable and its loader-owned ProgramData account. Use distinct upgrade, admin, and settlement authorities. Initialize before making the program immutable.
- The admin pauses and resumes the marketplace. A pause stops new campaigns and payouts. It does not stop the sponsor from reclaiming the campaign's recorded, unspent principal after expiry. Before expiry, the program rejects a reclaim, and after success it rejects a second reclaim.
- The admin and the proposed successor both sign a settlement authority rotation. The previous settlement key loses its authority when rotation takes effect. The admin, mint, treasury, and fee setting do not rotate through this instruction.
- The settlement worker checks the actual transaction signer and finalized claim. A later pause or authority rotation does not invalidate an earlier finalized payout.

Keep the upgrade and admin authorities under separate custody. Loss of the admin prevents routine pause or settlement rotation; the program exposes no admin replacement instruction. Expiry reclaim does not close accounts, return rent, or refund unsolicited token transfers to a vault.

This is honest architecture:

- QVET controls data-quality scoring;
- Solana guarantees settlement rules and funds.

Do not pretend the blockchain independently knows whether radar data is valuable.

## 10. Gasless UX

Contributors should not need SOL.

Use fee sponsorship.

Production direction:

- Solana fee sponsorship;
- evaluate Kora as the paymaster/policy layer;
- allowlist only the program, mint, accounts, and transaction shapes QVET requires.

Contributor UX:

```text
reward available
  -> contributor accepts/claims if claim flow exists
  -> QVET/Kora sponsors network fee
  -> contributor receives USDC
```

For server-initiated payouts, the contributor may not need to sign at all.

## 11. TypeScript stack

The repository already uses `@solana/kit`.

Keep it.

Current Solana documentation recommends `@solana/kit` for new TypeScript applications.

Suggested new client location:

```text
lib/solana/marketplace/
  client.ts
  addresses.ts
  instructions.ts
  accounts.ts
  payments.ts
  reconciliation.ts
```

Do not spread raw RPC construction across React components.

## 12. Backend signer security

Development:

- disposable local/devnet key.

Production:

- key-management abstraction;
- hot operational signer with limited privileges;
- separate treasury/cold custody;
- no raw private key in frontend;
- no keypair JSON in repository;
- no one production key reused across devnet and mainnet.

## 13. RPC strategy

Development:

- isolated local-validator execution through `pnpm test:marketplace:local`;
- devnet;
- deterministic mocks for unit tests.

The local-validator test builds the declared `qvet_marketplace` program for SBF and loads it as an upgradeable program under the configured ID. It checks initialization authority, pause, rotation, payout, replay rejection, expired sponsor reclaim and exact token balances using an ephemeral six-decimal SPL mint. It restarts the durable workflow and reconciles the historical payout after a later pause and rotation. It never contacts a public cluster.

Production:

- private/paid RPC;
- fallback RPC;
- monitoring;
- retry handling;
- blockhash expiration handling;
- dynamic priority-fee policy;
- confirmation policy.

Never run production payouts through public Solana RPC endpoints.

## 14. Confirmation and idempotency

Before marking a payout complete:

- verify transaction server-side;
- verify correct mint;
- verify amount;
- verify recipient;
- verify settlement ID has not been paid;
- store signature;
- wait for required confirmation policy.

A retry with the same settlement ID must never pay twice.

## 15. Reconciliation

Use a deterministic external reference.

Recommended memo pattern:

```text
QVET:<campaign_id>:<mission_id>:<settlement_id>
```

Keep a database record that links:

- reward quote;
- settlement ID;
- Solana signature;
- recipient;
- amount;
- mint;
- status.

`AutonomyWorkflowStore` persists settlement attempts through `SUBMITTED`, `CONFIRMED`, `FINALIZED`, and `FAILED`. Each live attempt binds the program, marketplace config, campaign, vault, claim, recipient, contributor token account, treasury token account, and mint before submission. Pending attempts reserve campaign budget. Final accounting changes only after a matching receipt reaches `FINALIZED`; failed attempts release their reservation. Confirmed attempts stay pending reconciliation and cannot be marked failed. Workflow snapshot schema version 3 exposes `reserved_atomic`, `available_atomic`, retry state, and lease state separately from settled spend.

`SettlementReconciler` uses a durable lease per attempt. It requires finalized signature status and then verifies:

- the submitted signature and transaction slot;
- exactly one `qvet_marketplace` instruction;
- the instruction discriminator, quote ID, gross amount, and ordered accounts;
- marketplace config, campaign, and reward claim ownership and Anchor discriminators;
- campaign, recipient, mint, vault, treasury, settlement authority, and reward lineage;
- transaction-scoped vault, contributor, and treasury token balance deltas;
- fee arithmetic using the on-chain marketplace fee basis points.

Unknown signatures, delayed finality, timeouts, malformed partial responses, and unavailable account evidence remain pending with bounded exponential backoff. Finalized execution errors and finalized conflicting evidence fail the attempt. Leases expire, so another worker resumes work after process termination. Unique quote, settlement, signature, and claim constraints preserve idempotency across restarts and duplicate workers.

Run one bounded batch with:

```powershell
.\.venv\Scripts\python.exe -m qvet_autonomy.cli reconcile-settlements `
  --state-db outputs\autonomy\workflow.sqlite3 `
  --rpc-url http://127.0.0.1:8899 `
  --worker-id local-reconciler
```

The command reads chain state only. It never signs or submits a transaction. Use a service manager or scheduler to invoke bounded batches in deployed environments.

Do not infer business state only from wallet balances.

## 16. Batched payouts

When many rewards are ready:

- group transfers where transaction/account limits permit;
- use durable payout batch IDs;
- retry idempotently;
- record per-recipient outcome.

Do not make one giant transaction that becomes an operational failure domain.

## 17. x402 and MPP

Machine-to-machine payment is highly aligned with QVET.

Potential customer flow:

```text
AV agent
  -> GET /v1/world/tiles/{id}
  <- 402 payment requirement
  -> signs USDC payment
  -> QVET verifies/settles
  <- WorldTileV1
```

For new x402 work:

- use x402 V2;
- do not use V1 `X-PAYMENT` fields;
- support exact prices first;
- cap spend on any autonomous client;
- verify mint/recipient/network/expiry/replay;
- use reference SDKs rather than handwritten header/transaction validation.

MPP is also relevant for metered sessions. Do not implement both in the first milestone unless the demo requires it.

## 18. Recurring B2B billing

Later, evaluate Solana's Subscription Delegation Program for:

- enterprise monthly WorldGraph access;
- capped recurring data budgets;
- billing authorization without signing every payment.

This is not required for the initial vertical slice.

## 19. Token Extensions

Token-2022 may be useful later for:

- non-transferable achievements;
- transfer hooks;
- required metadata;
- specialized reward assets.

Do not use Token Extensions just because they exist.

For MVP USDC payouts, integrate the real supported stablecoin/token program cleanly.

## 20. Threat model

### Double payout

Defense:

- unique settlement PDA;
- DB unique constraint;
- idempotent worker.

### Unverified Mint Substitution

Defense:

- exact mint allowlist;
- exact token program validation.

### Frontend lies about settlement

Defense:

- backend chain verification.

### Drained fee sponsor

Defense:

- Kora/policy allowlist;
- max fee/outflow;
- rate limits;
- separate sponsor wallet.

### Compromised application server

Defense:

- limited settler authority;
- campaign budget caps;
- signer in managed key infrastructure;
- pause capability;
- alerting.

### Replay

Defense:

- unique settlement IDs;
- expiries for authorizations;
- transaction and business idempotency.

### Arithmetic

Defense:

- checked integer arithmetic only;
- basis points or fixed-point integers;
- never floating-point money.

## 21. Solana demonstration sequence

Minimum compelling flow:

1. Sponsor creates campaign.
2. Campaign receives SPL USDC.
3. WorldGraph marks a stale cell.
4. QVET creates off-chain mission.
5. Replay session covers the cell.
6. Reward engine approves 2.50 USDC.
7. `settle_reward` transfers from campaign escrow to contributor wallet.
8. UI shows mission, contribution, amount, signature, and updated freshness.
9. Optional: paid WorldGraph tile endpoint demonstrates x402 V2.

The blockchain is visibly necessary because actual economic settlement happens there.

## 22. Current Solana implementation migration

Existing traffic Solana logic includes:

- bonded node collateral;
- state commitments;
- challenges/slashing;
- municipal audit roots.

Do not delete it.

Do not present it as the primary Solana architecture for the autonomy product.

Build `qvet_marketplace` beside it and make the autonomy UI/client use the new payment path.

## 23. External references to keep current

Before implementing production payment code, developers should check current official documentation for:

- Solana Payments;
- `@solana/kit`;
- fee abstraction and Kora;
- x402 V2 / MPP;
- Subscription Delegation Program;
- Token/Token-2022 behavior;
- production readiness.

Payment APIs evolve faster than QVET's data contracts. Do not rely on stale snippets in documentation when current official API signatures disagree.
