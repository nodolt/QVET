# Collection intelligence

QVET publishes authenticated capture health after the capture worker validates a signed manifest and publishes its dataset. Collection advice ranks upload candidates against recent finalized mission contributions. Neither path controls a vehicle, authorizes a transfer, or changes contributor qualification. The policy catalogue lists deterministic rules, not trained models.

## Pilot operator workflow

1. Enroll a device and seal capture chunks with the existing [enterprise API contract](ENTERPRISE_API.md).
2. Queue the signed envelope and its ordered chunk files with `python -m qvet_autonomy.collection.spool`. The host runner accepts `--db PATH --limit-bytes N enqueue SIGNED_JSON PUBLIC_KEY CHUNK_FILES...`. Run `upload-one ORIGIN` with the same queue arguments and a device-bound `QVET_DEVICE_API_TOKEN` supplied through your secret manager. Use `status` to read queued, refused and completed counters. Archive only under your capture retention policy.
3. Read `/api/autonomy/v1/devices/{device_id}/health` as a tenant operator. Use `HOLD` for stale, missing or invalid observations. `BUFFER` requests local preservation when the modem reports offline; `PRIORITY_ONLY` indicates collection pressure. Never infer verified hardware condition from a signed software report alone.
4. As the mission sponsor, request collection advice with explicit byte and spend caps. Compare actual outcomes with FIFO before applying any recommendation. Preserve existing capture and settlement policies during shadow evaluation.
5. A buyer compares two pinned versions of one corridor release with `python -m scripts.corridor_consumer`. Use `--compare-version` with `--version`, the same extent and freshness cutoff. The client verifies each release digest, requires the same evidence class, and reports counts and freshness differences, not physical change claims.

The spool writes signed upload requests to a local SQLite database, verifies checksums, and commits its cursor only after an acknowledgment for the intended session. Retry after timeouts or transport errors from the same queue. An invalid acknowledgment or rejected credential leaves the queue intact. An operator must resolve the rejected head before sending newer entries. Run one uploader per spool. The byte cap measures encoded requests and does not include SQLite pages, journals or free-space overhead. Put the spool on a local disk with headroom and restricted access. Capacity refusals increment counters; I/O failures surface as errors. Verify your host SQLite against the [SQLite WAL recommendations](https://sqlite.org/wal.html) before a pilot.

## Evaluation and promotion

`python -m scripts.evaluate_collection` compares FIFO with advisory ranking on 32 held-out synthetic scenarios (seeds 100 through 131). Both policies use a 54,000-byte cap per 15-minute window and a 120,000-atomic-unit scenario cap. The replay separates predicted and observed quality and delays candidate availability. It counts observations six hours old or older as stale. Time to first refresh is the median of scenario medians, excluding cells that never refreshed. These are policy tests, not measurements of radio traffic, hardware accuracy, fleet scale or USDC execution.

| Metric                                  |       FIFO | Marginal selection |
| --------------------------------------- | ---------: | -----------------: |
| Encoded upload bytes                    | 43,769,602 |         20,046,875 |
| Stale cells at end                      |        219 |                154 |
| Cumulative freshness gain, basis points |  3,461,588 |          3,758,653 |
| Median minutes to first refresh         |      86.25 |                 45 |
| Simulated rewards, USDC atomic units    |  3,482,875 |          3,779,867 |

The planner improved coverage and bytes but increased spend by 8.5%. It failed the no-increase spending gate and stays in shadow. Add `--require-gate` to make the experiment return a failing exit status when it misses a promotion threshold. The evaluation never charges or pays a wallet. Production promotion requires held-out devices and corridors, signed timestamps checked against known references, physical outage and power-loss tests, and buyer-approved quality and cost targets.

The first learning candidate is a device health classifier against the current rule baseline, once labeled fault history exists. Measure missed faults, false holds, time to detect, CPU, memory and data cost across devices and runs. Evaluate quantization only after a model clears those gates; retain the deterministic fallback. This policy baseline uses deterministic rules without trained weights or external inference runtimes.

The [recorded perception replay](RESEARCH_REFERENCES.md#recorded-perception-replay) trains two separate LiDAR models in an optional host environment. Its `schemas/autonomy/qvet.perception_research.v1.json` layer is shadow-only and cannot enter collection policy, field control, release checkout, or reward qualification.

## Reproduction

```text
python -m scripts.autonomy_context --check
python -m unittest tests.autonomy.test_adaptive_collection tests.autonomy.test_capture_spool tests.autonomy.test_corridor_releases
pnpm test:marketplace:local --evidence-dir .tmp/collection-proof
python -m scripts.verify_capture_value .tmp/collection-proof
```

The offline verifier checks the signed-capture linkage and accounting in the archived local receipt. Confirm the enrollment key independently for device identity. The archive does not establish public-chain finality or corroborate the underlying sensor measurements.
