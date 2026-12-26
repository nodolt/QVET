# Scripts

Run Python scripts from the repository root as modules, for example `python -m scripts.verify_autonomy_demo`. The [release guide](../docs/autonomy/RELEASE.md) and the other guides in `docs/autonomy/` explain when to use each one.

<!-- generated:script-index -->

## Checks and release

| Script                                             | Purpose                                                                                  |
| -------------------------------------------------- | ---------------------------------------------------------------------------------------- |
| [agent_skills.py](agent_skills.py)                 | Regenerate the agent skill index and Claude Code pointers, or check the skill folders.   |
| [api-reference.spec.ts](api-reference.spec.ts)     | Browser check of the generated API reference.                                            |
| [api_reference.py](api_reference.py)               | Generate a static contract reference or serve the native docs on loopback.               |
| [autonomy_context.py](autonomy_context.py)         | Generate and check QVET Autonomy's source-derived engineering index.                     |
| [autonomy_release.py](autonomy_release.py)         | Build or verify a portable QVET Autonomy evidence package.                               |
| [ci_results.py](ci_results.py)                     | Job-local unittest counts and a fail-closed GitHub summary. No test output in summaries. |
| [context_mcp.py](context_mcp.py)                   | Optional stdio MCP for named QVET maintenance resources.                                 |
| [corridor_review.py](corridor_review.py)           | Stage or recheck a complete two-version corridor review.                                 |
| [maintenance_context.py](maintenance_context.py)   | Validated local maintenance registry shared by the context CLI and MCP.                  |
| [pilot_contract.py](pilot_contract.py)             | Export and compare the served protocol without credentials or sample data.               |
| [reference_docs.py](reference_docs.py)             | Render the reference tables that documents take from code.                               |
| [release_checks.py](release_checks.py)             | Repeatable local release gates. Uses only disposable fixtures and build tools.           |
| [release_corpus.py](release_corpus.py)             | Portable, versioned synthetic evidence. The reader never calls the writer.               |
| [release_gate.py](release_gate.py)                 | Check reproducible, credential-free release evidence without network access.             |
| [release_rehearsal.py](release_rehearsal.py)       | Check local pilot accounting without exporting any payment payloads.                     |
| [skill_library.py](skill_library.py)               | Copy or update the third-party skills listed in .agents/library/sources.json.            |
| [skill_originals.py](skill_originals.py)           | Check that no rule from the owner's original notes is missing from its skill.            |
| [verify_autonomy_demo.py](verify_autonomy_demo.py) | Rebuild and verify the deterministic browser replay without credentials.                 |
| [verify_capture_value.py](verify_capture_value.py) | Verify archived capture signatures and marginal reward arithmetic offline.               |
| [verify_pilot_bundle.py](verify_pilot_bundle.py)   | Offline verifier. Supply a manifest pin from an independent channel.                     |

## Pilot operations

| Script                                         | Purpose                                                                                |
| ---------------------------------------------- | -------------------------------------------------------------------------------------- |
| [pilot_alerts.py](pilot_alerts.py)             | Disposable loopback Prometheus and Alertmanager verification with synthetic faults.    |
| [pilot_backup.py](pilot_backup.py)             | Local stopped-writer generations with independently retained trust records.            |
| [pilot_capacity.py](pilot_capacity.py)         | Open-loop signed upload and buyer-read drill. All durable state is disposable.         |
| [pilot_finality.py](pilot_finality.py)         | Disposable observer. Stop after finality and before the next protected generation.     |
| [pilot_monitor.py](pilot_monitor.py)           | Read-only pilot exporter and durable local incident receiver. No network listener.     |
| [pilot_purchase.py](pilot_purchase.py)         | Two independently charged fixture versions on the disposable validator.                |
| [pilot_recovery.py](pilot_recovery.py)         | Opt-in, disposable loopback recovery drill inside the existing local checkout harness. |
| [pilot_rehearsal.py](pilot_rehearsal.py)       | Run the synthetic pilot from the checkout with installed offline prerequisites.        |
| [pilot_repair.py](pilot_repair.py)             | Authenticated device replay after an independently pinned restore.                     |
| [pilot_service.py](pilot_service.py)           | Disposable two-process Autonomy profile. Start with a fresh ignored directory.         |
| [protected_capture.py](protected_capture.py)   | Disposable storage setup and a bounded, observed recovery exercise.                    |
| [protection_metrics.py](protection_metrics.py) | Read-only bounded Autonomy metrics on a private network.                               |
| [protection_worker.py](protection_worker.py)   | Supervised local outbox processor and offline operator commands.                       |

