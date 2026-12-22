"""Disposable observer. Stop after finality and before the next protected generation."""

from __future__ import annotations

import json
import os
import sys
import time
from http.client import HTTPConnection
from pathlib import Path


def main() -> None:
    request = json.load(sys.stdin)
    start = float(request["start"])
    journal = Path(os.environ["QVET_PILOT_RUN"]) / "finality.jsonl"
    while time.monotonic() - start < 65:
        connection = HTTPConnection("127.0.0.1", 8899, timeout=2)
        state = "unknown"
        slot = None
        try:
            connection.request(
                "POST",
                "/",
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "method": "getSignatureStatuses",
                        "params": [
                            [request["signature"]],
                            {"searchTransactionHistory": True},
                        ],
                        "id": 1,
                    }
                ),
                {"Content-Type": "application/json"},
            )
            item = json.loads(connection.getresponse().read())["result"]["value"][0]
            if item:
                state = item["confirmationStatus"] if item["err"] is None else "failed"
                slot = item["slot"]
        except (OSError, ValueError, KeyError, TypeError, IndexError):
            state = "rpc_unavailable"
        finally:
            connection.close()
        with journal.open("a", encoding="utf8") as stream:
            print(
                json.dumps(
                    {
                        "version": request["version"],
                        "elapsed": time.monotonic() - start,
                        "slot": slot,
                        "status": state,
                    }
                ),
                file=stream,
                flush=True,
            )
        if state == "failed":
            raise RuntimeError("ledger failure")
        if state == "finalized":
            if request["version"] == 2:
                os._exit(73)
            return
        time.sleep(0.5)
    raise TimeoutError("unknown finality at deadline")


if __name__ == "__main__":
    main()
