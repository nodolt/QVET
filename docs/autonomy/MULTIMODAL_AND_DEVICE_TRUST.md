# Multimodal research and device trust

## Recorded research release

`scripts.multimodal_inputs` seals bounded CC BY 4.0 Boreas Road Trip windows from four independent drives. Each drive contributes 12 Navtech RAS6 scans and 33 Velodyne sweeps, plus the upstream GNSS/INS reference poses, DMU41 logs and calibration. The split and time-selection rule are fixed before replay. No cameras are downloaded. Data and derivatives require University of Toronto ASRL attribution and remain outside the commercial catalog and reward pipeline.

`qvet_autonomy.perception.synchrony` accepts UTC nanoseconds and right-handed rigid transforms independent of dataset format. It rejects extrapolation, overlong reference gaps and invalid calibration. The Boreas adapter projects each return at its measurement time into the dataset's local ENU frame using the published INS poses. This tests time alignment and transforms, not a new GNSS/IMU estimator. An independent published radar pose table checks the composed radar origin; both tables derive from the same INS system.

Boreas-RT uses a spinning radar, not an automotive 4D point sensor. The polar image records chirp direction, not a measured per-return velocity, so the release leaves that velocity field empty. Radar elevation is unknown. A fixed 0.75 m planar neighbor rule marks cross-sensor support; it does not create a LiDAR height for radar or claim posterior uncertainty. Fused occupancy means supported planar features, not an object-level fusion model.

The versioned release uses plain Parquet with explicit per-drive ENU metadata rather than GeoParquet's WGS84 default. Do not concatenate coordinates from different drive frames as a single map. A release contains:

| Payload          | Contents                                                                                                               |
| ---------------- | ---------------------------------------------------------------------------------------------------------------------- |
| `sources.json`   | Source keys, byte sizes, SHA-256, data rights and drive splits                                                         |
| `frames.parquet` | Scan timestamps, missing sensors, source keys and support tallies                                                      |
| `points.parquet` | Time-projected sampled returns, modality, planar support and radar attributes                                          |
| `tracks.parquet` | Session-scoped class-agnostic LiDAR tracks, estimated planar velocity, Kalman uncertainty and optional radar proximity |
| `release.json`   | Artifact hashes, code hashes, split, spatial/time contracts and research-only status                                   |

Track uncertainty is an uncalibrated state estimate, not a measured sensor covariance. The release uses the raw Stone Soup tracker; the frozen soft association prior was evaluated separately and remains in shadow. Cross-sensor object-level recall, ID quality and velocity error need synchronized annotated recordings. A consumer uses DuckDB to compare the same paired source frames, prepares 1 m occupancy features for the next LiDAR sweep, and distinguishes absence of radar from unsupported observations. The next sweep is a measured proxy, not occupancy ground truth.

The recorded release covered 48 scan pairs, 84 unmatched LiDAR frames, 1,088,776 sampled returns and 3,620 derived track rows. Peak scan midpoint skew was 51.744 ms; the maximum extrinsic origin consistency residual was 4.76 mm. On the two held-out drives, the fraction of present cells seen in the next LiDAR sweep was 70.5% and 57.9% for radar, 77.4% and 72.1% for LiDAR, and 81.7% and 78.0% for cross-supported cells. The cross-supported subset contains fewer cells, so this measures a precision/coverage tradeoff rather than detection recall. The CPU replay is offline.

From the repository root, use the optional pinned `requirements-autonomy-research.txt` environment for recorded perception:

```powershell
python -m scripts.multimodal_inputs .tmp/boreas-rt-fusion
python -m scripts.multimodal_association .tmp/physical-ai-blind-01 .tmp/physical-ai-run-03/proposal.onnx .tmp/soft-association.json --model-sha256 e29346784f936803f4807c175e6348085bebbfed3cb917d12c98cf5734fd67af
python -m scripts.multimodal_replay .tmp/boreas-rt-fusion .tmp/fusion-release --learned-evaluation .tmp/soft-association.json
python -m scripts.consume_multimodal .tmp/fusion-release --sha256 $releaseSha256 --drive boreas-2024-12-10-12-07 --bounds -10000 -10000 10000 10000
```