## Corridor buyers

| Script                                       | Purpose                                                                          |
| -------------------------------------------- | -------------------------------------------------------------------------------- |
| [corridor_buyer.py](corridor_buyer.py)       | Select a prequoted local corridor and verify delivery independently of checkout. |
| [corridor_consumer.py](corridor_consumer.py) | Retrieve a pinned corridor release and count verified landmarks in a WGS84 box.  |

## WorldGraph trial

| Script                                                   | Purpose                                                                               |
| -------------------------------------------------------- | ------------------------------------------------------------------------------------- |
| [worldgraph_capture.py](worldgraph_capture.py)           | Private local capture intake. Reuse production chunk admission and worker as-is.      |
| [worldgraph_delivery.py](worldgraph_delivery.py)         | One private, three-release experiment. Run publisher and buyer in separate processes. |
| [worldgraph_localization.py](worldgraph_localization.py) | Build, query and benchmark a sealed WorldGraph localization prior.                    |
| [worldgraph_measure.py](worldgraph_measure.py)           | Measure only post-worker spatial decision work on identical synthetic workloads.      |
| [worldgraph_scene.py](worldgraph_scene.py)               | Forward-only simulated NORMAL captures. No pin IDs or labels in the sensor stream.    |
| [worldgraph_score.py](worldgraph_score.py)               | Sealed scheduled slots, matched controls and a separate geometry scorer.              |
| [worldgraph_trial.py](worldgraph_trial.py)               | Run the complete private WorldGraph continuation from the checkout root.              |

## Solana

| Script                                                                                 | Purpose                                                                        |
| -------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------ |
| [solana/bench_coverage_commitments.ts](solana/bench_coverage_commitments.ts)           | Compare the size of coverage commitment formats.                               |
| [solana/release-preflight.ts](solana/release-preflight.ts)                             | Decode the on-chain accounts used by the preflight.                            |
| [solana/settle-devnet-demo.ts](solana/settle-devnet-demo.ts)                           | Read-only preflight of a cluster's programs, mint and campaign.                |
| [solana/test-marketplace-local.ts](solana/test-marketplace-local.ts)                   | Local validator test of escrow, payout and corridor sales.                     |
| [solana/test_capture_marketplace.py](solana/test_capture_marketplace.py)               | Prepare a synthetic MCAP contribution through the enterprise API for localnet. |
| [solana/test_corridor_checkout_local.py](solana/test_corridor_checkout_local.py)       | Exercise corridor checkout with a fresh local-validator mint.                  |
| [solana/test_device_registry_local.py](solana/test_device_registry_local.py)           | Execute the device registry lifecycle on an isolated loopback validator.       |
| [solana/test_marketplace_reconciliation.py](solana/test_marketplace_reconciliation.py) | Reserve and reconcile an isolated local-validator settlement.                  |
| [solana/test_marketplace_svm.py](solana/test_marketplace_svm.py)                       | Execute the built autonomy programs with reproducible financial invariants.    |
| [solana/test_x402_local.py](solana/test_x402_local.py)                                 | Exercise an independent exact-SVM buyer against the two local MCAP releases.   |

## Website assets

| Script                                                                   | Purpose                                              |
| ------------------------------------------------------------------------ | ---------------------------------------------------- |
| [capture-visual-qa.mjs](capture-visual-qa.mjs)                           | Capture website screenshots at the supported widths. |
| [generate-tbilisi-road-coverage.mjs](generate-tbilisi-road-coverage.mjs) | Build the road cells used by the browser demo.       |

## Discontinued traffic application

| Script                                     | Purpose                                                           |
| ------------------------------------------ | ----------------------------------------------------------------- |
| [verify_sumo_demo.py](verify_sumo_demo.py) | Portable pre-recording verification for the QVET SUMO demo suite. |

