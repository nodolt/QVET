"""Operator commands for the QVET Autonomy enterprise API."""

from __future__ import annotations

import argparse
import json
import math
import os
import sqlite3
import time
from pathlib import Path

import uvicorn
from solders.pubkey import Pubkey

from qvet_autonomy.api.app import ApiSettings, create_app
from qvet_autonomy.api.capture_worker import CaptureWorker, load_capture_calibrations
from qvet_autonomy.api.contributions import quote_published_capture
from qvet_autonomy.api.corridor_checkout import LocalCheckout, require_loopback
from qvet_autonomy.api.corridors import CorridorSpec, CorridorStore, publish_corridor
from qvet_autonomy.api.store import EnterpriseStore
from qvet_autonomy.contracts.mission import MappingMissionV1
from qvet_autonomy.workflow.reconciliation import HttpSolanaRpcTransport
from qvet_autonomy.workflow.store import AutonomyWorkflowStore
from qvet_autonomy.world.store import WorldGraphStore


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m qvet_autonomy.api")
    commands = parser.add_subparsers(dest="command", required=True)
    corridor = commands.add_parser("publish-corridor")
    corridor.add_argument("owner")
    corridor.add_argument("release_id")
    corridor.add_argument("version", type=int)
    corridor.add_argument(
        "--tile", action="append", required=True, metavar="ID@VERSION"
    )
    corridor.add_argument(
        "--policy", choices=("private", "commercial", "local_test"), required=True
    )
    corridor.add_argument(
        "--source", choices=("owned", "fixture", "research"), required=True
    )
    corridor.add_argument("--rights-reference", required=True)
    corridor.add_argument("--price-atomic", default=0, type=int)
    withdraw = commands.add_parser("withdraw-corridor")
    withdraw.add_argument("owner")
    withdraw.add_argument("release_id")
    withdraw.add_argument("version", type=int)
    tenant = commands.add_parser("create-tenant")
    tenant.add_argument("tenant_id")
    tenant.add_argument("display_name")
    device = commands.add_parser("register-device")
    device.add_argument("tenant_id")
    device.add_argument("device_id")
    enroll = commands.add_parser("enroll-device-key")
    enroll.add_argument("tenant_id")
    enroll.add_argument("device_id")
    enroll.add_argument("epoch", type=int)
    enroll.add_argument("public_key")
    enroll.add_argument("proof")
    enroll.add_argument("--source", choices=("fixture", "operational"), required=True)
    revoke = commands.add_parser("revoke-device-key")
    revoke.add_argument("tenant_id")
    revoke.add_argument("device_id")
    revoke.add_argument("epoch", type=int)
    key = commands.add_parser("issue-key")
    key.add_argument("tenant_id")
    key.add_argument("role")
    key.add_argument("scopes")
    key.add_argument("label")
    key.add_argument("--output", type=Path, required=True)
    key.add_argument("--device-id")
    tile = commands.add_parser("grant-tile")
    tile.add_argument("tenant_id")
    tile.add_argument("tile_id")
    campaign = commands.add_parser("assign-campaign")
    campaign.add_argument("tenant_id")
    campaign.add_argument("campaign_id")
    serve = commands.add_parser("serve")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8080)
    recovery = commands.add_parser(
        "reconcile-corridor-purchases",
        help="Verify a bounded batch of existing purchase signatures",
    )
    recovery.add_argument("--limit", type=int, default=10)
    worker = commands.add_parser("process-captures")
    worker.add_argument("--once", action="store_true")
    worker.add_argument("--heartbeat", type=Path)
    worker.add_argument("--poll-seconds", type=float, default=2)
    calibration = worker.add_mutually_exclusive_group(required=True)
    calibration.add_argument("--calibrations", type=Path)
    calibration.add_argument("--assume-aligned", action="store_true")
    mission = commands.add_parser("register-mission")
    mission.add_argument("tenant_id")
    mission.add_argument("mission_file", type=Path)
    authorization = commands.add_parser("authorize-capture-contributor")
    authorization.add_argument("tenant_id", help="Campaign sponsor tenant")
    authorization.add_argument("mission_id")
    authorization.add_argument("contributor_tenant")
    authorization.add_argument(
        "recipient", help="Approved contributor payout public key"
    )
    quote = commands.add_parser("quote-capture")
    quote.add_argument("tenant_id")
    quote.add_argument("mission_id")
    quote.add_argument("session_id")
    return parser


