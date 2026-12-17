"""Verify a completed Phase 2 replay independently of the frozen manuscript comparison."""

import csv
import hashlib
import json
import sys
from pathlib import Path


def rows(path):
    with path.open(newline="") as f:
        yield from csv.DictReader(f)


def verify(root):
    reference = Path(__file__).resolve().parent / "ieee_access" / "reference"
    expected = {r["config"] for r in rows(reference / "verify.csv")}
    summary = json.loads((root / "summary.json").read_text())
    if not summary["design_pass"] or summary["configurations"] != len(expected):
        raise ValueError(summary)
    checks = {}
    for name, keys in [
        ("constraints", ("states_without_home", "capacity_errors", "eligibility_errors",
                         "bounds_errors", "demand_errors")),
        ("authorization", ("denied",)),
    ]:
        data = list(rows(root / (name + ".csv")))
        if len(data) != len(expected) or {r["config"] for r in data} != expected:
            raise ValueError(f"Incomplete {name} coverage")
        checks[name] = data
        for row in data:
            if any(int(row[k]) for k in keys) or row.get("rejected_actions"):
                raise ValueError(row)

    total = 0
    for row in checks["authorization"]:
        config = row["config"]
        count = 0
        seen = set()
        for action in rows(root / "runs" / config / "actions.csv"):
            kind = action["action_type"]
            if kind not in {"spawn", "resize", "terminate"}:
                if action["result_code"] != "LOGGED":
                    raise ValueError((config, action))
                continue
            key = action["tau"], action["container_id"]
            if key in seen or action["result_code"] != "OK":
                raise ValueError((config, action))
            seen.add(key)
            if action["reason"] != "seed":
                count += 1
        if count != int(row["checks"]):
            raise ValueError((config, "mutation and authorization counts differ", count, row))
        total += count

    fingerprints = Path(__file__).with_name("phase2.sha256")
    for line in fingerprints.read_text().splitlines():
        digest, name = line.split()
        if hashlib.sha256((root / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Phase 2 output differs in {name}")
    print(f"Verified {len(expected)} configurations and {total} authorized mutations.")
    print("All pinned Phase 2 result files match byte for byte.")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