## Research and benchmarks

| Script                                                               | Purpose                                                                            |
| -------------------------------------------------------------------- | ---------------------------------------------------------------------------------- |
| [boreas_repeat_visit.py](boreas_repeat_visit.py)                     | Register two recorded Boreas visits and report repeat-visit pose error.            |
| [consume_multimodal.py](consume_multimodal.py)                       | Verify a pinned research release and prepare held-out occupancy features.          |
| [edge_imu_replay.py](edge_imu_replay.py)                             | Train a compact IMU freeze detector using injected faults on recorded drives.      |
| [evaluate_collection.py](evaluate_collection.py)                     | Held-out synthetic fleet replay with equal upload and spend limits.                |
| [evaluate_corridor_change.py](evaluate_corridor_change.py)           | Compare blind resurvey policies on labeled, seeded synthetic corridor decisions.   |
| [field_refresh.py](field_refresh.py)                                 | Score a byte-budgeted corridor refresh against independently revisited geometry.   |
| [fusion_replay.py](fusion_replay.py)                                 | Replay a sealed Boreas-RT release with asynchronous joint object updates.          |
| [localization_inputs.py](localization_inputs.py)                     | Fetch frozen Boreas-RT repeat-visit windows, excluding cameras and labels.         |
| [multimodal_association.py](multimodal_association.py)               | Evaluate frozen soft association on an annotated LiDAR-only challenge.             |
| [multimodal_inputs.py](multimodal_inputs.py)                         | Acquire fixed, bounded Boreas-RT sensor windows without camera data.               |
| [multimodal_replay.py](multimodal_replay.py)                         | Replay fixed Boreas-RT windows and seal an isolated WorldGraph research release.   |
| [octomap_ray_reference.cpp](octomap_ray_reference.cpp)               | Offline OctoMap reference for ray evidence batches.                                |
| [physical_ai_challenge.py](physical_ai_challenge.py)                 | Check frozen proposal filtering on a new, disjoint Boreas Objects scene.           |
| [physical_ai_data.py](physical_ai_data.py)                           | Acquire bounded, checksummed LiDAR and annotation windows from official Boreas.    |
| [physical_ai_models.py](physical_ai_models.py)                       | Fit compact held-out LiDAR research models and exercise ONNX CPU inference.        |
| [physical_ai_replay.py](physical_ai_replay.py)                       | Run a Boreas research replay and write an opt-in WorldGraph perception layer.      |
| [physical_ai_spatial.py](physical_ai_spatial.py)                     | Registration and odometry experiments for the bounded Boreas replay.               |
| [physical_ai_tracking.py](physical_ai_tracking.py)                   | Class-agnostic LiDAR proposals and Stone Soup tracking on equal detections.        |
| [radar_advantage.py](radar_advantage.py)                             | Score recorded radar retrieval and corrections against a digest-pinned corridor.   |
| [radar_inertial.py](radar_inertial.py)                               | Replay brief localization outages with raw DMU41 and recorded radar.               |
| [reflector_benchmark.py](reflector_benchmark.py)                     | Blind straight-pass reflector controls and the pinned Boreas-RT replay.            |
| [reflector_study.py](reflector_study.py)                             | Score the frozen development and independent synthetic scene blocks.               |
| [replay_ray_evidence.py](replay_ray_evidence.py)                     | Compare guarded voxel, native and OctoMap evidence on pinned research returns.     |
| [replay_signed_multisensor.py](replay_signed_multisensor.py)         | Run a signed Boreas radar/LiDAR capture through the local spool and worker.        |
| [replay_target_change_recorded.py](replay_target_change_recorded.py) | Check target observability on frozen Boreas-RT visits, without change labels.      |
| [replay_verification_mission.py](replay_verification_mission.py)     | Exercise an unfunded blind draft and approved signed fixture evidence locally.     |
| [target_change_benchmark.py](target_change_benchmark.py)             | Frozen forward model and scoring for the bounded target comparison.                |
| [train_reobservation.py](train_reobservation.py)                     | Independently verify a release, fit causal cell models, and benchmark ONNX parity. |

<!-- /generated:script-index -->
