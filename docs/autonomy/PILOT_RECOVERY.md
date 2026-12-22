# Autonomy local recovery exercise

Run from the current source root. Include the shared radar types from qvet_demo, all scripts and schemas. Leave municipal runtimes and device interfaces stopped. Use one unprivileged account, a private local disk and no production configuration. Windows needs the WSL and Agave prerequisites in [RELEASE.md](RELEASE.md), the pinned Node and pnpm toolchain, Python 3.12 and cached Cargo inputs. Reserve loopback port 8899. Keep .tmp outside web and release inputs.

Use a new environment and verify the dependency source. The optional measurement dependency psutil 7.2.2 uses the BSD 3-Clause license. It supplies process RSS and write counters without an agent or hosted bill. Remove the disposable environment after review. Production packages do not depend on it.

```powershell
$work = ".tmp/env-$([guid]::NewGuid())"
uv venv --python 3.12 $work
$python = "$work/Scripts/python.exe"
uv pip install --python $python -r requirements-autonomy.txt psutil==7.2.2
& $python -B -m scripts.pilot_rehearsal --extended
```

For repeated runs with a prepared interpreter, the last line runs the complete local exercise. Omit --extended for the four original workloads and sponsored checkout without the additional Rust client. The extended profile requires stable host Rust and the locked native buyer dependencies. The launcher checks the ignored destination and creates a new directory. Keep that entire directory private. The local validator creates a test mint. No command needs a real wallet. Use the exit code and per-stage output. A successful repair reports one replayed capture and zero missing or duplicate publications. A missing-copy control reports one missing capture.

## Operation

The command below runs the short service exercise alone. Use a fresh path on every attempt.

```powershell
& $python -B -m scripts.pilot_service ".tmp/service-$([guid]::NewGuid())"
```

The API binds an ephemeral IPv4 loopback port. The supervisor holds the generated device credential in memory and uploads one signed synthetic session through CaptureSpool. A separate worker process uses the corresponding fixture calibration. Both open the same local SQLite stores. The service checks readiness, pauses and resumes the worker, drains it and stops HTTP. A heartbeat marks progress even with no jobs. The supervisor waits for the child to stop. A stale running marker requires operator verification of process exit. Inspect the cause before retry. Do not mount SQLite across hosts, expose a port, grant device privileges or reuse the municipal Compose profile.

The device stores the session creation, each chunk and completion in order. HTTP completion advances a cursor past the final step. It leaves all bytes on the device. queued_bytes counts pending inputs and retained_bytes counts completed copies. Admission checks both. Full queues reject new data and increment refusal counts. Never run an older uploader against an upgraded spool. It lacks the retained-state cursor. No autonomous deletion or coverage assertion follows from acceptance. Protect the device volume. Stop acquisition, preserve the spool and reconcile coverage before any authorized archival or retention action.

The pilot distinguishes a durable chunk from a completed upload, a worker publication, a corridor release and a finalized entitlement. The last two use separate digests and version checks. A missing capture remains unresolved. Never synthesize its output or replace a missing payment intent. Replay the original requests through a current device credential only after checking the external deletion register, authority and permitted use. Quarantine damaged data and denied or expired credentials. If both copies disappear there is no byte recovery. The restored service cannot infer an acknowledgment absent from all independent records.

## Stopped-writer backup

Drain the API, worker, checkout and workflow writers first. Use separate local service, sink and restricted trust directories. The operator command accepts these three paths in that order. The example uses the existing disposable service drill directories after shutdown.

```powershell
$base = Read-Host "Private exercise directory"
$a = "$base/fresh"
$b = "$base/sink"
$t = "$base/trust"
& $python -m scripts.pilot_backup dry-run $a $b $t
& $python -m scripts.pilot_backup backup $a $b $t
& $python -m scripts.pilot_backup verify $a $b $t
& $python -m scripts.pilot_backup age $a $b $t
& $python -m scripts.pilot_backup restore "$base/recovered" $b $t
```

