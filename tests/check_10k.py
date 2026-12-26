"""Compare the built site data with figures read by hand from the 10-K documents.

Run after a build:  python3 tests/check_10k.py
Not part of the nightly checks: a company may legitimately restate these years later.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PER_SHARE = {"epsDiluted", "dividendPerShare"}


def main() -> int:
    expected = json.loads((ROOT / "tests" / "ten_k_figures.json").read_text())["companies"]
    checked = wrong = 0
    for ticker, company in expected.items():
        built = json.loads((ROOT / "dist" / "data" / "companies" / f"{ticker}.json").read_text())
        position = {p["label"]: i for i, p in enumerate(built["annual"]["periods"])}
        misses = 0
        for year, figures in company["years"].items():
            for metric, want in figures.items():
                point = built["annual"]["values"][metric][position[year]]
                got = None if point is None else point["v"] if metric in PER_SHARE else point["v"] / 1e6
                checked += 1
                if got is None or abs(got - want) > 1e-6:
                    misses += 1
                    print(f"{ticker} {year} {metric}: 10-K {want}, site {got}")
        wrong += misses
        print(f"{ticker}: {sum(map(len, company['years'].values()))} figures, {misses} different")
    print(f"{checked} checked, {wrong} different")
    return 1 if wrong else 0


sys.exit(main())
