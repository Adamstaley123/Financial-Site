"""python3 -m pipeline [fetch-sec | fetch-economy | build]   (no argument runs all three)"""
from __future__ import annotations

import json
import sys

from . import config
from .build import build, report
from .fetch import fetch_economy, fetch_sec
from .http import FetchError
from .validate import validate


def build_and_validate() -> None:
    result = build()
    summary = report(result["companies"])
    (config.CACHE / "report.txt").write_text(summary)
    kept = [{k: r.get(k) for k in ("ticker", "name", "status", "reason", "warnings")} for r in result["companies"]]
    (config.CACHE / "results.json").write_text(json.dumps(kept))      # for issues.py
    print(summary.split("\n\n")[0])
    errors, warnings = validate(result)
    for warning in warnings:
        print(f"warning: {warning}")
    for error in errors:
        print(f"ERROR: {error}")
    if errors:
        raise SystemExit(f"{len(errors)} validation errors. Do not publish this build.")
    print("Build passed validation.")


STEPS = {"fetch-sec": fetch_sec, "fetch-economy": fetch_economy, "build": build_and_validate}


def main() -> None:
    chosen = sys.argv[1:] or list(STEPS)
    if unknown := [c for c in chosen if c not in STEPS]:
        raise SystemExit(f"Unknown step {unknown[0]}.\n{__doc__}")
    try:
        for step in chosen:
            print(step)
            STEPS[step]()
    except FetchError as error:
        raise SystemExit(f"ERROR: {error}") from None


if __name__ == "__main__":      # worker processes import this file too
    main()
