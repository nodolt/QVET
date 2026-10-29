"""Operator commands for the QVET Autonomy enterprise API."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

import uvicorn

from qvet_autonomy.api.app import ApiSettings, create_app
from qvet_autonomy.api.store import EnterpriseStore


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m qvet_autonomy.api")
    commands = parser.add_subparsers(dest="command", required=True)
    tenant = commands.add_parser("create-tenant")
    tenant.add_argument("tenant_id")
    tenant.add_argument("display_name")
    device = commands.add_parser("register-device")
    device.add_argument("tenant_id")
    device.add_argument("device_id")
    key = commands.add_parser("issue-key")
    key.add_argument("tenant_id")
    key.add_argument("role")
    key.add_argument("scopes")
    key.add_argument("label")
    key.add_argument("--output", type=Path, required=True)
    tile = commands.add_parser("grant-tile")
    tile.add_argument("tenant_id")
    tile.add_argument("tile_id")
    campaign = commands.add_parser("assign-campaign")
    campaign.add_argument("tenant_id")
    campaign.add_argument("campaign_id")
    serve = commands.add_parser("serve")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8080)
    return parser


def main(arguments: list[str] | None = None) -> int:
    options = build_parser().parse_args(arguments)
    settings = ApiSettings.from_environment()
    if options.command == "serve":
        uvicorn.run(create_app(settings), host=options.host, port=options.port)
        return 0
    with EnterpriseStore(
        settings.enterprise_database_path, settings.capture_root
    ) as store:
        result = _execute(store, options)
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


def _execute(store: EnterpriseStore, options: argparse.Namespace) -> dict[str, str]:
    if options.command == "create-tenant":
        store.create_tenant(options.tenant_id, options.display_name)
        return {"tenant_id": options.tenant_id, "status": "ready"}
    if options.command == "register-device":
        store.register_device(options.tenant_id, options.device_id)
        return {"device_id": options.device_id, "status": "ready"}
    if options.command == "issue-key":
        issued = store.issue_api_key(
            tenant_id=options.tenant_id,
            role=options.role,
            scopes=tuple(item for item in options.scopes.split(",") if item),
            label=options.label,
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
