"""Generate a static contract reference or serve the native docs on loopback."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import shutil
import socket
import subprocess
import tarfile
import webbrowser
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import NotRequired, TypedDict, cast

from scripts.pilot_contract import fingerprint
from scripts.release_checks import WIRE, require

TITLE = "QVET-API-Reference.html"
FILES = {TITLE, "openapi.json", "openapi.sha256", "coverage.json"}
PURCHASE = "/api/autonomy/v1/corridor-purchases/{purchase_id}/artifact"
NOTES = {
    "200": "Payment finalized. Save the GeoJSON, its ETag and the receipt.",
    "202": "Payment is pending. Wait for Retry-After, then read the same URL again.",
    "402": "Payment is required. Read the terms in PAYMENT-REQUIRED before signing.",
}
# Published npm integrity for swagger-ui-dist 5.36.0. Only the UI and CSS are read.
INTEGRITY = "Lt6/Kb0gXmLdiabLhvso4VdJP9V7qJWB0zh0gzeXUV3+CMOTzMmvpJRSXN7EAjfwixwmoi9ezDbLHiexC7lA9A=="
CSS = """
*{box-sizing:border-box}body{margin:0;color:#142537;background:#fff;font:15px/1.48 system-ui,sans-serif}
header{display:flex;align-items:center;gap:24px;padding:17px 4%;background:#122536;color:white}
header b{font-size:20px;letter-spacing:.1em}header span{margin-left:auto;color:#b9d7e2}
main{max-width:1410px;margin:auto;display:grid;grid-template-columns:282px minmax(0,1fr);padding:0 4%}
nav{position:sticky;top:0;max-height:100vh;overflow:auto;padding:20px 16px 32px 0;font-size:13px}
a{color:#12557c;text-decoration:none}a:hover{text-decoration:underline}a:focus-visible,summary:focus-visible{outline:3px solid #0075be;outline-offset:2px}
nav a{display:block;padding:4px 6px}nav strong{display:block;border-top:1px solid #d6e0e5;color:#5c7080;letter-spacing:.11em;text-transform:uppercase;font-size:11px;padding:10px 6px 3px;margin-top:6px}
section{min-width:0;border-left:1px solid #d6e0e5;padding:26px 0 56px 4%}
h1,h2{letter-spacing:-.03em;line-height:1.17;margin:6px 0 14px}h1{font-size:32px}h2{font-size:26px}h3{font-size:17px;margin:21px 0 7px}
small{font:12px monospace;letter-spacing:.06em;color:#496073}p{max-width:78ch;color:#455965}
code,pre{font:13px/1.5 ui-monospace,Consolas,monospace;overflow-wrap:anywhere;white-space:pre-wrap}
pre{background:#f2f6f8;padding:14px}summary{cursor:pointer;color:#12557c;padding:12px 0}
i{font:700 12px monospace;display:inline-block;width:46px;color:#12644e}i.POST{color:#175bae}i.PUT{color:#945300}
.route,.facts{display:flex;align-items:baseline;gap:12px;flex-wrap:wrap}
.route{padding:12px 15px;background:#edf5f6;border-left:3px solid #0f7668}.route code{font-size:15px;font-weight:bold}
.facts{font-size:14px;margin:12px 0;gap:8px 22px}.facts b{font-weight:600}
table{width:100%;border-collapse:collapse;text-align:left;font-size:14px}td,th{padding:8px;border-bottom:1px solid #dce5ea;vertical-align:top;overflow-wrap:anywhere}th{background:#f2f6f8;font-size:12px;color:#425669}
td:first-child{font-weight:600}article{margin-top:32px;padding:22px 0;border-top:2px solid #193a50;scroll-margin-top:5px}
article:target h2{color:#075a67}.index td{padding:6px 8px}.index code{font-size:12px}
@media(max-width:900px){main{display:block}nav{position:static;max-height:190px}section{border:0;padding-left:0}table{table-layout:fixed}th:first-child{width:20%}header{gap:10px;font-size:12px}td,th{padding:5px}td code{font-size:11px}}
"""


def contract() -> dict[str, object]:
    from qvet_autonomy.api.recovery import settings_at
    from scripts.pilot_recovery import api

    with TemporaryDirectory() as temp, api(settings_at(Path(temp))) as client:
        data: dict[str, object] = client.get("/openapi.json").raise_for_status().json()
        return data


def code(value: str) -> str:
    return "<code>" + escape(value) + "</code>"


def fold(title: str, value: object) -> str:
    return f"<details><summary>{title}</summary><pre>{escape(json.dumps(value, indent=2, sort_keys=True))}</pre></details>"


class Reply(TypedDict):
    description: str
    headers: NotRequired[dict[str, object]]
    content: NotRequired[dict[str, object]]


Operation = TypedDict(
    "Operation",
    {
        "operationId": str,
        "summary": str,
        "tags": list[str],
        "x-qvet-scope": str,
        "parameters": list[dict[str, object]],
        "responses": dict[str, Reply],
        "requestBody": object,
    },
    total=False,
)


def render(spec: dict[str, object]) -> tuple[str, dict[str, int]]:
    require(fingerprint(spec) == WIRE, "Unapproved contract drift")
    spec = json.loads(json.dumps(spec, sort_keys=True))
    info = cast(dict[str, str], spec["info"])
    paths = cast(dict[str, dict[str, Operation]], spec["paths"])
    title = escape(info["title"])
    nav = ['<a href="#overview">All operations</a>']
    index = []
    details = []
    ids = set()
    public = 0
    group = ""
    operations = sorted(
        (op.get("tags", ["health"])[0], path, method, op)
        for path, methods in paths.items()
        for method, op in methods.items()
    )
    for tag, path, method, op in operations:
        ident = escape(op["operationId"])
        require(ident not in ids, "Duplicate operation link")
        ids.add(ident)
        if tag != group:
            group = tag
            nav.append(f"<strong>{escape(group)}</strong>")
        name = escape(op["summary"])
        if path.endswith("/artifact") and path != PURCHASE:
            name += " artifact"
        verb = method.upper()
        badge = f'<i class="{verb}">{verb}</i>'
        scope = op.get("x-qvet-scope")
        public += int(scope is None)
        auth = "Bearer · " + code(scope) if scope else "Public"
        nav.append(f'<a href="#{ident}">{badge}{name}</a>')
        index.append(
            f'<tr><td>{badge}</td><td><a href="#{ident}">{code(path)}</a></td><td>{auth}</td></tr>'
        )
        rows = []
        for param in op.get("parameters", []):
            req = "required" if param["required"] else "optional"
            rows.append(
                f"<tr><td>{code(str(param['name']))}</td><td>{escape(str(param['in']))}</td><td>{req}</td></tr>"
            )
        params = (
            "<h3>Parameters</h3><table><tr><th>Name</th><th>Location</th><th>Presence</th></tr>"
            + "".join(rows)
            + "</table>"
            if rows
            else ""
        )
        if "requestBody" in op:
            params += fold("Request body", op["requestBody"])
        responses = []
        for status, reply in sorted(op["responses"].items()):
            note = (
                NOTES.get(status, reply["description"])
                if path == PURCHASE
                else reply["description"]
            )
            headers = "<br>".join(code(h) for h in reply.get("headers", {}))
            formats = ", ".join(reply.get("content", {}))
            responses.append(
                f"<tr><td>{escape(status)}</td><td>{escape(note)}</td><td>{code(formats)}</td><td>{headers}</td></tr>"
            )
        details.append(f"""<article id="{ident}" tabindex="-1"><small>{escape(tag.upper())} / <a href="#overview">Overview</a></small>
<h2>{name}</h2><div class="route">{badge}{code(path)}</div>
<div class="facts"><b>Access</b> {auth} <b>Mode</b> Reference only</div>{params}
<h3>Responses</h3><table><tr><th>Status</th><th>Meaning</th><th>Media type</th><th>Headers</th></tr>{"".join(responses)}</table>
{fold("OpenAPI definition", op)}</article>""")
    metrics = {"operations": len(ids), "public": public, "protected": len(ids) - public}
    html = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>{title} | Reference</title><style>{CSS}</style></head>
<body><header><b>QVET</b> Developer reference <span>OpenAPI {escape(str(spec["openapi"]))} · Read only</span></header>
<main><nav aria-label="Operations">{"".join(nav)}</nav><section><div id="overview" tabindex="-1"><small>API VERSION {escape(info["version"])}</small><h1>{title}</h1>
<p>{len(ids)} operations · {metrics["protected"]} require bearer authentication · {public} public health checks</p>
<p>This reference describes the API. It sends no requests. Select a path for parameters, responses and headers.</p>
<table class="index"><tr><th>Method</th><th>Path</th><th>Access and scope</th></tr>{"".join(index)}</table></div>
{"".join(details)}{fold("Shared schemas and authentication", spec["components"])}<small>Contract SHA-256 {WIRE}</small></section></main></body></html>"""
    return html, metrics


def outputs(spec: dict[str, object]) -> dict[str, bytes]:
    html, metrics = render(spec)
    return {
        TITLE: html.encode(),
        "openapi.json": json.dumps(spec, indent=2, sort_keys=True).encode(),
        "openapi.sha256": (WIRE + "\n").encode(),
        "coverage.json": json.dumps(metrics, sort_keys=True).encode(),
    }


def verify_bundle(folder: Path) -> int:
    require(
        not folder.is_symlink() and {p.name for p in folder.iterdir()} == FILES,
        "Unexpected documentation file",
    )
    require(
        all(not p.is_symlink() and p.is_file() for p in folder.iterdir()),
        "Invalid documentation entry",
    )
    spec = json.loads((folder / "openapi.json").read_bytes())
    for name, value in outputs(spec).items():
        require(
            (folder / name).read_bytes() == value,
            "Reference mismatch or private output",
        )
    return sum(len(ops) for ops in spec["paths"].values())


def build(folder: Path, spec: dict[str, object]) -> None:
    data = outputs(spec)
    folder.mkdir(parents=True)
    for name, value in data.items():
        (folder / name).write_bytes(value)
    verify_bundle(folder)


def assets() -> dict[str, bytes]:
    npm = shutil.which("npm")
    if not npm:
        raise RuntimeError(
            "Install Node and npm for native Swagger UI, or use the offline HTML."
        )
    with TemporaryDirectory() as tmp:
        subprocess.run(
            [
                npm,
                "pack",
                "swagger-ui-dist@5.36.0",
                "--ignore-scripts",
                "--prefer-offline",
                "--registry=https://registry.npmjs.org",
                "--silent",
            ],
            cwd=tmp,
            check=True,
        )
        archive = Path(tmp) / "swagger-ui-dist-5.36.0.tgz"
        require(
            base64.b64encode(hashlib.sha512(archive.read_bytes()).digest()).decode()
            == INTEGRITY,
            "Swagger UI package mismatch",
        )
        files = {}
        with tarfile.open(archive) as tar:
            for name in ("swagger-ui-bundle.js", "swagger-ui.css"):
                member = tar.extractfile("package/" + name)
                if member is None:
                    raise ValueError("Missing Swagger UI asset")
                files[name] = member.read()
        return files


def serve(port: int, open_browser: bool) -> None:
    import uvicorn
    from fastapi import FastAPI, Response
    from fastapi.openapi.docs import get_swagger_ui_html
    from fastapi.responses import HTMLResponse

    data = contract()
    offline, _ = render(data)
    ui = assets()
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.get("/openapi.json")
    def schema() -> dict[str, object]:
        return data

    @app.get("/reference")
    def reference() -> HTMLResponse:
        return HTMLResponse(offline)

    @app.get("/ui.js")
    def javascript() -> Response:
        return Response(ui["swagger-ui-bundle.js"], media_type="text/javascript")

    @app.get("/ui.css")
    def style() -> Response:
        return Response(ui["swagger-ui.css"], media_type="text/css")

    @app.get("/docs")
    def docs() -> HTMLResponse:
        return get_swagger_ui_html(
            openapi_url="/openapi.json",
            title=cast(dict[str, str], data["info"])["title"],
            swagger_js_url="/ui.js",
            swagger_css_url="/ui.css",
            swagger_favicon_url="data:,",
            swagger_ui_parameters={
                "supportedSubmitMethods": [],
                "validatorUrl": None,
                "tryItOutEnabled": False,
            },
        )

    url = f"http://127.0.0.1:{port}/docs"
    config = uvicorn.Config(app, host="127.0.0.1", port=port, access_log=False)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", port))
        listener.listen()
        print(url, flush=True)
        if open_browser:
            webbrowser.open(url)
        uvicorn.Server(config).run(sockets=[listener])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    modes = p.add_subparsers(dest="action", required=True)
    generate = modes.add_parser("build")
    generate.add_argument("destination", type=Path)
    generate.add_argument("--contract", type=Path)
    modes.add_parser("verify").add_argument("destination", type=Path)
    preview = modes.add_parser("serve")
    preview.add_argument("--port", type=int, default=8765)
    preview.add_argument("--open", action="store_true")
    args = p.parse_args()
    if args.action == "serve":
        serve(args.port, args.open)
    else:
        if args.action == "build":
            build(
                args.destination,
                json.loads(args.contract.read_bytes()) if args.contract else contract(),
            )
        print("Verified operations", verify_bundle(args.destination))
