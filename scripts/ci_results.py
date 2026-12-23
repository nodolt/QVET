"""Job-local unittest counts and a fail-closed GitHub summary. No test output in summaries."""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
import unittest
from pathlib import Path

from scripts.release_checks import require, verify_api


def suite(job: str, path: Path, commit: str) -> None:
    loader = unittest.TestLoader()
    tests = (
        loader.discover("tests/autonomy", top_level_dir=".")
        if job == "contracts"
        else loader.discover("tests")
    )
    result = unittest.TextTestRunner(verbosity=2).run(tests)
    counts = {
        "tests": result.testsRun,
        "skips": len(result.skipped),
        "failures": len(result.failures)
        + len(result.errors)
        + len(result.unexpectedSuccesses),
        "expected_failures": len(result.expectedFailures),
    }
    path.write_text(json.dumps(dict(job=job, commit=commit, **counts)))
    require(result.wasSuccessful() and result.testsRun > 0, "Suite failed or empty")


def summary(job: str, commit: str, status: str, root: Path) -> str:
    require(re.fullmatch("[0-9a-f]{40}", commit) is not None, "Missing commit")
    require(
        job in {"release", "contracts", "host", "legacy", "protected"}, "Unknown job"
    )
    lines = [f"### QVET / {job}", f"Commit `{commit}` · {status}"]
    if status == "skipped":
        return "\n\n".join(lines + ["No checks ran."])
    require(status in {"success", "failure", "cancelled"}, "Unknown job status")
    if job in {"release", "contracts"}:
        data = json.loads((root / "suite.json").read_bytes())
        require(data["commit"] == commit and data["job"] == job, "Wrong job or commit")
        fields = [
            data[key] for key in ("tests", "skips", "failures", "expected_failures")
        ]
        require(all(type(n) is int and n >= 0 for n in fields), "Invalid counts")
        total, skips, failures, expected = fields
        passed = total - skips - failures - expected
        require(total > 0 and passed >= 0, "Inconsistent test counts")
        lines.append(
            f"Unittest · {passed} passed · {skips} skipped · {failures} failed · {expected} expected failures"
        )
        if failures and status == "success":
            raise ValueError("Failed tests in successful job")
    if job == "release":
        from scripts.api_reference import verify_bundle
        from scripts.release_gate import verify

        fixtures = root / "fixtures"
        verify(fixtures)
        cases = fixtures / "API-cases.csv"
        count = verify_api(cases)
        with cases.open(encoding="utf8", newline="") as f:
            operations = {(row["method"], row["path"]) for row in csv.DictReader(f)}
        docs = verify_bundle(root / "reference")
        require(docs == len(operations), "Documentation coverage mismatch")
        lines.append(
            f"API · {len(operations)} operations · {count} cases passed · {docs} operation references verified"
        )
    if job == "host":
        data = json.loads((root / "host.json").read_bytes())
        require(
            data["commit"] == commit
            and all(
                type(data[k]) is int and data[k] >= 0
                for k in ("passed", "failed", "ignored")
            ),
            "Invalid host results",
        )
        require(
            data["passed"] > 0 and (not data["failed"] or status == "failure"),
            "Failed or empty host run",
        )
        lines.append(
            "Rust · {passed} passed · {ignored} ignored · {failed} failed".format(
                **data
            )
        )
    if job == "legacy" and status == "success":
        from scripts.release_rehearsal import verify as verify_recovery

        local = Path(".tmp/recovery")
        verify_recovery(local)
        accounting = json.loads((local / "recovery/results.json").read_bytes())[
            "recovery_counts"
        ]
        purchases = json.loads((local / "purchase.json").read_bytes())["versions"]
        lines.append(
            f"Legacy validator · {int(accounting['acknowledged'])} publications · "
            f"{int(accounting['duplicates'])} duplicates · {len(purchases)} verified purchases"
        )
    if job == "protected" and status == "success":
        counts = json.loads((root / "svm.json").read_bytes())
        attempts, accepted, rejected, replays = (
            counts[k] for k in ("attempts", "accepted", "rejected", "replays_rejected")
        )
        require(
            all(
                type(n) is int and n >= 0
                for n in (attempts, accepted, rejected, replays)
            )
            and attempts == accepted + rejected == 1000
            and accepted == replays > 0,
            "Incomplete SVM execution",
        )
        lines.append(
            f"Protected validator · {attempts} SVM cases · {replays} repeat submissions rejected"
        )
    return "\n\n".join(
        lines + ["Internal checks only. Release approval remains separate."]
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("test", "report"))
    parser.add_argument(
        "job", choices=("contracts", "release", "host", "protected", "legacy")
    )
    args = parser.parse_args()
    commit = os.environ["GITHUB_SHA"]
    root = Path(os.environ["RUNNER_TEMP"])
    if args.action == "test":
        suite(args.job, root / "suite.json", commit)
        return
    status = os.environ["CHECK_STATUS"]
    with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf8") as output:
        try:
            print(summary(args.job, commit, status, root), file=output)
        except (ValueError, KeyError, OSError, TypeError):
            print(
                f"QVET / {args.job} · incomplete or inconsistent evidence. See the failed step.",
                file=output,
            )
            raise
    if status not in ("success", "skipped"):
        sys.exit(1)


if __name__ == "__main__":
    main()
