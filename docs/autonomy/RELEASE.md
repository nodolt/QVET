# Release guide

The hosted demo shows a deterministic replay. The portable evidence ZIP verifies the capture, quote, generated marketplace interface and a synthetic corridor sample without accessing a network or wallet. The source checkout runs the actual local settlement harness.

## Download the corridor review

1. Sign in with repository read access. Open [Autonomy verification](https://github.com/z12ob/qvet/actions/workflows/autonomy.yml) and choose a successful **push** to `main` for the commit you want. Copy the full commit SHA.
2. Under **Artifacts**, download `corridor-review-<full SHA>` to your Downloads folder. The legacy job requests 14 days of retention. Pull requests validate the package without uploading it. For older runs without an artifact, [reproduce from source](#reproduce).
3. Extract the outer ZIP. Open `REVIEW.txt` and match its SHA to the run. Compare `evidence/corridor.geojson` with `evidence/corridor-refresh.geojson` in a GIS viewer. The report applies one extent and age cutoff to both purchases. It lists contributor reward claims separately from buyer sale signatures.

The validator harness observed execution and balances using an ephemeral six-decimal SPL mint. The receipts describe that isolated run. The browser replay in `ci-evidence.zip` uses a separate synthetic MCAP. The signed settlement captures describe synthetic observations. Freshness measures observation age.

### Check the download in Windows PowerShell

Start with the outer ZIP from step 2. Use Python 3.12 and a fresh directory. This checks the candidate checksum and runs its standard-library verifier on the portable subset.

```powershell
$sha = Read-Host "Full commit SHA from the workflow run"
$review = Join-Path $env:TEMP "corridor-review-$sha"
Expand-Archive -LiteralPath "$HOME\Downloads\corridor-review-$sha.zip" -DestinationPath $review
$zip = Join-Path $review "ci-evidence.zip"
if ((Get-FileHash -Algorithm SHA256 $zip).Hash -ne (Get-Content "$zip.sha256").Split(' ')[0]) { throw "Candidate checksum mismatch" }
Expand-Archive -LiteralPath $zip -DestinationPath "$review-portable"
python "$review-portable\verify-release.py" verify $zip
```

For both purchases, keep the same shell variables. From the root of a clean checkout at that SHA, use a Python 3.12 virtual environment with the following dependencies. After installation the checks run offline.

```powershell
if ((git rev-parse HEAD) -ne $sha) { throw "Select the matching source commit" }
python -m pip install -r requirements-autonomy.txt
python -m scripts.corridor_review verify $review --source-sha $sha
```

The second check compares the receipt, first manifest and first GeoJSON byte for byte with the ZIP. It runs `scripts.verify_capture_value` on the extracted evidence, requires both artifact digests and a linked local receipt, and recomputes all four counts and the report. Both datasets report `commitment_only`. The download omits raw datasets. Offline checks cover linkage and freshness. Confirming transaction execution or balances needs the original chain data.

### Audit the refresh reward

Run `python -m scripts.verify_capture_value "$review/evidence"` to see the initial and refresh amounts in atomic units. The verifier derives each contribution ID from the signed session and ordered chunks. It checks the mission, quote window and scores, then recomputes the integer reward from the recorded cell gains. Each refresh cell must reference the observation time and quality of the same H3 cell in the first paid capture. The two reward transactions and two sales require four distinct signatures.

The signed manifest commits to the capture. The archive supplies the mission terms, cell quality and transaction records. Reproducing the arithmetic checks consistency with those inputs. Independent confirmation of the terms or transfers requires the original mission and finalized transaction evidence. Keep the signer key pinned separately when verifying a source outside your control.

### Cost per fresh requested cell

For a two-version review with sponsored checkout recovery, supply the full mission H3 set with repeated `--cell` arguments. The example uses the fixture's one requested cell, a hypothetical six-hour limit and the comparison time followed by a second evaluation six hours later. The purchase receipt carries no delivery time.

```powershell
$comparison = Get-Content "$review/evidence/corridor-comparison.json" -Raw | ConvertFrom-Json
$at = [long]$comparison.as_of_ns
python -m scripts.corridor_review cost $review --source-sha $sha --cell 872c2aa82ffffff --max-age-seconds 21600 --as-of-ns $at --as-of-ns ($at + 21600000000000)
```

Each cell counts once if a delivered point falls inside it and its last observation meets the inclusive cutoff and a paid capture window for that tile version. Tile lineage links sessions and chunks. It does not identify an individual return or measure physical accuracy. The numerator includes both finalized local rewards, including treasury fees. A later evaluation leaves that spend unchanged. Zero qualifying cells give an undefined unit cost. The v2 buyer payment and transaction fee remain separate.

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

The local validator harness opens a bounded mission through the enterprise API, publishes signed synthetic captures, rejects a redundant revisit and finalizes both the initial contribution and the eligible refresh. A separate buyer purchases each pinned corridor version and retries delivery after reopening the service. The verifier compares both delivered artifacts using the recorded extent and observation-age cutoff. The harness hashes the exact stored source dataset bytes inside its disposable state directory before exporting the redacted proof. It does not export those bytes or buyer credentials. The portable release ZIP retains the original compatibility subset; use the evidence directory for the two-version comparison.

The offline verifier links the quotes, claim addresses and delivered artifacts without a wallet. It verifies dataset commitments only unless you provide authorized exact UTF-8 source bytes through `--dataset` and `--refresh-dataset`; reformatting a source invalidates its digest. Supply `--device-key` to pin the first capture's public key instead of trusting the key supplied by the archive. Offline verification does not query a chain. A local signature is not queryable from public RPC.

Regenerate the checked-in interface from the source program with Anchor 1.2.0:

```bash
cd solana
anchor idl build -p qvet_marketplace --provider.cluster localnet -o ../.tmp/qvet_marketplace.json -- --locked
```

Compare the JSON objects with `solana/idl/qvet_marketplace.json`. Release builds (without `--candidate`) enforce a clean Git tree, record the source fingerprint, and exclude local databases and credentials from the archive.

### Review one refresh locally

Use the prerequisites above. Start from the repository root. The two local validator runs use separate disposable ledgers and the same loopback port, so run them in order. The protected harness requires evidence under `.tmp`. The reviewer stages the package outside the checkout.

```powershell
$py = ".\.venv\Scripts\python.exe"
$sha = git rev-parse HEAD
$run = "qvet-" + [guid]::NewGuid().ToString("N")
$work = Join-Path $env:TEMP $run
$data = Join-Path ".tmp" $run
New-Item -ItemType Directory -Path $work,$data | Out-Null
pnpm.cmd test:marketplace:local --evidence-dir "$data/legacy"
pnpm.cmd test:marketplace:local --device-proof --useful-coverage --evidence-dir "$data/protected"
& $py -m scripts.autonomy_release build "$work/ci-evidence.zip" --version 1.6.0 --evidence-dir "$data/legacy" --candidate
& $py -m scripts.corridor_review stage "$work/review" --archive "$work/ci-evidence.zip" --evidence-dir "$data/legacy" --source-sha $sha
```

Run this single command on the prepared directories. It also works offline.

```powershell
& $py -m scripts.corridor_review walkthrough "$work/review" --source-sha $sha --protected "$data/protected"
```

1. Follow the legacy sponsor mission. A contributor signs a fixture manifest and uploads chunks. The worker publishes a tenant-scoped WorldGraph version. The marketplace program pays the eligible contribution from escrow and rejects a duplicate claim. The journal retains a pending reservation across lost responses. Only reconciliation against finalized evidence applies the payout. The separate protected run adds a registry-bound device intent and a mission-scoped coverage fixture for one delivery.
2. Compare the stale and fresh point counts at one cutoff. A buyer purchases each version separately. After the sponsored refresh loses its response, the harness reopens the service and retries the same request. The buyer gets the original receipt and identical bytes for that version. A new version requires its own entitlement. The harness checks one debit, merchant credit, fee payer cost, transaction bytes and access after restore. Offline checks compare receipt fields, integer deltas, hashes, capture signatures and freshness. Historical packages without recovery details still use `verify`.
3. Read the [three synthetic controls](RESEARCH_REFERENCES.md#three-reflector-presence-trial) separately. The unchanged array confirms geometry. Occlusion leaves it unresolved. An identical replacement confirms geometry while identity stays unresolved. They use separate data from the purchased points. The browser fixture also has separate lineage.

The candidate manifest records a source fingerprint including untracked inputs. Compare it with `python -c "from scripts.autonomy_release import _source_fingerprint; print(_source_fingerprint())"` on the same checkout. The commit identifies the base revision only. Compare artifact hashes separately. Ask a prospective integrator for its minimum coverage, maximum false confirmation rate and acceptable price per refresh.

## Check an exported pilot bundle

`scripts/verify_pilot_bundle.py` checks a folder of results from the [local recovery exercise](PILOT_RECOVERY.md) without a network. The folder contains `results.json`, `purchase.json`, `events.json`, `summary.json`, `openapi.json` and one `<case>-raw.json` per workload, plus a `manifest.json` that maps each file name to its SHA-256.

```sh
python -m scripts.verify_pilot_bundle BUNDLE_FOLDER MANIFEST_SHA256
```

Get the manifest digest from a separate channel. The verifier rejects changed, missing or extra files and private markers, then checks that recovery counts, purchase balances, closed incidents and latency figures agree with the raw events.

## Public network gate

`pnpm solana:demo:preflight --cluster devnet` verifies cluster genesis and reads the configured marketplace and device-registry program accounts at finalized commitment. It checks the upgradeable loader, linked ProgramData and upgrade authority, and the exact cluster's six-decimal SPL USDC mint. Each check reports `not_found` or `unexpected_account` separately from a positive result. `--cluster mainnet-beta` performs the same reads without signing. Supply `--sponsor PUBLIC_KEY` to look up the replay's campaign, check its mint and derive its claim address. The command does not look up the claim or verify a payout.

Before a Devnet release, review the clean source revision and IDL; reproduce and checksum the SBF binary; confirm the cluster genesis, program address, upgrade and admin custody, settlement successor, mint, treasury, and on-chain cost. Rehearse pause, rotation, and expired sponsor recovery with the same program build. After an authorized deployment, link the independently verified executable and finalized receipt for the released revision. Verify the binary's provenance as well as the account. Local validator runs use an ephemeral six-decimal SPL mint rather than live USDC.

Anchor defaults to localnet. Run the legacy and protected checks separately; they use the same loopback port. On Linux the protected check builds both autonomy SBF files in `$HOME/.cache/qvet-sbf-output`. Windows builds them in WSL; supply the matching artifact directory to the LiteSVM runner.

```sh
python -m scripts.autonomy_context --check
pnpm test:marketplace:local --evidence-dir .tmp/release-legacy
pnpm test:marketplace:local --device-proof --useful-coverage --evidence-dir .tmp/release-device
python -m scripts.solana.test_marketplace_svm "$HOME/.cache/qvet-sbf-output" --cases 1000
```

The legacy run includes a buyer-paid purchase and a distinct sponsored buyer with zero SOL. The sponsored checkout sends to Agave, withholds the successful RPC response from the submitting API, and terminates that process before reconciliation. Two concurrent requests retry the saved offer. The run checks that the signed wire bytes, signature, fee payer and block height limit stay unchanged, the buyer is debited once, the sponsor pays one fee, the same artifact is delivered, and another tenant receives no access. The protected run verifies registry lifecycle and device-bound settlement. The `--useful-coverage` option adds a mission-bound fixture and a separate purchase of one version. The export includes dataset commitments and omits the source bytes. LiteSVM seeds the marketplace config, campaign and token accounts, executes device registration/revocation and payout instructions, and checks balances and replay. It does not test validator RPC finality, program upgrade custody, or public checkout.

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

The evidence archive leaves out the [discontinued traffic code](../legacy/TRAFFIC.md).
