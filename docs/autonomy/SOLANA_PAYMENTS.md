# Solana payments

Solana holds campaign funds and pays contributors in USDC. Sensor data, WorldGraph, scoring and mission planning run off-chain. This page owns the settlement design; the [enterprise API](ENTERPRISE_API.md) owns the routes, and the [release guide](RELEASE.md) owns the validator commands.

## How a payout works

1. A sponsor creates a campaign. The program moves the full budget into the campaign vault.
2. QVET registers missions, processes captures and issues a `RewardQuoteV1` for accepted coverage.
3. The settlement authority submits the quote ID, amount and expiry.
4. The program pays the contributor, sends the fee to the treasury and creates one claim for that quote.
5. The reconciler checks the finalized transaction before QVET records the payout as final.

QVET scores data quality off-chain. The marketplace program holds campaign funds and enforces the settlement rules. It does not evaluate radar data.

## Rules the program enforces

- Funds move only in the mint fixed at initialization, with checked integer arithmetic in atomic units.
- A payout must fit the campaign's bounty cap and remaining budget, and both the campaign and the quote must be unexpired.
- One claim account exists per campaign and quote, so a second payout for the same quote fails.
- The fee comes out of the gross reward and cannot exceed 10%.
- After expiry, the sponsor can reclaim the recorded unspent budget once.
- A device campaign also requires an active registry device with a matching key, epoch and configuration, plus an admission digest. The device key and payout recipient must differ.

Campaign and quote IDs are limited to 32 bytes. Mission state stays off-chain.

## Programs

These tables come from the checked-in IDLs in `solana/idl/`.

<!-- generated:solana-programs -->

#### `qvet_marketplace`

| Instruction                   | Signers                             | Arguments                                                               |
| ----------------------------- | ----------------------------------- | ----------------------------------------------------------------------- |
| `cancel_or_reclaim_campaign`  | `sponsor`                           | None                                                                    |
| `create_campaign`             | `sponsor`                           | `campaign_id`, `budget_atomic`, `max_bounty_atomic`, `duration_seconds` |
| `create_device_campaign`      | `sponsor`                           | `campaign_id`, `budget_atomic`, `max_bounty_atomic`, `duration_seconds` |
| `initialize_marketplace`      | `admin`, `upgrade_authority`        | `fee_bps`                                                               |
| `rotate_settlement_authority` | `admin`, `new_settlement_authority` | None                                                                    |
| `set_marketplace_paused`      | `admin`                             | `paused`                                                                |
| `settle_device_reward`        | `settlement_authority`              | `quote_id`, `amount_atomic`, `expires_at`, `proof`                      |
| `settle_reward`               | `settlement_authority`              | `quote_id`, `amount_atomic`, `expires_at`                               |

| Account             | Fields                                                                                                                                     |
| ------------------- | ------------------------------------------------------------------------------------------------------------------------------------------ |
| `Campaign`          | `sponsor`, `mint`, `vault`, `budget_atomic`, `remaining_budget_atomic`, `max_bounty_atomic`, `expires_at`, `status`, `bump`, `campaign_id` |
| `MarketplaceConfig` | `admin`, `settlement_authority`, `allowed_mint`, `treasury`, `fee_bps`, `is_paused`, `bump`                                                |
| `RewardClaim`       | `contributor`, `amount_atomic`, `settled_at`, `bump`, `quote_id`                                                                           |

#### `qvet_device_registry`

| Instruction           | Signers                                | Arguments                         |
| --------------------- | -------------------------------------- | --------------------------------- |
| `initialize_registry` | `payer`, `issuer`, `upgrade_authority` | None                              |
| `register_device`     | `issuer`, `payer`, `device_key`        | `device_id`, `configuration`      |
| `revoke_device`       | `issuer`                               | `expected_epoch`                  |
| `rotate_device`       | `issuer`, `device_key`, `new_key`      | `expected_epoch`, `configuration` |
| `rotate_issuer`       | `new_issuer`, `upgrade_authority`      | None                              |

