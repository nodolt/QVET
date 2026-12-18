# Collection intelligence

QVET publishes authenticated capture health after the capture worker validates a signed manifest and publishes its dataset. Collection advice ranks upload candidates against recent finalized mission contributions. Neither path controls a vehicle, authorizes a transfer, or changes contributor qualification. The policy catalogue lists deterministic rules, not trained models.

## Pilot operator workflow

1. Enroll a device and seal capture chunks with the existing [enterprise API contract](ENTERPRISE_API.md).
2. Queue the signed envelope and its ordered chunk files with `python -m qvet_autonomy.collection.spool`. The host runner accepts `--db PATH --limit-bytes N enqueue SIGNED_JSON PUBLIC_KEY CHUNK_FILES...`. Run `upload-one ORIGIN` with the same queue arguments and a device-bound `QVET_DEVICE_API_TOKEN` supplied through your secret manager. Use `status` to read queued, refused and completed counters. Archive only under your capture retention policy.
3. Read `/api/autonomy/v1/devices/{device_id}/health` as a tenant operator. Use `HOLD` for stale, missing or invalid observations. `BUFFER` requests local preservation when the modem reports offline; `PRIORITY_ONLY` indicates collection pressure. Never infer verified hardware condition from a signed software report alone.
4. As the mission sponsor, request collection advice with explicit byte and spend caps. Compare actual outcomes with FIFO before applying any recommendation. Preserve existing capture and settlement policies during shadow evaluation.
5. A buyer compares two pinned versions of one corridor release with `python -m scripts.corridor_consumer`. Use `--compare-version` with `--version`, the same extent and freshness cutoff. The client verifies each release digest, requires the same evidence class, and reports counts and freshness differences, not physical change claims.

