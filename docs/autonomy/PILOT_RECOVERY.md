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

The normal signed completion transaction commits READY and the pending outbox together. The capture GET exposes the service observation under the existing credential scope. Completion still promises local acceptance only. A crash before the external witness commits leaves unknown coverage. No independent system learns of that acknowledgment automatically. Run the trusted local agent with Custody.drain on the service chunk root to retry pending outbox entries after restart. Investigate an ineligible entry before continuing. Older completions have unknown protection. Never infer coverage from a sequence number, worker success or a local flag.

The second phase runs on a trusted maintenance host with access to the service store and the sealed queue. Keep the HTTP and device processes away from recovery credentials. Use separate storage, trust and key directories. Initialize an empty recovery set with a private 32-byte random storage identity file named identity and a separate AES-256 key from the approved key store. Use Reader(objects, key_file) and RecoverySet(reader, trust) from qvet_autonomy.api.protection. With writers drained, the authorized operator calls rotate with the current buyer checkpoint, deletion holds, authority expiry, retention deadline, minimum remaining interval and an explicit reclaim decision. A fresh base must include the enrolled keys and a recovery credential scoped to the affected device. Preserve that credential separately. Pin the authority against the current source. Protect the witness database from rollback.

Each protected object holds at most 128 MiB of plaintext. The agent uses AES-GCM and a fresh nonce, flushes the temporary file, links without replacing, then authenticates a separate read. The operator verifies a complete staged restore before committing the generation pointer. Preserve previous generations. The local adapter supplies no hardware isolation, enforced retention, host crash guarantee for directory metadata, key escrow or access control against the storage administrator. Budget for plaintext staging on a restricted volume, encoded snapshots and retained generations. Stop intake before storage exhaustion.

Use the spool command with the same database and limit as the uploader. Run protection-status for local counts. Run protect followed by the session ID and --service-db, --objects, --trust and --key-file paths from the trusted host. First omit --reclaim. Inspect RecoverySet.coverage(), blocked entries and pending age. A value of -1 means unknown. The verified state records authenticated readback. Reclaimable records the last permission check. With --reclaim the agent validates the specific bytes, active epoch, independent witness, base, policy, paid history and remaining retention again. SQLite commits request deletion, byte accounting and the deduplication tombstone together. A retry frees zero additional bytes. File allocation and separate source MCAPs remain independent of spool capacity.

Before changing access, withdrawing data or opening another purchase, call RecoverySet.hold with the accumulated deletion decisions. Keep the current external authority and buyer checkpoints under separate operator control. This local interlock requires operator coordination. It does not subscribe to external changes. Block serving and cleanup during review. Reconcile outstanding intents and finalized history before rotating. An expired grant requires operator re-authorization and independent reconciliation. Never renew from the backup alone.

For a second-host exercise, quiesce writers and transfer only the sealed object directory and consistent external witness through approved independent storage. Obtain current credentials, buyer pins, latest authority and key separately. Deny access to both source roots and probe them from the recovery process. On the new host, open RecoverySet with the trusted inputs, check grant and coverage, then call restore_to on an unused destination. Compare each expected ID with the protected inventory. For every verified increment, use replay with http_transport and the separately held scoped credential. Run the existing worker with the matching calibration. Verify the complete publication mapping and buyer digests before reopening access. Use a read-only checkout with reconciliation against the original ledger. Never start a new purchase to repair an absent intent. Quarantine gaps and rights conflicts. The local rehearsal uses generated fixtures, loopback and temporary access restrictions on one machine. It does not establish a second-host result.