def main(arguments: list[str] | None = None) -> int:
    parser = build_parser()
    options = parser.parse_args(arguments)
    settings = ApiSettings.from_environment()
    if options.command == "reconcile-corridor-purchases":
        checkout = _local_checkout()
        if checkout is None:
            parser.error("corridor checkout configuration is required")
        try:
            with CorridorStore(settings.enterprise_database_path) as store:
                summary = checkout.reconcile_batch(
                    store, now=int(time.time()), limit=options.limit
                )
        except ValueError as error:
            parser.error(str(error))
        print(json.dumps(summary, sort_keys=True))
        return 0
    if options.command == "serve":
        checkout = _local_checkout()
        if checkout is not None and options.host != "127.0.0.1":
            parser.error("local checkout server must bind to 127.0.0.1")
        uvicorn.run(
            create_app(settings, checkout=checkout),
            host=options.host,
            port=options.port,
            access_log=False,
        )
        return 0
    if options.command == "process-captures":
        if not math.isfinite(options.poll_seconds) or options.poll_seconds < 0.1:
            parser.error("--poll-seconds must be finite and at least 0.1")
        try:
            return _process_captures(settings, options)
        except KeyboardInterrupt:
            return 0
    with EnterpriseStore(
        settings.enterprise_database_path, settings.capture_root
    ) as store:
        if settings.protected_checkout and options.command in (
            "withdraw-corridor",
            "revoke-device-key",
        ):
            from contextlib import closing

            from qvet_autonomy.api.protection_queue import require_hold

            with closing(sqlite3.connect(settings.enterprise_database_path)) as control:
                try:
                    require_hold(control)
                except TimeoutError as error:
                    parser.error(str(error))
        if options.command == "publish-corridor":
            try:
                pins = tuple(
                    (value.rsplit("@", 1)[0], int(value.rsplit("@", 1)[1]))
                    for value in options.tile
                    if "@" in value
                )
                if len(pins) != len(options.tile):
                    raise ValueError("each --tile requires ID@VERSION")
                spec = CorridorSpec(
                    options.release_id,
                    options.version,
                    options.owner,
                    options.policy,
                    options.source,
                    options.rights_reference,
                    pins,
                    options.price_atomic,
                )
                with WorldGraphStore(settings.worldgraph_database_path) as world:
                    print(
                        json.dumps(
                            publish_corridor(store, world, spec, now_ns=time.time_ns()),
                            sort_keys=True,
                        )
                    )
            except ValueError as error:
                parser.error(str(error))
            return 0
        if options.command == "withdraw-corridor":
            try:
                with CorridorStore(settings.enterprise_database_path) as corridors:
                    corridors.withdraw(
                        options.owner, options.release_id, options.version
                    )
            except ValueError as error:
                parser.error(str(error))
            return 0
        if options.command in (
            "register-mission",
            "quote-capture",
            "authorize-capture-contributor",
        ):
            try:
                return _execute_mission_command(settings, store, options)
            except ValueError as error:
                parser.error(str(error))
        try:
            result = _execute(store, options)
        except (PermissionError, ValueError) as error:
            parser.error(str(error))
    if options.command == "issue-key":
        _write_credential(options.output, result)
        print(
            json.dumps(
                {"key_id": result["key_id"], "status": "written"}, sort_keys=True
            )
        )
    else:
        print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 0


def _local_checkout() -> LocalCheckout | None:
    env = (
        "QVET_LOCAL_CHECKOUT_RPC",
        "QVET_LOCAL_CHECKOUT_GENESIS",
        "QVET_LOCAL_CHECKOUT_MINT",
        "QVET_LOCAL_CHECKOUT_MERCHANT",
        "QVET_LOCAL_CHECKOUT_ORIGIN",
    )
    values = tuple(os.environ.get(key, "") for key in env)
    if not any(values):
        return None
    if not all(values):
        raise ValueError(
            "local checkout requires all five QVET_LOCAL_CHECKOUT settings"
        )
    rpc, genesis, mint, merchant, origin = values
    require_loopback(rpc)
    return LocalCheckout(
        HttpSolanaRpcTransport(rpc, timeout_seconds=5.0, loopback_only=True),
        genesis,
        Pubkey.from_string(mint),
        Pubkey.from_string(merchant),
        origin,
    )


