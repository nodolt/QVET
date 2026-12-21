"""Authenticated device replay after an independently pinned restore."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from qvet_autonomy.collection.spool import CaptureSpool, http_transport


def loopback(origin: str) -> str:
    url = urlsplit(origin)
    if (
        url.scheme != "http"
        or url.hostname != "127.0.0.1"
        or not url.port
        or url.username is not None
        or url.path not in ("", "/")
        or url.query
        or url.fragment
    ):
        raise ValueError("local HTTP only")
    return origin.rstrip("/")


@dataclass(frozen=True)
class Accounting:
    acknowledged: int
    covered: int
    replayed: int
    quarantined: int
    missing: int
    duplicates: int = 0

    def __post_init__(self) -> None:
        values = (
            self.covered,
            self.replayed,
            self.quarantined,
            self.missing,
            self.duplicates,
        )
        if min(values) < 0 or self.acknowledged != sum(values[:4]):
            raise ValueError("unbalanced acknowledgement inventory")


def replay(
    origin: str,
    token: str,
    path: Path,
    session: str,
    *,
    deleted: frozenset[str] = frozenset(),
) -> str:
    send = http_transport(loopback(origin), token)
    if session in deleted:
        return "quarantined"
    if not path.is_file():
        return "missing"
    try:
        with CaptureSpool(path, byte_limit=32 * 1024**2) as queue:
            queue.replay(session, send)
    except (ValueError, OSError):
        return "quarantined"
    return "accepted"