The spool writes signed upload requests to a local SQLite database, verifies checksums, and commits its cursor only after an acknowledgment for the intended session. Retry after timeouts or transport errors from the same queue. An invalid acknowledgment or rejected credential leaves the queue intact. An operator must resolve the rejected head before sending newer entries. Run one uploader per spool. The byte cap measures encoded requests and does not include SQLite pages, journals or free-space overhead. Put the spool on a local disk with headroom and restricted access. Capacity refusals increment counters; I/O failures surface as errors. Verify your host SQLite against the [SQLite WAL recommendations](https://sqlite.org/wal.html) before a pilot.

For a constrained uplink, use `upload-one ORIGIN --encoding gzip` after confirming server support. The default remains `identity`. Compression applies only to chunk PUTs that shrink. The spool retains the original JSON and counts those bytes against its disk budget. A coding rejection (HTTP 415 with an empty or identity-only `Accept-Encoding` header) retries the original bytes once and selects identity for the remaining upload. Other errors preserve the cursor. See [capture ingestion](ENTERPRISE_API.md) for limits.

## Delayed corridor evidence

WorldGraph versions follow admission order. A late capture adds lineage to a new immutable version. For a shared feature ID, the latest observation supplies geometry and status. Different geometry or status at the same observation time stops publication. A late capture that advances one feature need not advance the whole tile's observation window.

Use `scripts.corridor_consumer offline` with the release ID, last delivery version, bounding box, `--local-releases`, `--survey-history` and `--history-sha256`. Keep the trusted history digest separately. The [history model](../../qvet_autonomy/world/corridor_history.py) pins a baseline and up to 32 successive deliveries by manifest SHA-256. Each manifest pins its artifact. Request one baseline GeoJSON point ID per H3 cell. Supply the source, maximum age in nanoseconds and a decision time for each delivery. Selecting an earlier version stops the replay there.

Archive the original history, release files and buyer output. Save the last delivery's `checkpoint_sha256` separately. On the next upload, supply that value via `--prior-checkpoint-sha256` alongside the new file's trusted digest. The consumer requires an exact match at an earlier delivery before returning the updated report. Each checkpoint covers the common request, every delivery through that version, the buyer reports and any frozen mission terms and drafts. This includes single observations that have yet to corroborate a result. Without a prior checkpoint the consumer verifies only the supplied history. A checkpoint reconstructed from today's file alone provides no independent record of yesterday's inputs.

Each upload identifies a new session on the target tile, the receiver's timestamp and a survey observation. The buyer sees it through the published release. Freshness runs from observation time. The trusted survey supplies the association to the baseline landmark and the independence claims. A matching session pin alone establishes neither physical identity nor measurement accuracy. Historical views retain the original evidence and reasons. A contrary supported decision links the previous event. Conflicts within the same freshness window remain unresolved.

One delivery optionally supplies verification terms. Only later uploads within the draft's target and observation window qualify as directed responses via `mission_id`. The replay compares the same buyer clock with and without directed evidence, keeping background uploads in both. Credit a new resolution only before the deadline. This comparison measures the contribution of the supplied observations. It does not establish what a different dispatch policy would have collected. All missions remain drafts.

Read `resolution_delta` per target at each delivery. A gain of 1 means the directed evidence resolves an open question. Zero means no change in the number of answers, including when late background evidence already suffices. A loss of 1 means the evidence reopens a question. Check both reasons and `within_deadline` before interpreting the result. Only an on-time gain earns `resolved_by_revisit`. Count each target once at the selected delivery. Resolution measures coverage, and physical accuracy requires independent survey truth.

Run `python -m unittest tests.autonomy.test_corridor_history` for a synthetic example through SQLite publication, pinned releases and the buyer comparison.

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

### Recorded corridor refresh

The buyer task is to recover repeat-supported geometry and inspect how recently it was seen. The offline replay compares full capture, uniform sampling, and the existing marginal ranking at 40%, 55%, and 69% byte caps. The December 3 Boreas-RT pass supplies the map; the December 10 and 23 passes score it independently on the same corridor. Reference poses place the points offline. The replay counts LiDAR geometry recovered within 0.5 m and accepts a 10 m route segment only when at least half of its repeat-supported landmarks match. Non-observation does not imply physical change.

At the 69% cap, uniform used 130.85 MB against 192.61 MB for full capture. It retained 96.1% and 95.9% of full geometric recall. Demand ranking retained 92.0% and 94.0% and lost 10 m of accepted coverage on the first revisit. Uniform beat demand ranking at every cap. Keep demand selection in shadow. The standalone DuckDB freshness check exposed a separate constraint: the uniform export retained only 37,194 of 48,137 landmarks observed in the last six seconds. Keep full capture until a buyer specifies acceptable age, coverage, and gaps.

The byte counts include measured LZ4 payload, pose, time, digest and calibration bytes, plus an assumed 300 bytes per request exchange. They do not come from a cellular capture. The 21.62-second LiDAR clip extrapolates to 32.1 GB/h at full capture and 21.8 GB/h at the uniform cap. These numbers size the recorded reference rig only, not the sparse radar pod. In a separate host test, a 223,280-byte recorded radar MCAP occupied 2,169,155 encoded request bytes in the signed spool. An injected lost acknowledgment added 251,058 retry bytes. Reopening the queue delivered all 13 chunks and cleared the backlog. The host test does not measure modem bytes or power-loss durability.

An illustrative break-even model uses the weaker revisit's 33.94 m of accepted coverage for both full and uniform. Price is acquisition cost amortized over successful clips plus contributor compensation on accepted distance. The common charge per successful refresh is `(cellular + input storage + release egress + compute + pod amortization) / (1 - reject rate) + accepted km × contributor rate`.

| Editable assumption                                    |              Low |             Base |           High |
| ------------------------------------------------------ | ---------------: | ---------------: | -------------: |
| Cellular $/GB; storage $/GB-month × months             |   0.50; 0.02 × 1 |      2; 0.03 × 3 |    5; 0.06 × 6 |
| Release egress $/GB; compute $/attempt                 |       0.04; 0.01 |       0.09; 0.03 |     0.15; 0.10 |
| Pod $ / service hours; replacement reserve             | 350 / 2,000; 15% | 550 / 1,200; 25% | 800 / 700; 40% |
| Pod minutes/attempt; reject rate; reward $/accepted km |      1; 5%; 0.25 |     2; 15%; 1.00 |   5; 30%; 3.00 |
| Break-even $ per full / uniform refresh                |    0.128 / 0.094 |    0.565 / 0.414 |  1.910 / 1.437 |
| Break-even $ per full / uniform accepted km            |      3.77 / 2.78 |    16.66 / 12.18 |  56.28 / 42.35 |

The model excludes fixed overhead, tax and margin. It prices the observed clip and assumed rates, not a commercial SLA or willingness to pay. The geometry and tabular export remain attributed, research-only and ineligible for settlement.

The [recorded perception replay](RESEARCH_REFERENCES.md#recorded-perception-replay) trains two separate LiDAR models in an optional host environment. Its `schemas/autonomy/qvet.perception_research.v1.json` layer is shadow-only and cannot enter collection policy, field control, release checkout, or reward qualification.

## Reproduction

```text
python -m scripts.autonomy_context --check
python -m unittest tests.autonomy.test_adaptive_collection tests.autonomy.test_capture_spool tests.autonomy.test_corridor_releases
pnpm test:marketplace:local --evidence-dir .tmp/collection-proof
python -m scripts.verify_capture_value .tmp/collection-proof
```

The offline verifier checks the signed-capture linkage and accounting in the archived local receipt. Confirm the enrollment key independently for device identity. The archive does not establish public-chain finality or corroborate the underlying sensor measurements.