def _execute_mission_command(
    settings: ApiSettings, store: EnterpriseStore, options: argparse.Namespace
) -> int:
    with AutonomyWorkflowStore(settings.workflow_database_path) as workflow:
        if options.command == "register-mission":
            mission = MappingMissionV1.from_json(
                options.mission_file.read_text(encoding="utf-8")
            )
            owner = workflow.campaign_owner(
                mission.campaign_id
            ) or store.campaign_owner(mission.campaign_id)
            if owner != options.tenant_id:
                raise ValueError("campaign is not assigned to the tenant")
            output = workflow.register_mission(mission).to_json()
        elif options.command == "authorize-capture-contributor":
            workflow.authorize_capture_contributor(
                options.mission_id,
                options.tenant_id,
                options.contributor_tenant,
                options.recipient,
            )
            output = json.dumps(
                {"status": "authorized", "mission_id": options.mission_id}
            )
        else:
            output = quote_published_capture(
                store,
                workflow,
                tenant_id=options.tenant_id,
                mission_id=options.mission_id,
                session_id=options.session_id,
                now_ns=time.time_ns(),
            ).to_json()
    print(output)
    return 0


def _process_captures(settings: ApiSettings, options: argparse.Namespace) -> int:
    calibrations = (
        None
        if options.calibrations is None
        else load_capture_calibrations(options.calibrations)
    )
    with (
        EnterpriseStore(
            settings.enterprise_database_path, settings.capture_root
        ) as access,
        WorldGraphStore(settings.worldgraph_database_path) as world,
    ):
        worker = CaptureWorker(
            access,
            world,
            calibrations=calibrations,
            assume_aligned=options.assume_aligned,
        )
        while True:
            try:
                result = worker.run_once()
                if options.heartbeat:
                    options.heartbeat.touch()
            except sqlite3.OperationalError:
                result = "STORAGE_UNAVAILABLE"
            if result is not None or options.once:
                print(json.dumps({"status": result or "IDLE"}), flush=True)
            if options.once:
                return 0 if result in (None, "PUBLISHED") else 1
            if result in (None, "STORAGE_UNAVAILABLE"):
                time.sleep(options.poll_seconds)


def _execute(store: EnterpriseStore, options: argparse.Namespace) -> dict[str, str]:
    if options.command == "create-tenant":
        store.create_tenant(options.tenant_id, options.display_name)
        return {"tenant_id": options.tenant_id, "status": "ready"}
    if options.command == "register-device":
        store.register_device(options.tenant_id, options.device_id)
        return {"device_id": options.device_id, "status": "ready"}
    if options.command == "enroll-device-key":
        store.enroll_device_key(
            options.tenant_id,
            options.device_id,
            options.epoch,
            options.public_key,
            options.proof,
            source=options.source,
        )
        return {"device_id": options.device_id, "status": "enrolled"}
    if options.command == "revoke-device-key":
        store.revoke_device_key(options.tenant_id, options.device_id, options.epoch)
        return {"device_id": options.device_id, "status": "revoked"}
    if options.command == "issue-key":
        issued = store.issue_api_key(
            tenant_id=options.tenant_id,
            role=options.role,
            scopes=tuple(item for item in options.scopes.split(",") if item),
            label=options.label,
            device_id=options.device_id,
        )
        return {"key_id": issued.key_id, "token": issued.token}
    if options.command == "grant-tile":
        store.grant_tile(options.tenant_id, options.tile_id)
        return {"tile_id": options.tile_id, "status": "granted"}
    store.assign_campaign(options.tenant_id, options.campaign_id)
    return {"campaign_id": options.campaign_id, "status": "assigned"}


def _write_credential(path: Path, payload: dict[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(payload, sort_keys=True, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    raise SystemExit(main())