Use --generation with a specific known-good generation if the latest one fails. The example timer target deploy/autonomy-backup.example.ps1 fails on any nonzero exit. An operator who approves a cadence would schedule that file in Task Scheduler with the four absolute arguments and checkout working directory. Select “Do not start a new instance”. No schedule ships active. The exclusive lock in the trust directory also rejects overlapping backup commands. Verify the last successful generation and its age after every job. Remove a stale lock only after confirming no writer remains. Never overwrite a failed generation.

The backup reserves all three SQLite writer slots before copying. Busy writers abort the operation. Each generation verifies database integrity, referenced bytes and release hashes before promotion. The trust record stores a separate inventory digest. The service operator must protect that record and supply a current independent authority fingerprint, deletion list and buyer checkpoint in current.json. The authority subcommand prints the access-state digest of a trusted running source. Retain it outside the failure domain after each access change. Never derive the current fingerprint from the suspect backup. Example structure for a new installation without a buyer checkpoint follows.

```text
{"authority":"<current SHA-256 from the access owner>","deleted":[],"checkpoint":null}
```

After first delivery replace null with the three-element array of release identifier, integer version and artifact SHA-256 from the buyer. Reconcile withdrawals, revoked credentials, new access grants and deletions separately. A mismatch or matching deletion blocks promotion. The operator must establish the currency of these records independently. Missing client records, conflicting erasure requirements and paid lineage require a private incident. Preserve receipts. Never restore an older authority snapshot as a shortcut. Keep signing and replay credentials outside backup media.

## Observability and support

The local profile writes metrics.prom and a SQLite incident journal inside the restricted directory. No monitoring listener or API credential exists. Scrapes aggregate the durable sessions once. Publication latency starts at the last server chunk timestamp and ends at the worker processing timestamp. It excludes corridor generation. The load driver separately measures scheduled arrival through corridor publication. The local receiver deduplicates by bounded category across restarts. A negative age or unresolved count means missing evidence. The operator supplies a current unresolved count from independent acknowledgments. Treat an unknown count as an incident. The drill uses test thresholds, never a service commitment.

For a standalone scrape, run the following under the restricted monitoring account. Give it read access to the service and trust inputs and write access only to the private receiver. File ACLs supply isolation. The monitor verifies the whole backup on each call, so choose a polling interval appropriate to its size.

```powershell
$limit = [int](Read-Host "Approved maximum backup age in seconds")
& $python -B -m scripts.pilot_monitor $a $b $t "$base/receiver.db" --backup-limit-seconds $limit
```

For a disposable timer rehearsal, the following countdown runs once in the current shell after writers stop. No scheduled task remains.

```powershell
Start-Sleep -Seconds 10
& ./deploy/autonomy-backup.example.ps1 -Python $python -Service $a -Sink $b -Trust $t
if ($LASTEXITCODE) { throw "Backup failed. Preserve the previous verified generation." }
```

- Worker absent or backlog growing. Check heartbeat and last lease, pause intake, restart one worker and verify publication count, queue drain and hash.
- Backup stale or corrupt. Stop release, isolate the generation, verify an independent pin, try a known-good restore and reconcile later receipts.
- Purchase pending. Poll the original resource and honor Retry-After. Use the read-only reconciler. Escalate missing intent or uncertain finality to the settlement owner without a new signature.
- Buyer correction. Compare the pinned observation cutoff with the publication cutoff. Recheck expired evidence before interpreting the latest revision.

Record private reference, severity, impact, accountable role, UTC timeline, detection, action, escalation, resolution, independent verification and closure. Include aggregate counts and digests only. Exclude bearer values, raw requests, wallet data, locations and signed payloads. Escalate potential loss or unauthorized access immediately to the service and privacy owners. Confirm roles, channel, coverage hours and terms separately.

## Release and rollback

Only fixture submissions use local_test on a disposable validator. The independent reader checks the private revision proof. The paid fixture publishes the same pinned tile bytes with separate sandbox terms. The price covers the artifact alone. Research data stays private. Commercial publication requires an explicit ExportPolicy from a trusted approval process. The current policy limits the purpose, static field set and destination. Runtime expiry stops access. The retention deadline records a review obligation without automated erasure. Access to the release manifest includes lineage and requires separate rights review. The operator owns the approval record and legal basis.

