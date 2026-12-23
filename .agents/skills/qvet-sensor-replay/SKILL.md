---
name: qvet-sensor-replay
description: Validate offline QVET radar, LiDAR, GNSS/IMU, MCAP, localization, fusion, and WorldGraph replay changes. Use when changing sensor adapters, clocks, coordinate transforms, measurement models, replay datasets, or perception evaluations. Do not use for hardware actuation or production promotion.
---

# QVET sensor replay

Use an activated Python 3.12 environment at the repository root. Keep recordings outside the checkout. Repeated views of one recording count as one acquisition. Treat a missing return as unresolved.

For evidence conflicts or revisit changes, start with
`python -m scripts.autonomy_context --subsystem sensor-replay --text` and run
`python -m scripts.autonomy_context --verify-profile sensor-evidence`.

Read [data contracts](../../../docs/autonomy/DATA_CONTRACTS.md) for the affected channel, [hardware interface](../../../docs/autonomy/HARDWARE_SOFTWARE_INTERFACE.md) for timing and calibration, and [fusion evidence](../../../docs/autonomy/FUSION_AND_CONTRIBUTION.md) for current measurement limits. Use the [research gate](../qvet-technology-research/SKILL.md) before importing an outside recording, dependency or model.

1. Identify the sensor and evidence class: synthetic fixture, licensed recorded research, or authorized QVET field capture. Pin recording, calibration and model hashes and keep inputs outside Git. A signed capture establishes origin and integrity, not physical accuracy.
2. Trace measurement time, acquisition order, clock uncertainty, and the direction, units, handedness and origin of each transform. Distinguish sensor origin from vehicle origin. Compare known points under forward and inverse transforms; cover delays, gaps, stale poses and different calibration. Check measurement signs against the sensor contract. Never infer missing Doppler or elevation.
3. Compare incumbent and candidate on the same frame windows and held-out drives. Keep reference poses, future sweeps and labels out of model features and live estimation. Report misses, abstentions, accepted observations, agreement or localization error, and runtime. Treat disappearance, occlusion and unknown visibility separately.
4. Start with the narrow fixture checks from the repository root:

   ```sh
   python -m unittest tests.autonomy.test_mcap_replay
   ```

   Run the perception fixtures with the separate `requirements-autonomy-research.txt` profile:

   ```sh
   python -m unittest tests.autonomy.test_radar_inertial tests.autonomy.test_fusion
   ```

   For a licensed recorded comparison, use the exact replay commands in [fusion evidence](../../../docs/autonomy/FUSION_AND_CONTRIBUTION.md) or [multimodal and device trust](../../../docs/autonomy/MULTIMODAL_AND_DEVICE_TRUST.md). Use fresh ignored output paths. Validate exported rows independently with the documented consumer. Keep research data, labels and models outside paid catalog and reward eligibility.

5. Report which tests exercised fixtures, recorded data, or actual hardware. Keep unqualified estimates offline; a benchmark pass does not authorize a device write, field deployment, navigation decision, or payout.
