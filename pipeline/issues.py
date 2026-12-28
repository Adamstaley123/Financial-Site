"""python3 -m pipeline.issues   lists every known gap in the last build, company by company.

Writes known-issues/companies.csv and known-issues/not-covered.csv. KNOWN_ISSUES.md explains them.
"""
from __future__ import annotations

import csv
import json
import re
from collections import Counter, defaultdict

from . import config

FOLDER = config.ROOT / "known-issues"
BY_DESIGN = {"bank": "a bank", "insurer": "an insurer", "lender": "a lender"}
WARNINGS = (      # pattern in cache/report.txt, issue
    (r"^\S+ (FY\d+): EPS x shares is", "Earnings per share do not match net income"),
    (r"^\S+ (FY\d+): implied share count changed", "Share count jumps"),
    (r"^\S+ (FY\d+): revenue changed more than threefold", "Revenue changed more than threefold"),
    (r"^\S+ (FY\d+): revenue is ", "Revenue is zero or negative"),
    (r"^\S+: a fiscal year is missing before (FY\d+)", "Gap between fiscal years"),
)
MEANING_CHANGED = r"^\S+ (\w+): (FY\d+): \S+="
DERIVED = {"units corrected": "Units corrected", "cover units corrected": "Units corrected", "sign corrected": "Sign corrected",
           "dates corrected": "Dates corrected", "copied from the filing": "Copied by hand from the filing"}


def _spans(labels: list[str]) -> str:
    """['FY2019', 'FY2020', 'FY2021', 'FY2024'] -> 'FY2019-FY2021, FY2024'"""
    years = sorted({int(label[2:]) for label in labels})
    runs: list[list[int]] = []
    for year in years:
        if runs and year == runs[-1][-1] + 1:
            runs[-1].append(year)
        else:
            runs.append([year])
    return ", ".join(f"FY{r[0]}" if len(r) == 1 else f"FY{r[0]}-FY{r[-1]}" for r in runs)


def _why_no_return(values: dict) -> str:
    last = lambda metric, i=-1: (values.get(metric) or [None])[i] if len(values.get(metric) or []) >= -i else None
    capital, assets = last("investedCapital"), last("assets")
    if not last("totalDebt"):
        return "Debt is blank"
    if not last("netDebt"):
        return "Cash or short-term securities are unclear"
    if not capital:
        return "Equity is missing"
    if not last("investedCapital", -2):
        return "No capital figure for the year before"
    small = lambda c, a: c and a and c["v"] <= 0.06 * a["v"]
    if small(capital, assets) or small(last("investedCapital", -2), last("assets", -2)):
        return "Capital is negative or under 5% of assets"
    return "Operating profit is not tagged"