Require passing contract, spool, tenant, alert and restore checks, independent review and a tested recovery point before deployment. Roll back the API only with compatible code and a verified separate restore. Keep the newer spool reader until every retained upload has independent coverage. Keep older snapshots offline. Never roll back authority, intents, device epochs or buyer evidence. No production schedule, hosted redundancy, off-site encryption, audited compliance or field performance follows from this exercise.

## Independent capture storage

The normal signed completion transaction commits READY and the pending outbox together. The capture GET exposes the service observation under the existing credential scope. Completion still promises local acceptance only. A crash before the external witness commits leaves unknown coverage. No independent system learns of that acknowledgment automatically. Start the independent protection worker below. It reads persisted signed inputs and skips quarantined entries until their retry deadline. Older completions have unknown protection. Never infer coverage from a sequence number, worker success or a local flag.

The second phase runs on a trusted maintenance host with access to the service store and the sealed queue. Keep the HTTP and device processes away from recovery credentials. Use separate storage, trust and key directories. Initialize an empty recovery set with a private 32-byte random storage identity file named identity and a separate AES-256 key from the approved key store. Use Reader(objects, key_file) and RecoverySet(reader, trust) from qvet_autonomy.api.protection. With writers drained, the authorized operator calls rotate with the current buyer checkpoint, deletion holds, authority expiry, retention deadline, minimum remaining interval and an explicit reclaim decision. A fresh base must include the enrolled keys and a recovery credential scoped to the affected device. Preserve that credential separately. Pin the authority against the current source. Protect the witness database from rollback.

Each protected object holds at most 128 MiB of plaintext. The agent uses AES-GCM and a fresh nonce, flushes the temporary file, links without replacing, then authenticates a separate read. The operator verifies a complete staged restore before committing the generation pointer. Preserve previous generations. The local adapter supplies no hardware isolation, enforced retention, host crash guarantee for directory metadata, key escrow or access control against the storage administrator. Budget for plaintext staging on a restricted volume, encoded snapshots and retained generations. Stop intake before storage exhaustion.

Use the spool command with the same database and limit as the uploader. Run protection-status for local counts. Run protect followed by the session ID and --service-db, --objects, --trust and --key-file paths from the trusted host. First omit --reclaim. Inspect RecoverySet.coverage(), blocked entries and pending age. A value of -1 means unknown. The verified state records authenticated readback. Reclaimable records the last permission check. With --reclaim the agent validates the specific bytes, active epoch, independent witness, base, policy, paid history and remaining retention again. SQLite commits request deletion, byte accounting and the deduplication tombstone together. A retry frees zero additional bytes. File allocation and separate source MCAPs remain independent of spool capacity.

Before changing access, withdrawing data or opening another purchase, call RecoverySet.hold with the accumulated deletion decisions. Keep the current external authority and buyer checkpoints under separate operator control. This local interlock requires operator coordination. It does not subscribe to external changes. Block serving and cleanup during review. Reconcile outstanding intents and finalized history before rotating. An expired grant requires operator re-authorization and independent reconciliation. Never renew from the backup alone.

## Supervised outbox and transfer

Use a single service root with enterprise.sqlite3, worldgraph.sqlite3, workflow.sqlite3 and chunks. The public command defaults to another chunk directory. Set QVET_CAPTURE_ROOT to the same chunks directory and QVET_AUTONOMY_STATE_DIR to the service root. Set QVET_PROTECTION_LIMIT to a positive outstanding-session limit before acquisition. The supervised configuration uses 64. Zero retains legacy behavior. The limit counts open and pending sessions. It does not reserve disk bytes. Enforce a separate disk quota and stop early for snapshot staging. HTTP 429 leaves the device cursor unchanged. Retry the same signed session with backoff.

Run the three processes in separate shells. Give only the maintenance process access to objects, trust and the recovery key. Set QVET_PROTECTED_CHECKOUT=1 on the API and administrative CLI to require a worker hold before signed payment submission, withdrawal and device revocation. The local checkout still requires loopback. Apply changes through these guarded paths only. Direct database edits and alternate clients bypass that coordination. Freeze all writers and reconcile each outstanding intent before replacing the held generation. Never resolve a missing payment by signing again.

