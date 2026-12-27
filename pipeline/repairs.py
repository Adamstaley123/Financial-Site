"""Fill holes in SEC's facts feed before the figures are read.

Three kinds, all shown as such on the page:
  - figures copied by hand from a filing the feed leaves out (from_filings.json),
  - a year's revenue that the filing dated as if it covered only the last quarter,
  - revenue under an unusual tag or under none, where the rest of the income statement proves the total.
"""
from __future__ import annotations

import json
from pathlib import Path

from .facts import ANNUAL_FORMS, QUARTER_DAYS, Fact, Year, rows
from .metrics import COSTS, UNUSUAL_REVENUE, Metric

BY_HAND = json.loads(Path(__file__).with_name("from_filings.json").read_text())
COPIED = "copied from the filing"


def add_by_hand(raw: dict, ticker: str, submissions: list[dict]) -> None:
    """Add the hand-copied figures to `raw`, as if the feed had carried them."""
    for accession, tags in BY_HAND.get(ticker, {}).items():
        filed = next(day for s in submissions for number, day in zip(s["filings"]["recent"]["accessionNumber"],
                                                                     s["filings"]["recent"]["filingDate"]) if number == accession)
        for tag, figures in tags.items():
            unit = "USD/shares" if "PerShare" in tag else "shares" if "NumberOf" in tag else "USD"
            entries = raw["facts"]["us-gaap"].setdefault(tag, {"units": {}})["units"].setdefault(unit, [])
            for period, value in figures.items():
                start, _, end = period.rpartition("/")
                entries.append({**({"start": start} if start else {}), "end": end, "val": value, "accn": accession,
                                "fy": int(max(figures).rpartition("/")[2][:4]), "form": "10-K", "filed": filed, "how": COPIED})


def out_of_date(ticker: str, submissions: list[dict]) -> str | None:
    """A reminder once a company in from_filings.json has filed a newer 10-K than the ones copied."""
    copied = max((period[-10:] for tags in BY_HAND.get(ticker, {}).values() for figures in tags.values() for period in figures), default=None)
    filed = max((period for s in submissions for form, period in zip(s["filings"]["recent"]["form"], s["filings"]["recent"]["reportDate"])
                 if form == "10-K"), default="")
    return f"{ticker}: copy the figures for {filed} into from_filings.json" if copied and filed > copied else None


def redate_totals(raw: dict, revenue: Metric, years: list[Year]) -> None:
    """L3Harris dated its 2025 revenue as the last quarter's. More than the nine months before it, so it is the year's."""
    for year in years:
        found = [f for tag in revenue.tags for f in rows(raw, tag, "USD") if f.start]
        if any(f.period == (year.start, year.end) for f in found):
            continue
        so_far = [f.value for f in found if f.start == year.start and 250 <= f.days <= 290]
        for tag in revenue.tags if so_far else ():
            for entry in raw["facts"].get("us-gaap", {}).get(tag, {}).get("units", {}).get("USD", []):
                if entry["end"] == year.end and entry["form"] in ANNUAL_FORMS and entry.get("start", "") > year.start \
                        and Fact(entry["start"], entry["end"], 0, tag, "", "", "").days in QUARTER_DAYS \
                        and max(so_far) < entry["val"] < 2 * max(so_far):
                    entry.update(start=year.start, how="dates corrected")


def _sums(raw: dict, pairs) -> dict[tuple, list[tuple[float, str]]]:
    """Totals the income statement implies, per (filing, period)."""
    sums: dict[tuple, list] = {}
    for income, costs, how in pairs:
        incomes = {(f.filing, f.period): f for f in rows(raw, income, "USD") if f.form in ANNUAL_FORMS}
        for tag in costs:
            for fact in rows(raw, tag, "USD"):
                other = incomes.get((fact.filing, fact.period))
                if other and fact.value > 0:
                    sums.setdefault((fact.filing, fact.period), []).append((other.value + fact.value, how))
    return sums


def proven_revenue(raw: dict, tagged: dict[tuple, float], years: list[Year]) -> dict[str, Fact]:
    """Revenue for years without a revenue tag, by year end. `tagged` has the years that do have one."""
    every, result = _sums(raw, COSTS), {}
    solid = _sums(raw, [c for c in COSTS if c[2]])
    # A company whose tagged revenue does not equal these sums in other years means something else by them.
    fits = all(any(abs(total / tagged[period] - 1) < 0.02 for total, _ in totals)
               for (_, period), totals in solid.items() if tagged.get(period))
    odd = [f for tag in UNUSUAL_REVENUE for f in rows(raw, tag, "USD") if f.form in ANNUAL_FORMS and f.value > 0]
    for year in years:
        period = (year.start, year.end)
        if period in tagged:
            continue
        proven = [f for f in odd if f.period == period
                  and any(abs(total / f.value - 1) < 0.015 for total, _ in every.get((f.filing, period), []))]
        if proven:
            result[year.end] = max(proven, key=lambda f: f.filed)
            continue
        # Contango Ore's operating income is mostly its share of a joint venture's profit.
        shared = max((f.value for f in rows(raw, "IncomeLossFromEquityMethodInvestments", "USD") if f.period == period), default=0)
        worked_out = [(filing, *total) for (filing, p), totals in solid.items() if p == period and fits for total in totals[:1]]
        if worked_out:
            filing, value, how = max(worked_out)
            if value > 1e6 and shared < 0.2 * value:
                result[year.end] = Fact(*period, value, None, filing, "10-K", "", derived=how)
    return result
