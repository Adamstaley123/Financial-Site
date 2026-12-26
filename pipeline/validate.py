"""Checks that must pass before a build may replace the live site."""
from __future__ import annotations

import datetime as dt
import os
import re

from . import config
from .metrics import REQUIRED

FORBIDDEN_KEYS = re.compile(r'"(price|close|marketCap|market_cap|pe|peRatio|priceEarnings)"\s*:', re.I)


def _age(day: str, today: dt.date) -> int:
    return (today - dt.date.fromisoformat(day)).days


def check_company(company: dict, today: dt.date) -> tuple[list[str], list[str]]:
    errors, warnings = [], []
    name = company["ticker"]
    periods, values = company["annual"]["periods"], company["annual"]["values"]
    if len(periods) < 5:
        return [f"{name}: only {len(periods)} fiscal years found"], []

    def number(metric, i):
        point = values.get(metric, [None] * len(periods))[i]
        return point["v"] if point else None

    ends = [dt.date.fromisoformat(p["end"]) for p in periods]
    for a, b, label in zip(ends, ends[1:], (p["label"] for p in periods[1:])):
        if not 350 <= (b - a).days <= 380:
            errors.append(f"{name}: a fiscal year is missing before {label}")
    if len({p["label"] for p in periods}) != len(periods):
        errors.append(f"{name}: two fiscal years share a label")
    # A 10-K is due 60 to 90 days after year end, so the newest year is at most ~15 months old.
    if _age(periods[-1]["end"], today) > 480:
        errors.append(f"{name}: newest fiscal year ended {periods[-1]['end']}")
    quarters = company["quarterly"]["periods"]
    if company["absent"]:
        warnings.append(f"{name}: SEC's facts feed lacks {len(company['absent'])} filed report(s)")
    elif not quarters or _age(quarters[-1]["end"], today) > 240:
        errors.append(f"{name}: newest quarter ended {quarters[-1]['end'] if quarters else 'never'}")

    for metric in REQUIRED[company["kind"]]:
        for i in range(len(periods)):
            if number(metric, i) is None:
                recent = i >= len(periods) - 3
                (errors if recent else warnings).append(f"{name}: no {metric} for {periods[i]['label']}")
    if company["chart"]["tradingview"] is None:
        warnings.append(f"{name}: no chart symbol")

    for i, period in enumerate(periods):
        label = f"{name} {period['label']}"
        mismatch = company["_checks"]["sheetMismatch"][i]
        if mismatch:
            errors.append(f"{label}: assets {mismatch[0]:,.0f} do not match liabilities and equity {mismatch[1]:,.0f}")
        revenue = number("revenue", i)
        if revenue is not None and revenue <= 0:
            errors.append(f"{label}: revenue is {revenue:,.0f}")
        if i and revenue and number("revenue", i - 1) and not 0.33 < revenue / number("revenue", i - 1) < 3:
            errors.append(f"{label}: revenue changed more than threefold")
        eps, shares = number("epsDiluted", i), number("dilutedShares", i)
        income = company["_checks"]["incomeToCommon"][i]
        if eps and shares and income and abs(eps * shares / income - 1) > 0.05:
            errors.append(f"{label}: EPS x shares is {eps * shares:,.0f}, net income is {income:,.0f}")
        # Net income / EPS implies a share count. A sudden jump means a split was missed.
        if i and eps and income and abs(eps) >= 0.3:
            eps_before, income_before = number("epsDiluted", i - 1), company["_checks"]["incomeToCommon"][i - 1]
            if eps_before and income_before and abs(eps_before) >= 0.3:
                jump = (income / eps) / (income_before / eps_before)
                if not 0.7 < jump < 1.43:
                    errors.append(f"{label}: implied share count changed {jump:.2f}x, so a split may be missing")
    for metric, problems in company["_checks"]["tagBreaks"].items():
        warnings += [f"{name} {metric}: {p}" for p in problems]
    return errors, warnings


def check_economy(econ: dict, today: dt.date) -> list[str]:
    errors = []
    curve = econ["yields"]["latest"]
    if _age(curve["date"], today) > 7:
        errors.append(f"Treasury yields stop at {curve['date']}")
    for maturity in ("3M", "2Y", "10Y", "30Y"):
        rate = curve["curve"][maturity]
        if rate is None or not -2 < rate < 25:
            errors.append(f"{maturity} Treasury yield is {rate}")
    debt = econ["debt"]["latest"]
    if _age(debt["date"], today) > 10:
        errors.append(f"National debt stops at {debt['date']}")
    if abs(debt["public"] + debt["intragovernmental"] - debt["total"]) > 1:
        errors.append("National debt parts do not add up to the total")
    if not 0.9 < debt["total"] / econ["debt"]["yearAgo"]["total"] < 1.25:
        errors.append("National debt moved implausibly in a year")
    cpi = econ["inflation"]["latest"]
    # CPI for a month arrives mid next month; allow one release to be a few weeks late.
    if _age(cpi["month"] + "-01", today) > 100:
        errors.append(f"CPI stops at {cpi['month']}")
    if cpi["all"] is None or not -5 < cpi["all"] < 25:
        errors.append(f"CPI annual change is {cpi['all']}")
    return errors


def check_files() -> list[str]:
    errors = []
    for page in ("index.html", "company.html", "compare.html", "economy.html"):
        if not (config.DIST / page).exists():
            errors.append(f"{page} is missing")
    email = os.environ.get("SEC_CONTACT_EMAIL", "").strip()
    for path in config.DIST.rglob("*"):
        if path.suffix not in {".json", ".html", ".js", ".css"}:
            continue
        text = path.read_text()
        if email and email in text:
            errors.append(f"{path.name} contains the SEC contact address")
        if path.suffix == ".json" and FORBIDDEN_KEYS.search(text):
            errors.append(f"{path.name} contains a price or valuation field")
    return errors


def validate(result: dict, today: dt.date | None = None) -> tuple[list[str], list[str]]:
    today = today or dt.date.today()
    errors, warnings = check_files() + check_economy(result["economy"], today), []
    for company in result["companies"]:
        found, notes = check_company(company, today)
        errors += found
        warnings += notes
    return errors, warnings
