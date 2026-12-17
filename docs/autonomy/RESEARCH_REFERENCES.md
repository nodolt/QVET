# QVET Autonomy Engineering References

These references are guidance, not frozen API contracts. Check current official documentation before implementing integrations.

## Automotive/map interoperability

- NDS.Live: automotive map delivery, dynamic updates, tiling, ADAS/automated-driving use cases.
- ASAM OpenDRIVE: static road-network description and simulation interchange.
- H3: hierarchical geospatial index suitable for coverage, freshness, mission demand, and analytics partitioning.
- MCAP: timestamped multimodal robotics/sensor log container suitable for capture/replay.

## Solana

- Solana Payments documentation: stablecoin payments, fee abstraction, payouts, production readiness.
- Solana Kit: current recommended TypeScript SDK.
- Kora: fee sponsorship/paymaster with transaction policy.
- x402 V2 and MPP: machine/agent payments for HTTP resources.
- Subscription Delegation Program: future recurring/capped billing.
- Token Extensions: optional advanced token behavior when product needs it.

## Design interpretation for QVET

- NDS.Live is an export/interoperability target, not the canonical internal model.
- OpenDRIVE is a static road-network interchange format, not a live WorldGraph database.
- H3 is a coverage/economics index, not a lane geometry replacement.
- MCAP is an engineering/replay format, not a customer query database.
- Solana is the payment/economic plane, not the sensor-data plane.

## Current Solana implementation note

The existing repository already uses `@solana/kit`. Keep current Kit-based architecture for new TypeScript payment clients instead of reintroducing legacy `@solana/web3.js` unless a dependency forces it.

## Current technology decisions

| Requirement                    | Decision                                                                                                                                                                                                                                                          | Revisit when                                                                           |
| ------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------- |
| Geographic tile discovery      | Keep SQLite and add RTree feature envelopes. Use exact stored bounds to remove float32 index false positives. Use H3 separately for mission economics, not as a geometry predicate.                                                                               | Exact spatial joins or concurrent distributed writers justify a PostGIS evaluation.    |
| Repeat-visit mapping           | Experiment with pose-only versus small_gicp. Use KISS-ICP as a separate LiDAR odometry baseline. Treat Multi-Mapcher as a research reference, not a GPL code import.                                                                                              | Held-out visits show an accuracy benefit and acceptable latency and memory.            |
| Recorded evidence              | Evaluate a small, attributed Boreas release in an external benchmark store using pyboreas. Scanning radar data does not substitute for QVET Doppler observations. Use PriorEye, HeLiPR, and View of Delft as research references, not commercial training inputs. | An exact release, intended use, consent, and rights pass review.                       |
| Paid machine access            | Retain the opt-in r402 buyer against a pinned local release. Preserve the durable purchase ledger and separate contributor escrow. Require owned captures and recorded calibration evidence for commercial releases.                                              | Recheck a named buyer's client, approved terms and facilitator.                        |
| Specifications and agent tools | Keep product contracts and acceptance tests authoritative. Use small requirement and scenario sections in existing documents. Trial OpenSpec on a cross-runtime change only if it reduces review or handoff cost without duplicating the contracts.               | A concrete change needs separate proposals, deltas, and archive history across agents. |