Use the `release_sha256` printed by replay. The association command expects the Boreas Objects challenge and frozen weights from the [recorded perception workflow](RESEARCH_REFERENCES.md#recorded-perception-replay). It requires no new trained perception weights. DRO targets direct scan odometry with different inputs and is not required for the held-out occupancy task; per-object velocity still needs verified Doppler. Keep static registration and end-to-end hardware geometry promotion under their existing separate gates.

## Device identity on local Solana

`qvet_device_registry` is an independent Anchor program. Bootstrap and issuer rotation require the program's current upgrade authority and a distinct accepting issuer. The issuer and device sign the initial registration. Rotation requires the issuer plus both device keys and advances the expected epoch. Revocation is issuer-authorized and permanent. Lost-key recovery revokes the old identifier and provisions a new random opaque identifier; preserve the replacement link off-chain. The account never stores a serial, tenant, payout address, capture contents or location. Device key and epoch history remain linkable on a public chain.

The Python verifier checks the program owner, canonical PDA, account discriminator, layout, finalized slot, expected device identity, epoch, approved configuration and capture signature. Callers must obtain the account from a trusted, configured cluster at finalized commitment. The registry proves authorization, not authentic hardware or physical accuracy. A wallet that accepts payouts remains distinct from the device key. Legacy capture proof remains unchanged.

The [generated Anchor IDL](../../solana/idl/qvet_device_registry.json) describes account layouts and signer requirements. Regenerate it with `anchor idl build -p qvet_device_registry --provider.cluster localnet` from `solana/`.

Use the local harness with Agave 3.1.10 and the supported Autonomy Python dependencies:

```sh
cargo build-sbf --manifest-path solana/programs/qvet_device_registry/Cargo.toml --sbf-out-dir .tmp/device-registry
python -m scripts.solana.test_device_registry_local .tmp/device-registry/qvet_device_registry.so
```

The standalone registry proof does not submit a marketplace claim. The combined [fusion and contribution workflow](FUSION_AND_CONTRIBUTION.md) adds a protected campaign mode and tests settlement with both programs on one isolated validator. Any public bootstrap, governance and payout integration require independent custody and deployment approval.

## Local model and update policy

`scripts.edge_imu_replay` uses the same recorded windows, separated by drive, to train and test a small logistic model on injected freezes of one IMU channel at a time. It uses the research and runtime dependency profiles and verifies a signed local model release before ONNX inference. The model is advisory. Missing samples, clock discontinuity and long channel freezes take the hard rule path; unavailable or invalid model output triggers monitoring. The exercise does not qualify captures, suppress faults or change rewards.

The fitted repeat-run rule detected 100 of 100 injected faults on the two held-out drives, versus 88 for the ONNX model plus the hard rule. Neither issued an alert on the 100 unmodified windows. Keep the learned detector in shadow and start with the simpler advisory rule for subsequent field calibration. Exact duplicate injection is easy to separate from nominal variation and does not test actual sensor failures.

On Windows, run the benchmark with the prepared runtime and research environments:

```powershell
$env:PYTHONPATH = (Resolve-Path .venv/Lib/site-packages).Path
& .tmp/physical-ai-env/Scripts/python.exe -m scripts.edge_imu_replay .tmp/boreas-rt-fusion .tmp/imu-host-study
Remove-Item Env:PYTHONPATH
```

`qvet_autonomy.collection.signed_update` verifies Ed25519 with a separate release trust list, signed hardware profile, artifact kind, digest, size and monotonic counter. SQLite commits artifact and counter together in the host reference. A failed activation leaves the prior state intact. A field device also needs hardware rollback counters, secure boot, protected key storage and authenticated recovery. For embedded Linux, first port the small CPU graph and measure on the selected board. For MCU targets, evaluate LiteRT Micro or a fixed linear runtime, MCUboot and compatible protected storage after selecting a board with supported key provisioning. Do not store a release root or treasury key on a device.

### Post-quantum migration boundaries

Use [NIST IR 8547](https://csrc.nist.gov/pubs/ir/8547/final) to plan migration by asset lifetime and trust boundary. Treat [Solana's published asset and consensus timeline](https://solana.com/news/solana-is-going-post-quantum) as targets, not live functionality. The host verifier does not change Solana transaction security.

- **Firmware and model releases:** The host uses `qvet.edge_update/1` and Ed25519. Test detached ML-DSA-65 against the existing manifest bytes. Before adopting a new format, scope release keys by artifact kind and hardware profile, require both proofs during the transition, and measure cold boot, key rotation, downgrade rejection and power-loss recovery on the selected board.
- **Device capture and enrollment:** Current manifests use Ed25519 and explicit key epochs. Keep the stable opaque node ID separate from rotating credentials. Before adopting a hybrid capture format, pin the suite to enrolled policy and test that an old or missing signature cannot downgrade an upgraded device.
- **Uploads and long-lived records:** Signature migration does not protect confidentiality. Inventory transport, storage encryption and backup key wrapping. Test hybrid TLS key establishment based on [ML-KEM](https://csrc.nist.gov/pubs/fips/203/final) where supported by both the production ingress and the device. Keep protected data out of public receipts.
- **Escrow, registry and treasury:** Inventory registry issuer, upgrade, settlement and treasury custody independently. Rehearse recovery with disposable keys. Adopt network recovery only after verifying cluster, tooling and custody support. Never route these authorities through an AI tool.

Run the opt-in host rehearsal with a trusted OpenSSL 3.5 or newer executable whose provider supports [ML-DSA](https://docs.openssl.org/3.5/man7/EVP_SIGNATURE-ML-DSA/):

```sh
QVET_PQ_OPENSSL="$(command -v openssl)" python -m unittest -v tests.autonomy.test_edge_pq_rehearsal
```

On Windows, set `QVET_PQ_OPENSSL` to the executable's full path before running the same unittest module. The rehearsal generates disposable keys and a synthetic artifact, checks both signatures over the exact domain-separated bytes, and rejects a missing proof, wrong key, changed signature, changed manifest and changed artifact. The v1 wire format and production trust policy stay unchanged. Secure boot, hardware key storage and public-network recovery need their own tests on the selected board.

With the same executable, run `python -m unittest -v tests.autonomy.test_edge_hybrid_tls`. It negotiates TLS 1.3 `X25519MLKEM768` on loopback, verifies the certificate and host name, and rejects both a classical-only client and the wrong certificate name. The disposable certificate still uses Ed25519. This tests hybrid key establishment with a maintained provider, not post-quantum certificate authentication or production TLS configuration.

## Field release gates

QVET has a working hardware prototype. The gates below cover its release for field use.

The radar-only profile prioritizes low standby power, a clear RF aperture, GNSS PPS and a small durable spool. A radar-plus-LiDAR profile adds an independent calibrated clock and mount, optical-window access, and a higher storage, thermal and uplink budget. Sensor rates, connector design, bandwidth, service life and BOM depend on selected modules and vehicle approval.

| Gate                          | Test and observable result                                                                                                                                                                                                                 |
| ----------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Ingress and contamination     | Select an installation-specific IEC 60529 target. Test enclosure ingress separately from measured radar and LiDAR degradation under water, dirt, condensation and optical obstruction. Export missingness and detection health.            |
| Environmental durability      | Choose relevant IEC 60068 vibration, shock, thermal, humidity and corrosion profiles; add UV and connector-strain checks. Verify extrinsic recalibration tolerance, sealing and physical integrity after each cycle.                       |
| Power, flash and connectivity | Exercise installation transients and abrupt cuts. Verify bounded spool growth, exact replay without duplicate delivery, and recovery across cellular outages and repeated boots. Measure wear and charge/thermal behavior on device.       |
| Sensor and clock trust        | Compare injected dropouts, offsets and timing jumps with independent reference instruments. Require explicit degraded output rather than invented measurements or unbounded extrapolation.                                                 |
| Provisioning and updates      | Evaluate compatible non-exportable keys, signed boot and model updates, rollback-resistant counters, restricted debug access, and operator recovery. Test interrupted updates and revocation. Sensitive fusion/valuation stays off-device. |
| Unit economics                | Compare amortized device, cellular, compute, reward and service cost per independently accepted kilometre or data unit. Benchmark the incremental acceptance and cost of the LiDAR profile against radar-only.                             |

Sensing accuracy needs its own bench and field tests, separate from the enclosure rating and device signature.
