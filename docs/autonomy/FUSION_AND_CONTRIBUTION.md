# Fusion and proof of contribution

## Research perception

The current tracker processes sensor events in measurement-time order. Independent planar radar and LiDAR proposals enter the same constant-velocity filter through gated global assignment. An observation updates position and uncertainty; velocity derives from the state evolution unless the sensor supplies valid signed range rate. The range-rate update projects the sensor-origin velocity onto the line of sight and updates only the observable velocity component. Boreas-RT provides no measured range rate for this adapter, so that branch has analytic test evidence only. Published INS poses handle measurement alignment, not independent odometry. Measurement noise is heuristic.

`scripts.fusion_replay` verifies a pinned Boreas-RT parent and writes version 2 of the same research release. The new Parquet payloads contain radar-only, LiDAR-only and joint track rows plus causal occupancy training examples. Track IDs are local to a drive and tracking mode. Point observations remain intact. The target is the first sampled LiDAR sweep whose observations begin after every source feature is available, within 350 ms. A negative means a cell was not reobserved, not that the space was empty. The feature universe is the union of observed current cells. No future counts enter the feature columns.

Two drives train the models; two other drives evaluate them. No test-drive calibration or threshold fitting. On 88,273 test examples, the joint logistic candidate improved recall at 0.5 but lost to LiDAR-only on AP and Brier on both drives. Keep the joint tracker and learned candidate in shadow; leave production processing unchanged. The object tracker demonstrated updates from both modalities, not higher object accuracy. Independent synchronized boxes and trajectories are still required for HOTA, identity and velocity evaluation. TrackEval fits that gate, not the current unlabeled replay. Do not import annotations or weights without checking their exact release and terms.

Zenseact publishes range-rate radar for Sequences and Drives under its dataset terms; verify temporal annotation overlap before using those assets to score identity or velocity. Do not ingest TJ4DRadSet for company use under its non-commercial terms. The SJTU 4D Radar page describes ego-pose truth and also lists a non-commercial limitation alongside its license. Neither is an authorized substitute for an annotated QVET recording in this study.

```sh
python -m scripts.fusion_replay .tmp/multimodal-release-02 .tmp/fusion-replay --sha256 ab66648a8520732ef4d48ba8084c4b724642565321f9eadd0b571dc1884c4899
python -m scripts.train_reobservation .tmp/fusion-replay .tmp/reobservation-study --sha256 <printed-replay-sha256>
```

The release, tracks and models are research only. None enter capture qualification, reward eligibility or a paid catalog.

### Signed multisensor replay

`scripts.replay_signed_multisensor` normalizes a bounded Boreas clip through the canonical MCAP writer, capture package, disposable Ed25519 signer and durable spool. An interrupted response after a committed upload is recovered by reopening the spool. The same worker publishes tenant-scoped immutable bytes with `qvet.planar_support/1`: radar, LiDAR, jointly supported planar cells and cells that overlap spatially but not temporally. It motion-compensates each LiDAR return against the bracketed GNSS/INS pose, without assigning height or range rate to planar research radar. No count implies free space, independent object identities or physical truth. Raw IMU is carried and validated when present; this replay does not estimate pose from raw IMU.

The original Boreas replay used one recorded route under [CC BY 4.0](https://registry.opendata.aws/boreas/), pinned source bytes and four LiDAR sweeps. It recorded 304 radar cells, 546 LiDAR cells, 44 timestamp-matched joint cells and 69 spatial matches without time agreement. The replay contained zero raw IMU samples. The hostile tenant read and paid-release and reward attempts were denied. Field qualification requires two rights-cleared routes with independent reference, not another admission run on this clip.

```sh
python -m scripts.replay_signed_multisensor BOREAS_SEQUENCE NEW_OUTPUT --lidar SWEEP1 SWEEP2 SWEEP3 SWEEP4
```

## Protected settlement

- A sponsor chooses `create_device_campaign` at account creation. Its appended campaign status preserves the original wire values, account size and seeds. It cannot downgrade to legacy settlement. Expiry reclaim works for both modes.
- A settlement authority creates a domain-separated admission commitment over the verified capture, dataset, tenant grant, device registry snapshot, chain genesis, mission, campaign, quote, claim, beneficiary, mint, amount and expiry. The workflow reserves balance and persists the immutable intent in one transaction. Recognition of a valid signature and device key does not prove physical truth.
- `settle_device_reward` validates the real registry program owner and canonical device PDA, active state, epoch, device key and configuration at execution time. It uses the same claim PDA and checked payout implementation as legacy settlement. Transaction data and the settlement event carry the admission digest, not raw sensor data or tenant information. The authorizing signer remains responsible for qualification and truthful admission evidence. Public device addresses and their histories are linkable.
- The signer-free reconciler checks the admitted genesis, finalized instruction arguments, account list, claim and exact vault, contributor and treasury token deltas. It does not look up current device eligibility to undo a historical settlement. Reject stale admissions before submitting claims; retain ambiguous submitted attempts until finalized evidence resolves them. Requalification after rotation requires a newly approved intent or definite proof the old submission cannot settle.

```sh
pnpm test:marketplace:local --device-proof --evidence-dir .tmp/device-contribution-proof
python -m scripts.verify_capture_value .tmp/device-contribution-proof --dataset .tmp/device-contribution-proof/restricted-capture-dataset.json
```

The harness loads both SBF programs into one fresh loopback ledger. It verifies the registered synthetic capture and grants, exact dataset bytes, protected transaction and restart-safe reconciliation. It uses an ephemeral six-decimal SPL test mint, not live USDC. Keep the original no-flag command for the legacy regression and local checkout exercise. Neither command authorizes external deployment, sponsored x402 or production hardware.

## Fleet economics boundary

Register each provisioned reward-eligible sensing node once. Use the registry for key lifecycle and the protected campaign for customer-funded USDC payouts. Reward independently qualified new coverage or freshness gain, not uptime, distance, bytes or holding a token. Signing and registration establish who submitted a capture; they do not establish that the observation is correct or useful.

Keep capture and inference available when the chain is unreachable. Keep raw observations, precise locations, serial numbers and fleet links off-chain. Add a periodic commitment only when an independent consumer needs inclusion proofs outside the current claim receipts. Separate corporate fundraising and governance from node credentials, sponsor escrow and the authority that qualifies observations.

The workflow commits a verified capture to one campaign across the local ledger, keyed by signed manifest or tenant and session. The eligibility check and quote write share a SQLite writer transaction. The original quote remains idempotent; another campaign receives `CAPTURE_ALREADY_COMMITTED` without a reservation. A network outage or a correction to released evidence is not authorization for a second payout.

The isolated `--device-proof --useful-coverage` lane binds the exact synthetic blind-revisit proof to the funded campaign and mission, signed capture and dataset digest. It rejects unapproved calibration, same-key registry aliases and copied ray batches even when their return order differs. The protected admission and transaction bind the quote ID. The standalone verifier still reads historical quote-only proofs. The local buyer path uses the same capture's immutable corridor release. The analytic rays do not prove a physical change, and different device keys do not prove different owners. No operational route accepts this fixture proof or authorizes automatic resurvey payments.