The extent verification command is `python -m unittest tests.autonomy.test_world_store tests.autonomy.test_enterprise_api`. It exercises the v1 backfill, antimeridian queries, new versions, tenant filtering, and pagination on temporary databases. [SQLite RTree precision](https://www.sqlite.org/rtree.html#roundoff_error), [RFC 7946 §5.2](https://www.rfc-editor.org/rfc/rfc7946.html#section-5.2), [PostGIS geometry intersections](https://postgis.net/docs/ST_Intersects.html), and [OGC API Features](https://ogcapi.ogc.org/features/) provide comparison points. QVET does not claim GeoJSON or OGC API Features conformance for its coverage endpoint.

## Signed capture transport

Adopt opt-in gzip for chunk uploads. Keep identity as the default. A local comparison of CPython 3.12 gzip and python-zstandard 0.25.0 (BSD-3-Clause) exercised the same 13 signed Boreas research chunks over HTTP, including a lost acknowledgment. Both reduced completion time under simulated upload delay. Zstandard saved 38,090 more body bytes on retry and used less codec CPU, but missed the 10% additional median completion improvement required on both recording paths. Revisit Zstandard on a representative board with weakly compressible captures. Require measured field data before changing device defaults.

The spool and API own HTTP coding. Preserve the original queue, signed commitments and storage format across changes. Run `python -m unittest tests.autonomy.test_capture_spool tests.autonomy.test_enterprise_api` for fallback, replay and decoder limits. Follow [HTTP content coding negotiation](https://www.rfc-editor.org/rfc/rfc9110.html#section-12.5.3) and the [Zstandard HTTP window limit](https://www.rfc-editor.org/rfc/rfc9659.html#section-3).

## Exact SVM compatibility

The [upstream Python x402 2.30.0 SDK](https://pypi.org/project/x402/2.30.0/) (Apache-2.0) rejected the QVET loopback offer because its SVM client recognizes a fixed set of network identifiers. An offline SDK transaction preserved the offered memo but used a version-0 message, two required signers, and two compute-budget instructions. The existing buyer-paid checkout rejected that transaction. This vector made no network calls. The [reference TypeScript implementation](https://github.com/x402-foundation/x402/tree/main/typescript/packages/mechanisms/svm) also models fee sponsorship; it was reviewed, not executed.

**Adopt for local compatibility testing.** Run `pnpm test:marketplace:local --x402` against a fresh two-release synthetic MCAP fixture. The upstream [r402 HTTP and exact SVM clients](https://github.com/qntx/r402) 0.22.0 (MIT or Apache-2.0) accept the validator's real genesis. The buyer requires at least one point in the requested bounds within six hours and a price of 10,000 atomic units of the local six-decimal test mint.

The client signed the legacy sponsored offer but omitted `blockhash`, `buyer` and `lastValidBlockHeight` when echoing the payment terms. QVET rejected the mismatch with HTTP 422 before inspecting the transaction. The [opt-in version-0 profile](ENTERPRISE_API.md#independent-local-x402-buyer) keeps the seller's policy outside the echoed exact SVM fields. The upstream client paid for version 2 and recovered the same receipt and 5,464 bytes after relay interruption and API restart. The consumer found 12 fresh points. Version 1 had zero. The validator recorded a single 10,000-unit debit and matching credit for the machine buyer.

An earlier buyer checked only the receipt fields and signature status. It accepted another customer's successful transaction and slot for the same release and price. The buyer now retrieves the [finalized transaction](https://solana.com/docs/rpc/http/gettransaction) and checks the actual signers, memo, mint and both token balance changes before accepting delivery. The harness repeats the substitution against the recovery path.

On the same refresh, the local legacy buyer used 447 wire bytes, 21,033 compute units and 10,000 sponsor lamports. The upstream buyer used 501 bytes, 21,333 units and 10,001 lamports. The measured benefit is client interoperability. The regenerated release digest depends on capture time. Compare `x402.artifact_sha256` to `refresh_corridor_artifact_sha256` within each evidence file.

The local test harness owns this optional Rust dependency graph. Remove the `--x402` path and native buyer to retire it without changing the default checkout or the Anchor workspace. The locked Solana client still uses curve25519-dalek 4.1.3. The x86-64 build requires stable Rust under the [RustSec advisory](https://rustsec.org/advisories/RUSTSEC-2026-0620.html). Recheck dependency support before wider use. An external facilitator, public-network execution and commercial data rights remain separate gates.

## Engineering opportunities

Use `python -m scripts.autonomy_context --check` for deterministic repository checks. Run `python -m scripts.autonomy_context --review-solana` for the dated public source inventory, then inspect release notes and advisories for affected versions. Review ABI, signer, custody and dependency changes before adoption.

| Capability                       | Status and current evidence                                                                                                                                                                                                              | Next test and reopening condition                                                                                                                                                                                                                                                                                                                      |
| -------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Generated program clients        | **Trial:** Codama 1.11.1, nodes-from-anchor 1.5.7 and JS renderer 2.9.1 generated both autonomy clients. Legacy reward, protected reward and device revoke matched the existing wire and account/PDA expectations at integer boundaries. | Adopt when a pinned generator lock, deterministic drift gate and complete used-instruction, account and error parity pass. Keep the deployed ABI and Python verification independent.                                                                                                                                                                  |
| Program execution                | **Adopt:** LiteSVM, via solders 0.29.0, runs a seeded token conservation and rollback matrix on the two local SBF artifacts. Agave retains RPC, finality, bootstrap and release checks.                                                  | Add Trident when a maintained harness adds coverage beyond the fast matrix at the workspace's SBF and Anchor versions. Compare Surfpool when a reference client requires its test profile.                                                                                                                                                             |
| Stablecoin commerce and custody  | An independent r402 0.22.0 client completed an exact SVM purchase on a local test mint. QVET supplied fee sponsorship and durable fulfillment.                                                                                           | Validate a named buyer's client and facilitator with approved fee, custody and retry terms. Evaluate Kora or Keychain if the sponsor policy or signer boundary requires it. Scope recurring or metered protocols to an identified workflow.                                                                                                            |
| Protocol scale and observability | **Defer:** preserve Anchor and shared escrow rules. Pinocchio, batch/Merkle claims, Yellowstone gRPC, Carbon, Microscope and MagicBlock solve different scale problems.                                                                  | Profile paid throughput, writable contention, fees and finalized-event lag. Compare options only when the budget or latency target fails. Try Lighthouse when an external signer needs an independently verifiable postcondition that the current fixed message cannot express.                                                                        |
| Device trust                     | **Active registry; bench gated:** device epoch and revocation bind protected payout; enrollment proves attribution, not physical accuracy.                                                                                               | Verify the exact secure element and MCUboot or platform boot chain. Evaluate Solana Attestations when an independent credential issuer needs portable calibration evidence. Use per-device keys; do not duplicate the registry.                                                                                                                        |
| Perception and exports           | **Research:** Boreas-RT, small_gicp, KISS-ICP, Stone Soup, DRO/RadLoc, IMU fusion, ONNX, Arrow, Parquet and DuckDB have bounded offline evidence. Thinning lost freshness.                                                               | Keep full capture. Reopen Multi-Mapcher, PriorEye, GTSAM/RIO, Open3D and TrackEval with a rights-cleared independent route or labels. Evaluate Zenseact, HeLiPR, View of Delft, PDAL/GeoParquet, OpenLABEL/OSI/OpenDRIVE/OpenSCENARIO, esmini, SCENIMINI, NDS.Live and ROS 2/Autoware when a defined consumer and required source labels justify them. |
| Models and infrastructure        | **Selective use:** SQLite RTree handles geographic queries, H3 handles allocation, and edge models remain shadow where the rule baseline won.                                                                                            | Reopen PostGIS after writer contention or exact-shape requirements, OpenTelemetry after measuring recovery/lag, MLflow after a real model-governance need, and PyO3/Axum/Tokio after profiles justify the boundary. Add Better Auth, Drizzle, Coolify or Umami only for an identified portal, schema, deploy or analytics job.                         |
| Engineering tooling              | **Review:** keep source context and official skills single-sourced.                                                                                                                                                                      | Apply Semgrep, Gitleaks, Trivy and OWASP/Cloudflare guidance to authorized artifacts. Trial OpenSpec or codebase analysis only on cross-runtime change that needs it; defer duplicate orchestration, memory and coding-agent workflows. Use ZAP only against an authorized isolated target.                                                            |

Two generations from the checked-in IDLs produced identical trees on Node 22.23.3 (28 marketplace files and 17 registry files). Locked Kit 8.4.0 produced 11 strict TypeScript errors: the address encoder rejects the generated `Address | HasAddress` arguments. [Kit 8.5.0](https://github.com/anza-xyz/kit/releases/tag/v8.5.0) added that encoder support; the isolated trial tested 8.6.0 and compiled both clients without errors.

The generated instructions matched legacy and protected settlement bytes, canonical PDAs and account roles at integer boundaries. Positive account vectors matched all three campaign modes and the registry's maximum epoch. The generated raw decoders still read a wrong Campaign or RegistryDevice discriminator as a field value and accept a campaign remaining balance above its budget. Keep the guarded client. Reopen with the smallest verified compatible Kit version, checked account owner and discriminator before parsing, preserved domain validation, full claim/config/error parity, and wallet/validator/bundle tests. Do not replace the independent Python verifier.

An isolated rerun generated both clients from the checked-in IDLs and matched
the existing decoder against finalized Agave campaign account bytes, including
the remaining atomic balance. Instruction parity still covers legacy and
device-protected settlement and device revocation. Keep broader account, error
and wallet parity as adoption gates. The LiteSVM lane now covers payout
sequences around pause, device rotation, revocation, expiry and sponsor
reclaim. Bootstrapping and settlement-authority rotation stay in the Agave
lane. Revisit Trident when it supplies meaningful additional coverage of
randomized campaign creation and governance sequences.

For runtime and client compatibility, the Solana workspace owner runs
`python -m scripts.autonomy_context --review-solana` before changing toolchain
pins. Review Node patch releases independently from a Kit upgrade. Reopen Kit
8.6 with strict wallet, decoder and IDL parity checks before adopting generated
clients. An unavailable advisory endpoint is an unknown result, not a clean scan.

## Recorded repeat-visit result

Run `python -m scripts.boreas_repeat_visit` to reproduce the original pose-only versus trimmed reciprocal-nearest rigid registration comparison. [Boreas original Velodyne release](https://registry.opendata.aws/boreas/), University of Toronto ASRL, CC BY 4.0. The harness fetches four sweeps, two bounded CSV prefixes and two calibration matrices into memory from the official bucket. It emits object URLs, byte counts and SHA-256 for each input and publishes no raw data. The larger benchmark below extends this baseline.

## Downstream corridor localization

A localization consumer uses historical corridor geometry to correct a later vehicle pass. `scripts.localization_inputs` selects fixed Boreas-RT windows under the [ASRL CC BY 4.0 data license](https://github.com/utiasASRL/pyboreas/blob/master/DATA_LICENSE.md). The December 3, 2024 pass supplies the prior; December 10 and 23 are separate test drives on the same corridor. Reference poses select overlapping windows, place the previous measurements, supply one identical initial pose per test pass, and score later estimates. No later reference enters the estimator, its scan alignment or its search windows. This is a local absolute localization benchmark, not a Boreas leaderboard score.

The prior retains LiDAR XYZ and planar radar XY separately, with latest observation times and distinct sweep support per voxel. Support is a heuristic, not calibrated uncertainty or verified object staticness. `scripts.worldgraph_localization` pins exact input and release hashes. KISS-ICP runs on sampled LiDAR sweeps without deskew; small_gicp corrects odometry against the historical LiDAR geometry. A separately gated planar matcher tests radar without inventing elevation or Doppler. The injected initializer adds 2 m of lateral bias and 2 degrees of yaw. The withheld-input condition removes every other pair of LiDAR map updates but keeps the same LiDAR odometry; it does not simulate a sensor outage.

The historical LiDAR prior reduced recorded planar RMSE from 0.747 to 0.235 m and from 1.788 to 0.263 m, with 46 estimates per test drive. The radar matcher contributed no accepted corrections on the recorded conditions. Keep localization as offline research: these short clips on one corridor do not justify operational or navigation claims, and host latency exceeded the sampled scan period. Keep third-party data and derivatives out of the product catalog and rewards. The prior does not change the separate shadow decision for the trained reobservation model.

```sh
python -m scripts.localization_inputs .tmp/localization-inputs
python -m scripts.worldgraph_localization build .tmp/localization-prior .tmp/localization-inputs --input-sha256 INPUTS_JSON_SHA256
python -m scripts.worldgraph_localization query .tmp/localization-prior --prior-sha256 RELEASE_JSON_SHA256 --center 0 0 --radius 20 --modality lidar --limit 50
python -m scripts.worldgraph_localization evaluate .tmp/localization-prior .tmp/localization-inputs .tmp/localization-results --input-sha256 INPUTS_JSON_SHA256 --prior-sha256 RELEASE_JSON_SHA256
```

Use the optional research dependencies and SHA-256 of `inputs.json` and `release.json`. The input acquisition caps the inventory at 1.2 GB. Evaluation emits per-frame poses and errors in `poses.jsonl` and per-drive error, coverage and compute metrics in `metrics.json`. The next evaluation should hold out a second corridor and use a rights-cleared QVET device pass with independent pose measurements.

## Recorded perception replay

### Guarded ray evidence and verification missions

The [evidence flow](ray-evidence-flow.html) separates a physical observation,
a shadow change result, and sponsor-approved fixture verification. A LiDAR
crossing provides evidence inside a guarded target, not clearance of the
whole voxel. A return in front is occlusion; no usable ray is unknown. Radar
hits remain positive evidence and radar does not clear space. No released
commercial data, reward contract or settlement instruction changed.

The pinned [Boreas-RT](https://github.com/utiasASRL/pyboreas/blob/master/DATA_RT_REFERENCE.md)
replay uses two development sweeps on December 3 and four sweeps each on
December 10 and 23. These are separate visits on one corridor using the same
research platform, not verified independent operators. The experiment uses
the published LiDAR poses and per-return timing, discards unsupported returns
and only interpolates with poses no later than the scan midpoint. Its
18 cm target guard is a conservative experiment parameter, not a calibrated
uncertainty estimate. Keep the CC BY 4.0 inputs and all derivatives outside
commercial inventory.

| Candidate                           | Executed result and decision                                                                                                                                                                                                                                                                                                                                                                                                                           |
| ----------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| OctoMap 1.10.0                      | Executed a C++ hit/free/unknown reference on the same admitted LiDAR returns. Uses one-metre cells and hit precedence, a different model from guarded per-ray classification. Reference only; no runtime dependency.                                                                                                                                                                                                                                   |
| NumPy and Rust                      | Byte-exact classifications over 1,249,008 ray-target pairs. Median batch decode, transfer, classification and aggregation took 74.2 ms with NumPy and 19.4 ms with the Rust executable. Including source read, decode and projection, medians were 146.1 and 94.3 ms; p95 was 186.4 and 109.0 ms respectively. Keep the native path opt-in for replay. The 147,456-byte Windows release binary does not establish edge packaging or field performance. |
| Blind resurvey                      | Used development ray counts to rank eight targets and exposed both test visits only for scoring. Neither the ranked nor uniform selection produced a selected target with usable evidence on both visits (0/8 each at the same assumed 12,000 atomic units). No measured field resolution cost or basis for adopting the targeting policy.                                                                                                             |
| Analytic change controls            | Seven labeled fixture cases exercise addition, removal, stable geometry and four unresolved cases. The incumbent supports stability but receives no displacement evidence for addition or removal. The shadow kernel supports the two injected changes without promoting the four unresolved cases. These are geometry controls, not physical change accuracy.                                                                                         |
| Independently labeled data          | [MultiChange3D](https://3dom-fbk.github.io/multichange3d/) data restrict commercial use. The [Subiaco processed pairs](https://huggingface.co/datasets/ibrahim80876/Change-Detection-LiDAR-Dataset) use CC BY 4.0, but the prepared pair format supplies registered geometry, not per-return origins. Reopen for geometry-only validation or when the original calibrated views and applicable rights are available.                                   |
| Bonxai and other occupancy backends | Reviewed Bonxai's MPL-2.0 sparse map and the ray-casting path. Do not import its code for targeted query voxels. Reopen if persistent full-map occupancy is needed and a held-out batch identifies an OctoMap memory or latency limit.                                                                                                                                                                                                                 |

The separate 1.25-million-pair batch sampled 9.1 MiB peak for the Rust child
and 104.2 MiB peak for the Python replay host, including input loading and
research imports. They describe different process boundaries, not a memory
speedup. OctoMap's WSL launch and full-tree update also differ from exact
NumPy/Rust batch classification.

Reproduce the research run with the existing pinned research profile, a
trusted digest for the local input inventory, and the reviewed reference
binary. Build OctoMap 1.10.0 with the viewer and dynamic EDT turned off;
current CMake requires `-DCMAKE_POLICY_VERSION_MINIMUM=3.5`. The reviewed
source archive SHA-256 is
`bdbd59b15ee93498e0b364c43488ed54877cae72e836e4945444af70fa4598c9`.
Link
`scripts/octomap_ray_reference.cpp` against the OctoMap and octomath static
libraries. The WSL path uses `--octomap-wsl`; native Linux needs no flag.
Replay output is a new file, never an overwrite.

```sh
cargo build --release --offline --locked --manifest-path native/ray-evidence/Cargo.toml
python -m scripts.replay_ray_evidence RECORDINGS --inputs-sha256 INVENTORY_SHA256 \
  --rust RAY_EXECUTABLE --octomap OCTOMAP_EXECUTABLE --output .tmp/ray-replay.json
python -m scripts.replay_verification_mission --proof-output .tmp/ray-fixture-proof.json
```

The fixture workflow uses an ephemeral SQLite store, sponsor-owned test
campaigns, explicit open missions and synthetic Ed25519 captures checked
against fixture registry states. It accepts evidence for either answer,
rejects replay and counts useful occlusion separately from resolution.
It issues no reward quote, reservation or payout. The buyer consumer
opts into local shadow results with `--ray-proof` and a trusted
`--ray-proof-sha256`; it verifies both release digests, the comparison
time and query bounds. No default output or public API changed. Real
promotion requires rights-cleared repeats on a new corridor, independent
truth and buyer limits for false removal, missed change and useful coverage.

### Three-reflector presence trial

EXPERIMENT at `94a855b`, offline only. Freeze before scoring. Test one surveyed, rigid, asymmetric array of three trihedral corner reflectors. [Automotive calibration work](https://digitalcommons.mtu.edu/michigantech-p/14900/) motivates distinct point targets. It supplies no accuracy guarantee here. The buyer pins the first center and two witnesses in one earlier GeoJSON. Return only confirmation or unresolved. An identical replacement in place defeats physical identity. Count it as a false confirmation even when the geometry matches.

Use NORMAL MCAP from each pass. Require separate mount records, disjoint time, new radar samples, measured elevation, signed range rate, synchronized GNSS and IMU, and a straight traverse. Compare the nearest eligible static return within 0.30 m against simultaneous, unambiguous support for all three centers in at least four frames spanning 4 m and 12 degrees on each pass. Require every supported center within 0.30 m in 3D including both error budgets. Use no alignment to the target. Try an identical array 0.32 m away with inward pose bias.

Trial ceilings per pass are 40 mm pose, 10 mm lever arm, 25 mm radar XYZ, combined attitude and boresight 2 mrad, clock error 5 ms, speed 5 m/s, angular velocity 0.02 rad/s and 16 m range. Add errors, including lever-arm rotation and clock motion. No averaging away systematic errors. These are required external bounds, not NORMAL specifications. Reject missing calibration or timing support.

Hold out complete simulated passes for seeds 103, 211, 307, 401. For each, score original, perturbed original, in-tolerance drift, occlusion, clock fault, single neighbor, displaced replica, transient array, empty view, exact replacement, repeat rig and relabelled recording. Count misses on all original-present independent passes, including occlusion and clock fault. Count invalid acquisitions separately. At equal confirmation coverage truncate nearest by ascending distance to the candidate count, breaking ties by capture digest before scoring. Never tune against Boreas. A controlled measurement trial requires repeatable positive controls and no adjacent, transient or invalid confirmations. Serial identity remains outside the geometry claim.

#### Offline evidence and reproduction

The fixture generator projects a physical scene into two independently simulated mounts. It writes sensor coordinates, GNSS poses and IMU to NORMAL MCAP. Only the first capture supplies the three release features. The consumer reads the second capture without the map, transforms radar through device and vehicle into ENU at each observation time, and then queries the three pins. Signed range rate plus projected ego velocity must have magnitude below 0.25 m/s. The test uses straight, constant-speed passes. IMU checks turn rate and time support. It supplies no independent position fix.

For each simultaneous view, add the measured residual from each pin to `0.075 + 0.002r + 0.005(5 + 0.02r)` metres, where `r` is measured slant range plus the 2 m lever ceiling. Sum the worst value from each pass. This deliberately conservative upper bound assumes the external error limits hold. A missing witness, overlapping capture, unverified measurement profile, copied signal, or insufficient aperture leaves the result unresolved. No estimate of absence follows.

Use the local Python 3.12 environments and licensed input cache. This command runs the controls and recomputes the recorded windows from inventory `b2f89773`, frozen prior `fba7254a` and pool `bb84f23a`. The benchmark checks the full SHA-256 values.

```powershell
powershell.exe -NoProfile -Command '$env:PYTHONPATH=(Resolve-Path .tmp\physical-ai-env\Lib\site-packages).Path; .\.venv\Scripts\python.exe -m scripts.reflector_benchmark --recorded .tmp'
```

Add `--output .tmp/reflector-review` inside the command to retain synthetic captures in a fresh directory. Each row of `results.json` points to the exact consumer inputs. For example, replay the first fixture with the trusted digest from that row.

```powershell
$root = ".tmp/reflector-review"
$row = (Get-Content -Raw "$root/results.json" | ConvertFrom-Json).decisions[0]
$dir = Join-Path $root $row.folder
.\.venv\Scripts\python.exe -m scripts.corridor_consumer offline reflectors 1 44 41 45 42 --local-releases $dir --reflector-proof $dir --reflector-proof-sha256 $row.survey_sha256
```

For an independent study, pin the earlier version, artifact digest and three feature indices in `survey.json` using the `Proof` contract. Supply the acquisition records, original recording hashes, calibration transforms, WGS84 reference and checked bounds separately from scoring truth. The reviewer must trust the survey digest and verify mount records independently. A changed ID or digest alone establishes no independence. The normalized radar fingerprint detects complete replays across renamed sessions, shifted epochs and reordered returns. It does not authenticate edited or cropped traces.

| Synthetic method          | Confirmed / 48 | Correct / 20 present | False / 20 absent | Missed / 20 present | Abstained / 48 |
| ------------------------- | -------------: | -------------------: | ----------------: | ------------------: | -------------: |
| Nearest                   |             28 |                   12 |                16 |                   8 |             20 |
| Nearest at array coverage |             10 |                    4 |                 6 |                  16 |             38 |
| Three centers             |             10 |                    6 |                 4 |                  14 |             38 |

Eight invalid acquisitions cover four same-mount repeats and four repackaged recordings. Both methods abstained on all eight. Misses overlap abstentions. Four earlier captures each supply twelve challenges, so the 48 decisions do not represent independent field trials. The array confirmed 4/4 nominal and 2/4 perturbed positives. It missed all four 17 cm shifts, all four occlusions and all four 35 ms clock faults. It rejected 4/4 adjacent single reflectors and 4/4 displaced replicas. All four exact replacements fooled it. A repeated geometry claim requires the stated error budget. A claim about the original object's identity requires another identifying measurement.

The [Boreas-RT](https://github.com/utiasASRL/pyboreas/blob/master/DATA_RT_REFERENCE.md) replay (University of Toronto ASRL, CC BY 4.0) found multiple beam times in 28/28 decoded scans. The adapter supplies no elevation and fills Z with zero for all 58,550 peaks. Zero scans supply measured range rate. Both visits share one radar-to-LiDAR calibration digest. Separate cached IMU records do not restore those channels or create a second mount. Under the frozen LiDAR motion prior, 14 windows supplied 12,560 projected radar returns and 72,898 LiDAR rays. The two visits had 11 and 7 planar candidates without positive LiDAR support. Only targets 10, 17 and 18 of 24 had LiDAR support on both visits. None qualified for independent confirmation. Boreas supplies no identity labels for this comparison. Local elapsed times were 35.7 s for the synthetic benchmark and 59.1 s for recorded replay.

#### Paired bounds trial

Freeze before scoring. Use the original 48 as development only. The two perturbation misses exceed 300 mm by 0.09 and 1.90 mm. The incumbent charges every return for a 5 ms clock error and 2 m lever even when tighter checked bounds exist. Test one alternative. Bound each center separately using the measured lever length plus calibration uncertainty and the pass clock envelope. Sum both passes' worst residuals and budgets for the same center, then take the largest sum. Keep every other gate, including 300 mm, unchanged. Never divide systematic errors by sample count.

Use eight new scene blocks (541, 607, 701, 809, 907, 1009, 1103, 1201), each with the original families plus a weak five-frame view, unsupported lever calibration, 6, 29, 31 and 85 cm shifts. Use inward 30 mm pose bias on the 31 cm negative. Score persistent arrangement within tolerance, including the exact replacement, separately from individual continuity. Retain original labels and invalid rows. Compare native coverage and the smallest nonzero common quota ranked by ascending distance or bound. Require strictly more geometric positives than the incumbent without extra false or invalid calls at native coverage and no precision loss at common coverage. Report variation across whole blocks. No inference about independent field accuracy.

Run `python -m scripts.reflector_study .tmp/reflector-comparison` with a new output directory. Each `scores.json` preserves every row, capture hashes, bounds, labels, common-quota selections, abstention reasons and results by seed. The consumer keeps `array` and `geometry` at the original operating point. Read `paired`, `paired_reason` and `paired_upper_m` for the advisory alternative. Neither method changes payment eligibility.

The four original false confirmations all involve the same-pose swap (277.33 to 284.82 mm bounds). Geometry provides no serial identifier. Of 14 misses, four occlusions lack simultaneous returns, four clock faults exceed 5 ms and four 17 cm shifts exhaust the two-pass budget (444.11 to 449.41 mm). Only the two marginal perturbations recover under tighter bounds. No association error or incorrect 300 mm threshold explains those misses. The original task still scores 6/10 precision, 6/20 recall and 4/20 false confirmations. Counting swaps as geometry positives gives 10/24 recall and 0/16 false confirmations for the incumbent.

| Held-out geometry      | Precision | Recall | False / negatives | Misses | Coverage | Abstentions |
| ---------------------- | --------: | -----: | ----------------: | -----: | -------: | ----------: |
| Nearest                |     56/88 |  56/80 |             32/48 |     24 |   88/144 |          56 |
| Nearest at quota       |     18/24 |  18/80 |              6/48 |     62 |   24/144 |         120 |
| Three centers          |     24/24 |  24/80 |              0/48 |     56 |   24/144 |         120 |
| Paired bounds          |     32/32 |  32/80 |              0/48 |     48 |   32/144 |         112 |
| Paired bounds at quota |     24/24 |  24/80 |              0/48 |     56 |   24/144 |         120 |

Every method abstained on 16 invalid acquisitions, eight clock faults and eight unsupported extrinsics. Nearest lacked an eligible anchor in another 24. Both array methods lacked simultaneous support or aperture in 48. Uncertainty blocked 40 incumbent and 32 paired decisions. The eight additional confirmations all came from 6 cm shifts. Both methods abstained on every 29 and 31 cm case. Each of eight seed blocks gained one true geometry match with zero false calls. If blocks represent independent draws from this simulator, zero blocks with false calls in eight gives a one-sided 95% exact upper limit of 31.2% per block (1 minus 0.05 to the power 1/8). The experiment supplies no field error rate.

Under the original labels (72 present, 56 absent, 16 invalid), nearest, incumbent and paired scored 48/40, 16/8 and 24/8 correct/false at native coverage. At 24 calls they scored 11/13, 16/8 and 16/8. All eight replacements matched the geometry. The separate identity decision abstained 144/144 (0/72 recall, 0/56 false, precision undefined). Establish continuity with independent custody records or continuous observation through the interval. A signature authenticates bytes under a key. Doppler sign means positive receding and negative approaching. The reflector fixtures carry no device signatures.

#### Smallest field decision

First measure one NORMAL traverse against independent controls. The [interface](HARDWARE_SOFTWARE_INTERFACE.md) describes sparse detections, 10 Hz poses and 100 Hz IMU. Check the actual output mode for measured XYZ including elevation, radial velocity and confidence, per-frame sensor ticks, PPS residuals, GNSS position, velocity, attitude and uncertainty, synchronized IMU rates and acceleration. Preserve recording hashes, firmware, transform directions and calibration records. Neither a profile name nor planar Z padding establishes those channels. No independent physical trial has run.

Use local ENU tied to a surveyed WGS84 origin. Pin the first trihedral apex and witnesses at offsets (0, 0, 0), (1.6, 0, 0) and (-1.2, 1.8, 0.5) m. Measure apex-to-radar-center bias by aspect. Use a total station to survey each apex and track a vehicle prism independently of the pose solution. Keep calibration controls outside the target. Record actual bounds for survey, prism registration, interpolation, mount translation, rotation, timing and radar localization. Add systematic bounds on both passes. Include survey and prism uncertainty within the 40 mm pose allocation, and center bias within the 25 mm radar allocation, or declare the trial inconclusive. Target at most 5 mm survey error per pass and verify it. Compare displacement plus and minus combined truth uncertainty with 300 mm. A 320 mm shift leaves only 20 mm of margin and proves no resolving power.

After the channel and uncertainty check, take one baseline on A and five blind revisits on B with an independently surveyed remount differing by at least 0.10 m. Randomize unchanged, identical replacement in place, clear 85 cm east displacement, 29 cm and 31 cm offsets. Hold approach and aspect comparable. Seal decisions before revealing survey truth and swap order. Pass feasibility only with bounded geometry confirmations on both in-place controls, no confirmation outside tolerance and unresolved identity throughout. Fail on a confirmation clearly outside tolerance or an unsupported identity claim. Treat missing controls, invalid inputs, an interval crossing the boundary or an unresolved positive as inconclusive for that test. Report boundary abstentions separately. The [corridor policy](../../qvet_autonomy/world/corridor_change.py) also requires compatible calibration evidence and distinct operators, devices and independence groups. A remount alone does not meet it.

### Timed target comparison

`--target-proof` recomputes one advisory decision from a sealed timed replay. The reader checks both corridor artifact digests, the replay digest, comparison epoch and scope. It reports the control residuals, retained calibration commitments and target observation times without exporting raw rays or identities. The displacement result does not change a tile, remove a landmark, certify clearance or trigger payment.

The research policy fits an effective planar shift, yaw and one bounded clock offset on controls outside the target guard. Separate controls test that fit and constrain its error envelope without moving the fitted center. Assumed limits: 1.20 m per translation axis, 0.045 rad yaw and 40 ms clock offset. Stability requires an upper displacement bound of 0.30 m; change requires a lower bound of 0.75 m and corroboration within 0.50 m. These are trial assumptions, not device specifications. A constant-speed run cannot separate along-track translation from timing; a single fixed view cannot distinguish separate pose and mount yaw with free translation. See [Lv et al.](https://arxiv.org/abs/2205.03276) for the observability rationale.

On 15 preregistered forward-model cases, the incumbent, rigid-only alignment and timed policy resolved 0, 4 and 5 cases respectively. All made zero false calls on six static cases. They missed 9, 8 and 7 changes including abstentions. The timed policy preserved the combined drift-plus-change result with revisit bounds of 1.139–1.686 m and 1.133–1.689 m; withheld-control RMSE was 5 mm. It rejected the remount fixture as alignment suspect. No estimator promotion follows from these controls.

On two cached Boreas-RT passes with a frozen LiDAR prior, 3 of 24 targets had positive LiDAR support on both visits. Fourteen windows supplied 72,898 projected LiDAR rays and 12,560 projected radar returns. Planar radar hit some target footprints without LiDAR support, but none had the elevation or independently identified surface needed to corroborate the pinned 3D target. Both passes used the same rig, so the upper bound for independent resolution was zero and no mission ranking ran.

```sh
python -m scripts.target_change_benchmark --demo-dir .tmp/timed-target-fixture --output .tmp/timed-target-benchmark.json
python -m scripts.corridor_consumer offline target-fixture 2 -123 37 -122 38 \
  --local-releases .tmp/timed-target-fixture --compare-version 1 \
  --as-of-ns 15000000000 --max-age-seconds 5 \
  --target-proof .tmp/timed-target-fixture/drift-and-change.json \
  --target-proof-sha256 10b5e9a70fce3e8d4dc5e06ff82d34839fd614fbad6afe10fc116535ba93bb42
```

The occluded fixture uses `occluded.json` and SHA-256 `f8b6563de069b48a18c015090bc42254d92bf7a0f150fe949ac9b7dfe75328c7` in the same command. It asks for an opposite-side LiDAR view. `python -m scripts.replay_target_change_recorded --help` describes the checksum-pinned Boreas inventory, prior and target-pool inputs. Keep both paths advisory until an independent mount, measured timing, and separate survey truth are available.

### Blind verification economics

**Experiment, not a field decision gate.** Run
`python -m scripts.evaluate_corridor_change --parquet .tmp/change-feed.parquet`
in the existing PyArrow/DuckDB research environment. Seed 45601 evaluates 50
synthetic episodes of 19 cells. Fixed, uniform and targeted policies each
spend 400,000 atomic test units across the episodes. The fixed, uniform and
targeted policies resolved 186, 196 and 266 of 400 attempted cells respectively.
Mean simulated time per resolution was 1,004, 1,011 and 1,015 seconds. The
counts of missed changes were 272, 276 and 250, including unvisited cells.
None raised a false alert in these fixtures. DuckDB reads the Parquet decision
rows independently. The simulator gives the planner useful visibility
predictions by construction; the result shows behavior under that assumption,
not an observed advantage over uniform sampling in the field.

The first decision rule uses only matched geometry, repeat support and
independence labels. [OctoMap](https://octomap.github.io/) is a reference for
distinguishing observed free space from unknown space. The current feature
export lacks validated sensor rays, so it cannot support free-space or removal
inference. Reopen ray-based occupancy and active collection after a buyer sets
an acceptance window and independent, rights-cleared visits support calibration,
visibility and false-alarm measurements. The previous byte-thinning decision
stays unchanged.

### Radar correction and ego-velocity

Agreement with the historical [Boreas-RT](https://github.com/utiasASRL/pyboreas/blob/master/DATA_RT_REFERENCE.md) map is not proof of a usable correction. On the December 10 and 23 repeat visits, sparse peaks had 86% and 83% median initial overlap. Dense intensity correlation recovered a deliberately injected 2 m lateral error (2.135 to 0.337 m and 2.184 to 0.327 m RMSE; 11 matches per visit). It rejected all 22 deliberately far-offset attempts. It worsened nominal error on the second visit (0.264 to 0.352 m), so keep it in research. The alternate experiment brackets at scan-end, rather than duplicating the prior replay's scan scheduling. Unmatched scans stay visible in its report.

The alternating-chirp study derives planar radar-origin velocity from the calibrated range displacement between up and down intensity profiles; it does not treat the chirp flag as a velocity or populate per-return Doppler. The initial high-pass method abstained; a smoothed variant used a separate development drive (December 4). Held-out sensor-origin velocity RMSE was 0.309 and 0.283 m/s (18 and 19 valid comparisons) versus 0.782 and 0.364 m/s from causal LiDAR-odometry displacement. Reference radar-origin velocities and orientations were used only for scoring.

During injected three-sweep LiDAR pose outages, the replay held the pre-outage heading fixed and applied radar updates only after the full scan and a fixed processing delay. Endpoint displacement RMSE fell from 6.99 to 1.89 m across five windows and from 2.43 to 1.19 m across six windows without an added delay. At a simulated 750 ms delay, the respective errors were 4.22 and 1.84 m. This is one recorded corridor, with no live sensor loss or absolute-position correction. The results support a velocity fallback experiment, not replacing LiDAR or claiming hardware performance.

Upstream [RadLoc 2.0.0](https://github.com/sparolab/RadLoc/tree/a4aa91ba2759e3425c70cd6285a20bc55ab4733c) ran as a descriptor and retrieval library, not as a metric localizer. Within this corridor, top-1 recall within 8 m was 19/19 and 9/20 versus 17/19 and 11/20 for an unweighted range-profile baseline. A digest-pinned 8,885-byte descriptor index returns coarse candidate positions, not the full 2.90 MB geometry or a trusted pose. [DRO](https://github.com/utiasASRL/dro/tree/7ebf3da71004456d715f510d785a0ac844454894) informed the chirp physics; its full interpreter and optimization stack were not installed. The ZF archive did not return usable metadata or file headers within the acquisition budget; no ZF data were read. Use the [Boreas CC BY 4.0 data license](https://github.com/utiasASRL/pyboreas/blob/master/DATA_LICENSE.md) for attribution and keep research assets out of sale and payout.

Use the optional research environment and expose the reviewed RadLoc Python package from the pinned revision on `PYTHONPATH`. Run `python -m scripts.radar_advantage --help` for `evaluate` (requires pinned inputs, prior and causal pose archive) and `query` (requires the emitted index digest). The query returns ranked east/north offsets in the prior's ENU frame, relative to the index origin. `metrics.json` records coverage, outage windows and latency; `attempts.json` records the individual correction errors. Keep test data and outputs under ignored `.tmp`.

### Capture economics and inertial fallback

Use `python -m scripts.field_refresh --help` for byte-matched capture selection. The selected scan window builds the same versioned repeat-supported prior used elsewhere. The [collection results](INTELLIGENCE.md#recorded-corridor-refresh) do not support adopting marginal ranking or thinning production capture. The independent reader uses DuckDB 1.4.3 against digest-pinned Parquet in a named local ENU reference frame, not GeoParquet or a catalog release. [SCENIMINI](https://www.dlr.de/en/ts/research-transfer/research-services/scenimini) and [esmini](https://github.com/esmini/esmini) require road and actor semantics absent from these clips. No scenario replay was executed.

Use `python -m scripts.radar_inertial --help` with the same pinned recording and LiDAR-odometry archive plus the raw Boreas-RT `imu/dmu_imu.csv` and `calib/T_applanix_{dmu,lidar}.txt` files for the held-out drives. The replay records auxiliary hashes. The 200 Hz standalone DMU41 does not enter the reference solution; no Applanix IMU, encoder, or infilling enters the estimator. A shared causal LiDAR history initializes both IMU variants. They use the supplied sensor calibration without fitting an extra bias to the test drives. The estimate rotates specific force and compensates gravity and sensor offsets. It refuses windows that cross IMU gaps above 40 ms. Radar supplies planar velocity innovations only after scan arrival; it does not estimate heading or reset position.

For the shared three-second windows, IMU-only displacement RMSE was 1.63 and 1.00 m. IMU plus radar reduced it to 0.55 and 0.67 m, or 0.74 and 0.71 m with an added 750 ms. Five matched windows per visit remain after rejecting one IMU-gap window on the second visit. The report also includes one- and five-second conditions, velocity and heading error, and rejections. Two visits to this corridor do not establish generalization, nominal navigation safety or performance on a pod. Keep the fusion path in offline research.

The [Doer RIO](https://github.com/christopherdoer/rio) GPL implementation and the [HKUST RIO](https://github.com/HKUST-Aerial-Robotics/RIO) MIT implementation use automotive per-target radar Doppler unlike the scanning radar in these inputs. They are references, not executed or imported. No new ROS or GTSAM dependency was adopted: a velocity update tests the available measurement without inventing target Doppler.

### LiDAR and object tracking

See [multimodal research and device trust](MULTIMODAL_AND_DEVICE_TRUST.md) for the Boreas-RT radar/LiDAR research release, independent reader, host inference and separate registry.

The opt-in replay acquired 325,951,856 bytes from the ASRL [Boreas and Boreas Objects V1 release](https://registry.opendata.aws/boreas/) under CC BY 4.0. The input manifest records 98 object hashes, sensor-frame pose/calibration files, exact timestamps, and split membership. The six odometry visits belong to disjoint train, validation, and test pairs. The three object clips are scenes 0, 7, and 10 from a separate labeled drive, with complete six-frame windows. These are disjoint scenes, not independent labeled drives. No cameras were acquired. LiDAR poses already refer to the LiDAR sensor, so the adapter validates the calibration without applying extrinsics a second time. It preserves return time for deskew and does not infer Doppler.

```text
python -m venv .tmp/perception-env
.tmp/perception-env/Scripts/python -m pip install --only-binary=:all: -r requirements-autonomy-research.txt
.tmp/perception-env/Scripts/python -m scripts.physical_ai_data .tmp/perception-inputs --budget-mb 330
.tmp/perception-env/Scripts/python -m scripts.physical_ai_replay .tmp/perception-inputs .tmp/perception-run
.tmp/perception-env/Scripts/python -m qvet_autonomy.world.research_layer .tmp/perception-run --sample
```

Use new output directories. Retain input hashes and run-local ONNX hashes with any result. The reader accepts `--expected-sha256` to pin the layer independently. The capture worker, commercial catalog, field controls, and settlement path never load research artifacts.

| Decision                                                                                                                                  | Recorded result and gate                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| ----------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Keep pose-only publication; retain [small_gicp](https://github.com/koide3/small_gicp) 1.0.1 for research.                                 | Across three natural held-out pairs, bidirectional GICP changed symmetric median residuals from 0.438, 0.449, 0.448 m to 0.431, 0.448, 0.451 m. None cleared the 10% improvement gate. On the same paired frames, the existing trimmed rigid estimator left moving-to-reference medians at 0.440, 0.450, 0.448 m; GICP returned 0.433, 0.447, 0.451 m. A reciprocal transform closure check did not change the hard-gate decisions on the controlled test set. |
| Retain [KISS-ICP](https://github.com/PRBonn/kiss-icp) 1.3.0 as a host reference, not a replacement for GNSS.                              | Sixteen contiguous 10 Hz scans spanned 2.34 m. Initial-frame-aligned positional RMSE was 0.052 m versus 0.499 m for constant velocity seeded from the first two reference poses. Turning off per-return deskew yielded 0.055 m. This short segment does not establish route-scale drift, and the timed host run did not meet 10 Hz.                                                                                                                            |
| Reject the unfiltered [Stone Soup](https://stonesoup.readthedocs.io/en/latest/stonesoup.dataassociator.html) 1.9.1 tracker for promotion. | On equal recorded cluster detections, Kalman/Mahalanobis global assignment cut misses from 25 to 21 but raised ID switches from 4 to 5 and unmatched outputs from 129 to 130. The 16 synthetic scenes favored the same global tracker, with 96 versus 115 switches. The real and synthetic decisions disagree.                                                                                                                                                 |
| Reject the alignment classifier.                                                                                                          | Standardized logistic regression learned recovery of injected pose faults, limited overlap, and clutter. On 54 held-out cases it lowered Brier loss from 0.082 to 0.022, but overlap alone already ranked every case correctly. Only two test cases failed the 0.35 m recovery target. A score from these controlled corruptions does not estimate geographic truth.                                                                                           |
| Keep the proposal classifier in shadow.                                                                                                   | A 40-tree depth-five random forest learned class-agnostic matches to independent box annotations. On 255 held-out DBSCAN proposals, average precision rose from 0.217 to 0.634 versus the count/range baseline. Validation-fixed thresholds gave 100% versus 85.5% recall and 49.7% versus 78.2% false acceptance among unmatched proposals. The high remaining false-accept rate and narrow labeled release preclude field promotion.                         |

The models use [scikit-learn](https://scikit-learn.org/stable/) 1.7.2 and [ONNX Runtime](https://onnxruntime.ai/docs/) 1.23.2. The 605-byte logistic graph and 35,746-byte forest graph matched native probabilities within 2e-7 and 7e-8, respectively. Warm Windows host CPU p95 single-row latency ranged from approximately 0.03 to 0.06 ms across validation runs. These measurements exclude cluster generation, registration, and track association. The proposal threshold derives from validation only; the original composition result on test scene 10 is exploratory, not a second independent evaluation.

The later blind challenge acquired 56,095,947 bytes for a 12-scan window from scene 24 of the same drive. It reused the pinned ONNX graph and validation cutoff with no retraining. Filtering reduced proposals from 834 to 371, unmatched Stone Soup outputs from 550 to 193, ID switches from 3 to 0, and tracker p95 from 587 ms to 196 ms. Misses increased from 25 to 34, so the frozen no-extra-misses gate rejected the hard filter. Evaluate quality-weighted association on independent drives before using the score to suppress observations. The challenge command is `python -m scripts.physical_ai_challenge` with the frozen run directory, a fresh ignored output directory, and `--expected-sha256` from the pinned run.

Track truth IDs never enter the tracker. The evaluation counts misses, unmatched outputs, switches, and fragmentation after a 2.25 m assignment gate, against eligible annotated targets only. An unmatched output is not necessarily a fictitious object. No model infers road-user class. The export carries 178 anonymous observations, conditional Kalman position sigma, source times, ONNX proposal probabilities, and before/after registration candidates. [GeoParquet 1.1](https://geoparquet.org/releases/v1.1.0/) uses null CRS for the clip-relative metre frame; the coordinates are not WGS84. PyArrow 26.0.1 and the independent DuckDB 1.4.3 reader checked the export. Counts, times and scores do not imply physical change or absolute position accuracy.

Multi-Mapcher motivates an independent consistency check across visits; its GPL-3.0-only code is not imported. PriorEye's camera-based priors do not substitute for independent LiDAR truth. Keep these models on the research host. Measure modality-specific calibration, transfer to the actual capture pod, RAM and power before evaluating embedded inference.

| Visit                     | Fit sweep timestamp, microseconds | Held-out sweep timestamp, microseconds |
| ------------------------- | --------------------------------: | -------------------------------------: |
| `boreas-2020-11-26-13-58` |                  1606417118244019 |                       1606417121873169 |
| `boreas-2020-12-01-13-26` |                  1606847209831970 |                       1606847213461121 |

In one local run the harness fetched 21,454,946 bytes. Both calibration files hashed to `e32772bcc7d617c62db0c3047e896e3626760d3f148fa83e26ad24b0c8f024db`. Fit and held-out pose pairs were 0.609 m and 1.039 m apart. The harness used the supplied LiDAR poses, a 3 to 30 m horizontal region of interest, a 0.65 m voxel sample, and at most 2,400 points per sweep. It did not deskew individual points.

| Held-out result                  | Pose-only | Candidate correction |
| -------------------------------- | --------: | -------------------: |
| Median nearest-neighbor residual |   0.432 m |              0.424 m |
| p90 nearest-neighbor residual    |   1.346 m |              1.341 m |

Fit reciprocal overlap was 45.1%. The evaluation took 5.84 seconds after data preparation and peaked at 23.5 MB of traced allocations for the run, not process RSS. The 1.9% median improvement missed the 10% gate, so WorldGraph retains pose-only updates by default. This measures residual agreement on separate sweeps from two visits to one location rather than ground-truth localization error or held-out-city generalization. Compare a native GICP candidate on independent segments with pose perturbations, false associations and external reference measurements before adopting repeat-visit correction.

## Rust-backed MCAP validation

On Windows with Python 3.12.14 and `jsonschema-rs==0.64.1`, `python -m tests.autonomy.bench_mcap_validation` returned identical WorldGraph output over 12 timed runs per engine. Python and Rust p50 were 3,455 ms and 1,051 ms; p95 were 6,016 ms and 2,369 ms. Other verification processes shared the machine. These are fixture measurements, not field throughput.

In the fixture test's cumulative profile, schema validation took 4.82 seconds across all validation calls, while landmark clustering took 0.16 seconds across two builds. Keep schema validation opt-in; defer a clustering rewrite until a larger, representative route makes it a measured bottleneck.

A profile of the 10-second canonical capture attributed 6.38 of 9.25 profiled WorldGraph build seconds to per-message JSON Schema validation. A separate warm benchmark on Windows used Python 3.12.14, `jsonschema` 4.26.0 and [jsonschema-rs](https://pypi.org/project/jsonschema-rs/0.64.1/) 0.64.1. Both engines read the same MCAP, verify framing, CRC, embedded schemas and ordered messages, and emit equivalent canonical WorldGraph output. The pilot matched 191 schema acceptance decisions on valid and altered messages.

Over 12 measured builds per engine, the Python and Rust-backed paths took 1,304 ms and 443 ms at the median, with 1,761 ms and 912 ms observed p95. The candidate passed the predeclared 25% end-to-end improvement gate. The sample set does not characterize production tail latency, memory growth, HTTP throughput, or long-running worker contention.

Install `requirements-autonomy-rust.txt` and set `QVET_MCAP_SCHEMA_ENGINE=rust` to opt into Rust validation. The default remains Python. Unknown engine values, missing libraries and external schema retrieval fail closed. Reproduce with `python -m tests.autonomy.bench_mcap_validation`. The FastAPI control plane and SQLite ownership boundary stay unchanged; revisit a Rust service only if an equivalent authenticated HTTP benchmark shows a persistent service bottleneck.

The signed fixture path measured a different trade-off. Six timed Windows runs per engine called `scripts.solana.test_capture_marketplace.prepare` against fresh temporary stores, generating and processing three captures per sample plus API authorization, publication, and quote checks. Python and Rust validation measured 5.42 s and 5.60 s median, 6.04 s and 6.70 s observed p95, and 83.5 and 86.9 MiB peak process working set. Each sample consumed roughly 96 kB of generated MCAP input. The fixture outcomes matched, but the optional validator did not speed up this workload. Keep Python as the default and profile larger authenticated workloads before changing the deployment profile.

### Native work in priority order

1. **Next experiment: verified input reuse and batched native replay.** On 50 warm samples across the ten pinned LiDAR sweeps, median verified read took 19.6 ms, a second provenance hash 15.5 ms, decode 4.9 ms and projection 2.5 ms. Return the verified digest alongside the bytes before porting the decoder. Then compare batched Rust calls against the current per-sweep process boundary. Revisit native decode and deskew only if they dominate at the target scan rate. Require byte-identical evidence and source digests, rejection of corrupted input, at least 25% lower full-path p95 against the current Rust replay path on the same recordings, and no peak process-tree memory increase. This is a laboratory gate, not a deployment gate.
2. **Bench-gated: edge capture and buffering.** Keep vendor C/C++ SDKs as the hardware boundary. Compare a Rust acquisition and buffering process with the host pipeline only after confirming the production transports and compute board. Exercise sustained combined sensor rate, process restart, power loss, reconnect and exhausted storage. Measure admitted data loss, p95 write latency, memory and power. Retain the existing spool unless the replacement improves those outcomes on the target device without weakening durability.
3. **Defer broad rewrites.** Keep authenticated FastAPI and SQLite, Python training and orchestration, and the existing NumPy/SciPy math. Reopen a port only when a representative workload isolates a bottleneck those components do not already handle efficiently.

The verified replay now reuses digests from the exact bytes checked on read, including pose files. A test replaces and truncates an object after it was read; a fresh read still rejects it. On the pinned ten-sweep workload, full Rust-path p50/p95 were 107.0/196.1 ms before and 101.7/152.0 ms after. The 22.5% p95 reduction missed the 25% trial gate. NumPy and Rust decisions remained byte-exact across 1,249,008 pairs, and the post-change full-path p50 speedup versus NumPy was 1.74x, below the 2x deployment gate. These are local comparisons, not hardware latency or process-tree memory measurements. Keep the guarded replay kernel opt-in. Reopen batching when startup or copying dominates on a representative edge platform.

### Contribution commitment sizing

`node scripts/solana/bench_coverage_commitments.ts` uses the existing Merkle codec for an offline sizing trial, without reusing municipal semantics in the Autonomy runtime. At 100, 1,000 and 10,000 synthetic claims, the raw digest list occupied 3,200, 32,000 and 320,000 bytes. The signed root envelope occupied 100 bytes and individual encoded proofs took 231, 330 and 462 bytes. Proof verification rejected a substituted leaf. This excludes program execution, rent, issuer discovery and leaf availability. Do not adopt yet: a root would not replace the claim PDA or its payout checks, and no independent consumer currently requests batch inclusion proofs. Reopen when a recipient needs to verify many historical releases without fetching the entire evidence index.

### Signed Boreas-RT capture and validation

**Keep in research.** Two cached visits of one corridor each passed through signed ingestion, spool reopen after a lost upload response, worker publication and tenant-scoped reads. They contain 569 and 568 independent DMU41 samples, 12 radar scans and six LiDAR sweeps each. Against a constant-velocity baseline initialized from the same INS pose, planar displacement RMSE at the 18 sensor epochs per visit changed from 4.682 to 2.642 m on the first visit and from 0.519 to 1.060 m on the second. Later INS serves as reference, not estimator input. No measured per-return Doppler or calibrated covariance. Do not promote on mixed results from one corridor. Reopen with independent routes, measured clocks and IMU bias, and a strong measured wheel/IMU baseline.

**Keep Rust schema validation opt-in.** The existing `jsonschema-rs` 0.64.1 profile passed the same 1,315-event synthetic MCAP through package, signature verification and the durable spool. Six samples per profile gave 22.269 s versus 14.898 s host p95, equal manifest and spool allocation, and peak working set of 82.7 versus 86.2 MB. The host latency improved 33.1%, but memory rose 4.2%. These are host process measurements, not sensor or board results. A standalone Rust MCAP write path still needs the approved protocol and matched acquisition/durability measurements on the representative host or board.

## URLs

Run `python -m tests.autonomy.bench_world_coverage` to compare eager decoding with SQL-side pagination over the same synthetic extent matches. The benchmark uses 1,000 persisted tiles, 250 entitlements, a 20-item page, and seven batches of ten queries per plan. It verifies that each plan returns the same page and count before timing. It measures store reads, not service or fleet throughput.

Run `python -m tests.autonomy.bench_world_coverage --diverse` for 1,200 synthetic tiles over three geographic clusters, 1,600 versions, and four entitlement and pagination scenarios. Each plan has 36 read samples after page equivalence checks. One Windows run measured these latencies:

| Query         | Eager median / p95 | SQL median / p95 |
| ------------- | -----------------: | ---------------: |
| Neighborhood  |   34.14 / 46.81 ms |   2.63 / 4.61 ms |
| Street window |     4.19 / 7.38 ms |   2.36 / 3.85 ms |
| Antimeridian  |    6.57 / 10.41 ms |   1.15 / 1.94 ms |
| Empty         |     0.31 / 0.58 ms |   1.23 / 1.97 ms |

Neighborhood peak traced Python allocations moved from 1.17 MB to 0.09 MB. The empty lookup regressed; SQL pagination stages an entitlement set even when no geometry matches. Profile workload mix before adding a second lookup to optimize misses.

- https://solana.com/docs/payments
- https://solana.com/docs/clients/official/javascript
- https://solana.com/docs/payments/agentic-payments
- https://solana.com/docs/payments/agentic-payments/x402
- https://solana.com/docs/payments/subscriptions/overview
- https://solana.com/docs/payments/send-payments/payment-processing/fee-abstraction
- https://solana.com/docs/tools/production-readiness
- https://nds-association.org/
- https://www.asam.net/standards/detail/opendrive/
- https://h3geo.org/docs/
- https://mcap.dev/

## Controlled dynamic association

`python -m tests.autonomy.bench_track_association` compares last-position matching with constant-velocity prediction under the same uncertainty-adjusted gate, Gaussian noise, missing detections and clutter. Across 32 synthetic, 44-frame scenes, constant velocity reduced misses from 435 to 305 and clutter matches from 220 to 138, but increased association ID switches from 71 to 84. Keep this as a reproducible experiment. Do not adopt the tracker until it improves identity continuity on a held-out multi-sensor evaluation. These targets are unlabeled synthetic points, not observed vehicles or pedestrians.
