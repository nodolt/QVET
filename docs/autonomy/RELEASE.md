# QVET Autonomy evidence release

The hosted demo shows a deterministic replay. The portable evidence ZIP verifies the capture, quote, generated marketplace interface and a synthetic corridor sample without accessing a network or wallet. The source checkout runs the actual local settlement harness.

## Reproduce

Use Python 3.12, Node 22, pnpm 11.17.0, Anchor 1.2.0 for IDL generation, and Agave 3.1.10 with its preinstalled SBF platform tools. Native Linux uses its installed Cargo and Agave tools. Windows uses WSL for the validator and the host virtual environment for Python. Set `QVET_PYTHON` if the interpreter is not in `.venv`; set `QVET_WSL_TOOL_PATH` only for a nonstandard WSL tool installation. Reserve loopback port 8899.

```bash
python -m pip install -r requirements-autonomy.txt
pnpm install --frozen-lockfile
python -m scripts.verify_autonomy_demo
pnpm test:marketplace:local --evidence-dir .tmp/autonomy-evidence
python -m scripts.verify_capture_value .tmp/autonomy-evidence
python -m scripts.autonomy_release build .tmp/QVET-Autonomy-1.6.0-candidate.zip --version 1.6.0 --evidence-dir .tmp/autonomy-evidence --candidate
python -m scripts.autonomy_release verify .tmp/QVET-Autonomy-1.6.0-candidate.zip
```

Create `.tmp` before the commands. The evidence directory and output ZIP must not exist. The browser verifier accepts an optional `--sponsor` public key and derives campaign and claim addresses without signing.

The local validator harness opens a bounded mission through the enterprise API, publishes signed synthetic captures, rejects a redundant revisit and finalizes both the initial contribution and the eligible refresh. A separate buyer purchases each pinned corridor version and retries delivery after reopening the service. The verifier compares both delivered artifacts using the recorded extent and observation-age cutoff, without asserting physical change. The harness hashes the exact stored source dataset bytes inside its disposable state directory before exporting the redacted proof. It does not export those bytes or buyer credentials. The portable release ZIP retains the original compatibility subset; use the evidence directory for the two-version comparison.

The offline verifier links the quotes, claim addresses and delivered artifacts without a wallet. It verifies dataset commitments only unless you provide authorized exact UTF-8 source bytes through `--dataset` and `--refresh-dataset`; reformatting a source invalidates its digest. Supply `--device-key` to pin the first capture's public key instead of trusting the key supplied by the archive. Offline verification does not query a chain. A local signature is not queryable from public RPC.

Regenerate the checked-in interface from the source program with Anchor 1.2.0:

```bash
cd solana
anchor idl build -p qvet_marketplace --provider.cluster localnet -o ../.tmp/qvet_marketplace.json -- --locked
```

Compare the JSON objects with `solana/idl/qvet_marketplace.json`. Release builds (without `--candidate`) enforce a clean Git tree, record the source fingerprint, and exclude local databases and credentials from the archive.

## Public network gate

`pnpm solana:demo:preflight --cluster devnet` verifies cluster genesis and reads the configured marketplace and device-registry program accounts at finalized commitment. It checks the upgradeable loader, linked ProgramData and upgrade authority, and the exact cluster's six-decimal SPL USDC mint. Each check reports `not_found` or `unexpected_account` separately from a positive result. `--cluster mainnet-beta` performs the same reads without signing. Supply `--sponsor PUBLIC_KEY` to look up the replay's campaign, check its mint and derive its claim address. The command does not look up the claim or verify a payout.

Before a Devnet release, review the clean source revision and IDL; reproduce and checksum the SBF binary; confirm the cluster genesis, program address, upgrade and admin custody, settlement successor, mint, treasury, and on-chain cost. Rehearse pause, rotation, and expired sponsor recovery with the same program build. After an authorized deployment, link the independently verified executable and finalized receipt for the released revision. Account existence alone does not prove binary provenance. Local validator runs use an ephemeral six-decimal SPL mint rather than live USDC.

Anchor defaults to localnet. Run the legacy and protected checks separately; they use the same loopback port. On Linux the protected check builds both autonomy SBF files in `$HOME/.cache/qvet-sbf-output`. Windows builds them in WSL; supply the matching artifact directory to the LiteSVM runner.

```sh
python -m scripts.autonomy_context --check
pnpm test:marketplace:local --evidence-dir .tmp/release-legacy
pnpm test:marketplace:local --device-proof --evidence-dir .tmp/release-device
python -m scripts.solana.test_marketplace_svm "$HOME/.cache/qvet-sbf-output" --cases 1000
```

The legacy run includes a buyer-paid purchase and a distinct sponsored buyer with zero SOL. The sponsored checkout sends to Agave, withholds the successful RPC response from the submitting API, and terminates that process before reconciliation. Two concurrent requests retry the saved offer. The run checks that the signed wire bytes, signature, fee payer and block height limit stay unchanged, the buyer is debited once, the sponsor pays one fee, the same artifact is delivered, and another tenant receives no access. The protected run verifies registry lifecycle and device-bound settlement. Its exported files contain commitments, not source dataset bytes. LiteSVM seeds the marketplace config, campaign and token accounts, executes device registration/revocation and payout instructions, and checks balances and replay. It does not test validator RPC finality, program upgrade custody, or public checkout.

For contributor dispatch, a browser journal fences submissions per Devnet
claim across same-origin tabs. A transaction that QVET signs locally records
its signature before sending. With a wallet that signs and sends internally,
QVET first records that a signature may be unavailable. If the wallet returns
no signature, inspect wallet history; do not clear the attempt or request a
replacement based on an RPC timeout or a missing account. This journal is
browser-local, not a server accounting record. Clearing browser data or
changing devices loses that recovery state. Devnet status does not settle the
simulated demo ledger. Production accounting still requires the finalized
reconciler.

The local checkout restore scenario verifies two backup cutoffs: authenticated
intent survives in the first and finalized chain evidence restores entitlement
without another debit; when intent is missing, read-only reconciliation grants
no access. That case needs operator review, not an automatic replacement charge.

Roadside traffic control modules (`qvet_demo/`) remain separate from the Autonomy evidence archive. Field actuation requires its own release gate, including independent verification of the fallback when sensor frames stop.