def company_issues(company: dict, warnings: list[str]) -> list[tuple[str, str, str]]:
    """(issue, years, detail) for one published company."""
    labels = [p["label"] for p in company["annual"]["periods"]]
    values, newest, found = company["annual"]["values"], labels[-1], []
    add = lambda issue, years, detail: found.append((issue, _spans(years) if years else "", detail))
    if notice := company.get("notice"):
        add("Newest period is not a full year", [], notice)
    if company["absent"]:
        add("Report missing from SEC's data feed", [], "; ".join(f"{f['form']} for {f['period']}" for f in company["absent"]))
    if len(labels) < 5:
        add("Short history", labels, f"Only {len(labels)} full fiscal year{'s' * (len(labels) > 1)} available")
    if not company["chart"]["tradingview"]:
        add("No price chart", [], "")
    for metric in ("revenue", "assets", "liabilities", "equity"):
        if gone := [l for l, p in zip(labels, values.get(metric, [])) if p is None]:
            lender = metric == "revenue" and company["kind"] == "lender"
            add(f"{metric.capitalize()} blank", gone, "Shows net interest income instead" if lender else "Includes the newest year" if newest in gone else "")
    derived = defaultdict(set)
    for metric, points in values.items():
        for label, point in zip(labels, points):
            how = (point or {}).get("derived", "")
            issue = DERIVED.get(how) or ("Revenue worked out" if metric == "revenue" and " plus " in how and company["kind"] != "bank" else None)
            if issue:
                derived[issue].add((label, company["metrics"][metric]["label"]))
    for issue, where in derived.items():
        add(issue, [label for label, _ in where], ", ".join(sorted({m for _, m in where})))
    for note in company["notes"]:
        if note in config.NOTES.get(company["ticker"], []):
            add("Special case", [], note)
        elif "are blank because" in note:
            add("Contradictory figures left blank", re.findall(r"FY\d{4}", note), note.split(" for FY")[0])
        elif "on finance leases" in note:
            add("Large finance leases outside debt", [newest], note.split(" on finance")[0].removeprefix("It also owes "))
        elif "share count drops" in note:
            add("Share count drops sharply", re.findall(r"FY\d{4}", note)[:1], "")
        elif "do not add up" in note:
            add("Quarters do not add up to the year", re.findall(r"FY\d{4}", note)[:1], "")
        else:
            add("Months missing between years", [], note)
    if "totalDebt" not in values:
        kind = BY_DESIGN.get(company["kind"])
        why = f"It is {kind}" if kind else "SEC's data leaves out part of its finance arm's debt" if company["ticker"] in config.PARTIAL_DEBT \
            else "Broker, fund or other financial company, or owes a lot to policyholders"
        add("Debt and return on capital not calculated", [], why)
    else:
        if values["totalDebt"][-1] is None:
            add("Debt blank", [newest], "")
        if values["returnOnCapital"][-1] is None:
            add("Return on invested capital blank", [newest], _why_no_return(values))
        if values["totalDebt"][-1] and values["totalDebt"][-1]["v"]:
            if values["rateOnDebt"][-1] is None:
                add("Interest rate on debt blank", [newest], "" if values["interestExpense"][-1] else "Interest is not reported on its own")
            if not company["financing"]["strength"]:
                add("Credit strength not estimated", [newest], "")
        if values["totalDebt"][-1] and not company["financing"]["publicFloat"]:
            add("No usable share value", [newest], "The cost of capital needs one typed in")
    for pattern, issue in WARNINGS:
        if years := [m[1] for w in warnings if (m := re.match(pattern, w))]:
            add(issue, years, "")
    changed = [m for w in warnings if (m := re.match(MEANING_CHANGED, w)) and m[1] in company["metrics"]]
    if changed:
        add("Line item changes meaning", [m[2] for m in changed], ", ".join(sorted({company["metrics"][m[1]]["label"] for m in changed})))
    return found


def _write(name: str, header: tuple, rows: list) -> None:
    FOLDER.mkdir(exist_ok=True)
    with (FOLDER / name).open("w", newline="") as file:
        csv.writer(file, lineterminator="\n").writerows([header, *rows])


def main() -> None:
    results = json.loads((config.CACHE / "results.json").read_text())
    rows, count = [], Counter()
    for result in results:
        if result["status"] != "published":
            continue
        company = json.loads((config.DIST / "data" / "companies" / f"{result['ticker']}.json").read_text())
        found = company_issues(company, result["warnings"])
        count.update({issue for issue, _, _ in found})
        rows += [(company["ticker"], company["name"], *issue) for issue in found]
    _write("companies.csv", ("Ticker", "Company", "Issue", "Years", "Detail"), rows)
    left_out = [(r["ticker"], r["name"], "Held back" if r["status"] == "held" else "Not covered", r["reason"])
                for r in results if r["status"] != "published"]
    _write("not-covered.csv", ("Ticker", "Company", "Status", "Reason"), left_out)
    print(f"{len(rows)} issues at {len({r[0] for r in rows})} companies, {len(left_out)} companies left out")
    for issue, companies in count.most_common():
        print(f"{companies:6} {issue}")


if __name__ == "__main__":
    main()