| Account          | Fields                                                                                       |
| ---------------- | -------------------------------------------------------------------------------------------- |
| `Registry`       | `issuer`, `bump`                                                                             |
| `RegistryDevice` | `device_id`, `device_key`, `configuration`, `key_epoch`, `lifecycle_slot`, `revoked`, `bump` |

<!-- /generated:solana-programs -->

`solana/programs/qvet_protocol/` belongs to the discontinued [QVET Traffic](../legacy/TRAFFIC.md) application and takes no part in these payments.

## Governance

- The upgrade authority initializes the marketplace and signs alongside the admin. The program validates the executable and its loader-owned ProgramData account. The upgrade, admin and settlement authorities must be different keys. Initialize before making the program immutable.
- The admin pauses and resumes the marketplace. A pause stops new campaigns and payouts; a sponsor can still reclaim after expiry.
- The admin and the proposed successor both sign a settlement authority rotation. The previous key loses its authority when the rotation takes effect. The admin, mint, treasury and fee stay fixed.
- A later pause or rotation leaves earlier finalized payouts valid.

Keep the upgrade and admin authorities under separate custody. The program has no admin replacement instruction, so losing the admin key ends routine pause and rotation. Reclaiming does not close accounts, return rent or refund unsolicited transfers to a vault.

## Client and signers

`lib/solana/marketplace/` holds the TypeScript client, built on `@solana/kit`: address derivation, account decoding, submission and a mock cluster for tests.

- Keep private keys out of the browser, the repository and the upload device.
- Use separate keys for each cluster, and a separate treasury signer.
- Verify payouts on the server. A browser result is not accounting evidence.
- Use a private RPC endpoint with a fallback for production payouts.

Fee sponsorship runs in the isolated local corridor checkout. See [local Solana checkout](ENTERPRISE_API.md#local-solana-checkout) for its spending limit and signing rules.

## Reconciliation

`AutonomyWorkflowStore` persists each settlement attempt as `SUBMITTED`, `CONFIRMED`, `FINALIZED` or `FAILED`. An attempt records the program, marketplace config, campaign, vault, claim, recipient, token accounts and mint before submission. Pending attempts reserve campaign budget. Accounting changes only when a matching receipt reaches `FINALIZED`; a failed attempt releases its reservation.

`SettlementReconciler` takes a durable lease per attempt, requires finalized signature status and verifies:

- the submitted signature and transaction slot;
- exactly one `qvet_marketplace` instruction, with the expected discriminator, quote ID, gross amount and ordered accounts;
- ownership and Anchor discriminators of the config, campaign and claim;
- campaign, recipient, mint, vault, treasury and settlement authority lineage;
- vault, contributor and treasury token balance changes;
- the fee, using the on-chain basis points.

Unknown signatures, delayed finality, timeouts and missing account evidence stay pending with bounded backoff. Finalized execution errors and conflicting evidence fail the attempt. Leases expire, so another worker can resume after a crash. Unique quote, settlement, signature and claim constraints keep retries idempotent.

```powershell
.\.venv\Scripts\python.exe -m qvet_autonomy.cli reconcile-settlements `
  --state-db outputs\autonomy\workflow.sqlite3 `
  --rpc-url http://127.0.0.1:8899 `
  --worker-id local-reconciler
```

The command runs one bounded batch. It reads chain state and never signs or submits a transaction.

## Paid data access

Buyers pay for pinned corridor releases through x402 V2 with an exact USDC price. This payment path is separate from contributor escrow. See [pinned corridor releases](ENTERPRISE_API.md#pinned-corridor-releases) for the flow and [compatibility](RESEARCH_REFERENCES.md#exact-svm-compatibility) for the tested clients.

## Status

Settlement and checkout run against an isolated local validator with an ephemeral six-decimal SPL mint. The [public network gate](RELEASE.md#public-network-gate) lists the checks required before a Devnet release.