```powershell
& $python -m qvet_autonomy.api serve
& $python -m qvet_autonomy.api process-captures --calibrations $calibrations
& $python -m scripts.protection_worker serve $service --objects $objects --trust $trust --key-file $key --limit 8 --stop-file $stop
& $python -m scripts.protection_worker health $service
```

Provision the generation first. Create the designated stop file to drain the active batch. Use a new stop path at restart. Service retries use 60-second leases, 1 to 60 second exponential backoff per item and a persistent shared three-second pause on storage or authority failure. Review attempts, distinct sessions, pending age and blocked counts separately. The device never reclaims via HTTP.

GET the existing scoped capture session with query parameter durability equal to the lowercase signed manifest digest. Inspect durability.state even on HTTP 200. Pending, conflict, unknown and unavailable require retention. Poll with backoff. The worker rechecks the current authority, generation, independent inventory and requested identity before answering a fresh challenge. Budget two seconds for the response. The witness commits verification after authenticated object readback. A lost response leaves that record intact. A successful receipt states coverage at checked_ns subject to the earlier of withdrawal, key or authority loss and expires_ns. It supplies no erasure authority. Earlier local success has an unbounded exposure window until external verification. An unwitnessed completion remains unknown.

The hold, renew, export and preflight subcommands accept the same positional service root and storage options as serve. They work with the original service offline. Hold optionally accepts --decision with a JSON array of deletions and only tightens restrictions. For renew, supply --decision with a private operator-approved Renewal document. A separate records custodian must pin the current controls row number, SHA-256 of the Grant JSON, generation, access fingerprint, ordered payment pins, buyer checkpoint, deletion set and inventory digest (canonical compact JSON of all current expectations ordered by session). Include a unique approval digest, issue time and explicit expiry in nanoseconds. Keep this record separately at each change. Never derive current authority from backup contents. The operator account and protected decision file form the trust boundary. The code checks agreement and freshness within five minutes. It does not authenticate the human or detect joint rollback of all independent inputs. Renewal leaves retention unchanged. A held or divergent set requires separate reconciliation. A restored API stops accepting credentials at its recorded deadline. Stop the service on any intervening adverse policy decision. Re-promote only after approval.

Export adds --destination for a new directory of sealed objects only. Supply a fresh independent decision for preflight on the receiving side and a separate up-to-date witness. Give the media courier ciphertext only, the records custodian exclusive authority administration, the recovery operator read access to sealed objects and keys with private staging, and buyers only their scoped HTTP credentials and prior pins. Check the generation, key, holds, deletion list, access changes, independent completion inventory, paid history, retention and buyer pins before promotion.

The optional deploy/autonomy.compose.yml profile requires a separately verified local qvet-autonomy image digest with the locked Python environment and source. Pulling is disabled. Use dedicated external volumes and a group-writable state directory for the two SQLite writers. Only protection mounts trust, objects and the read-only key. Observability reads the service volume, so treat it as privileged. Its metrics describe local observations. Keep all listeners private. The separate scripts.pilot_alerts drill takes a directory of approved Prometheus and Alertmanager binaries and a fresh output path. It uses synthetic gauges, loopback and disposable state.

Upgrade with writers stopped and a verified backup. Open the service and device stores to create additive scheduling tables. Older generations require a fresh independent rotation for the restrictions pin. Roll back by stopping intake and retaining every spool, witness and paid record. Restore a verified compatible copy into a fresh directory. Older code lacks the receipt, admission, hold and lease guards. Keep it offline until reconciliation.

For a second-host exercise, quiesce writers and transfer only the sealed object directory and consistent external witness through approved independent storage. Obtain current credentials, buyer pins, latest authority and key separately. Deny access to both source roots and probe them from the recovery process. On the new host, open RecoverySet with the trusted inputs, check grant and coverage, then call restore_to on an unused destination. Compare each expected ID with the protected inventory. For every verified increment, use replay with http_transport and the separately held scoped credential. Run the existing worker with the matching calibration. Verify the complete publication mapping and buyer digests before reopening access. Use a read-only checkout with reconciliation against the original ledger. Never start a new purchase to repair an absent intent. Quarantine gaps and rights conflicts. The local rehearsal uses generated fixtures, loopback and temporary access restrictions on one machine. It does not establish a second-host result.
