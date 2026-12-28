"""An estimate of how easily a company carries its debt, and what a reader needs to work out its cost of capital.

The levels are this site's own. They are not credit ratings and do not come from a rating agency.
"""
from __future__ import annotations

import statistics

LEVELS = {1: "Very weak", 2: "Weak", 3: "Fair", 4: "Strong", 5: "Very strong"}
# Four cut-offs each. A company scores one point, plus one for every cut-off it passes.
COVER = (1.5, 3.0, 6.0, 12.0)              # operating profit over interest, three years together
LEVERAGE = (5.0, 3.5, 2.25, 1.25)          # debt and finance leases over EBITDA; lower is better
SIZE = (300e6, 1.5e9, 7e9, 30e9)           # yearly revenue
FALL = (110, 70, 40, 20)                   # the worst fall in yearly profit from an earlier high, in percent; lower is better
WEIGHTS = {"cover": 0.28, "leverage": 0.32, "size": 0.20, "steadiness": 0.20}
# Regulated utilities, pipelines and landlords have steadier income, so lenders let them borrow more.
STEADY = ((4600, 4699), (4900, 4949), (6500, 6552), (6798, 6798))

BELIEVABLE = (1e7, 1e13)


def _points(value: float, limits: tuple, lower_is_better: bool = False) -> int:
    return 1 + sum(value <= x if lower_is_better else value >= x for x in limits)


def steady(sic: str | None) -> bool:
    return any(a <= int(sic or 0) <= b for a, b in STEADY)


def steadiness(worst: dict | None) -> int | None:
    """One to five. Rating agencies also mark down companies whose cash flow swings. None if the history is short."""
    if not worst:
        return None
    return 1 if worst["fall"] is None else _points(worst["fall"], FALL, True)


def _level(points: dict) -> int:
    return min(5, max(1, int(sum(points[k] * WEIGHTS[k] for k in points) / sum(WEIGHTS[k] for k in points) + 0.5)))


def strength(debt: float | None, cover: float | None, leverage: float | None, revenue: float | None, sic: str | None,
             worst: dict | None = None, earns: bool | None = None) -> dict | None:
    """`leverage` is None if EBITDA is unknown, and below zero if there was a loss even before depreciation."""
    even = steadiness(worst)
    if debt == 0:
        # What a first loan might be priced at: nothing owed yet, so only size, steadiness and whether it makes money tell.
        first = _level({"cover": 5, "leverage": 5, "size": _points(revenue, SIZE), **({"steadiness": even} if even else {})}) if revenue and earns is not None else None
        return {"level": 0, "label": "No debt", **({"firstLoan": first if earns else min(first, 2)} if first else {})}
    if debt is None or leverage is None or not revenue:
        return None
    ease = 1.5 if steady(sic) else 1.0
    if cover is not None and cover >= COVER[2] - 1 and leverage > 2 * LEVERAGE[0]:
        return None      # CarMax borrows to lend to its customers, and counts that interest as a cost of sales
    points = {"leverage": _points(leverage, tuple(x * ease for x in LEVERAGE), True) if leverage >= 0 else 1, "size": _points(revenue, SIZE)}
    if cover is not None:
        points["cover"] = _points(cover, tuple(x / ease for x in COVER))
    if even:
        points["steadiness"] = even
    level = _level(points)
    # Size and a good past do not pay the interest.
    if leverage < 0 or cover is not None and cover < 1:
        level = min(level, 2)
    return {"level": level, "label": LEVELS[level], "points": points, "steady": steady(sic),
            **({"cover": round(cover, 1)} if cover is not None else {}), "leverage": round(leverage, 1), "revenue": revenue}


def public_float(raw: dict, start: str, end: str, assets: float | None) -> dict | None:
    """The value of shares held by the public, from the cover of the newest 10-K, unless it looks like a slip in units."""
    entries = raw["facts"].get("dei", {}).get("EntityPublicFloat", {}).get("units", {}).get("USD", [])
    by_filing = {e["accn"]: e for e in entries if e["form"] in ("10-K", "10-K/A", "10-KT") and e["val"]}
    stated = sorted(by_filing.values(), key=lambda e: (e["filed"], e["accn"]))[-4:]
    if not stated or stated[-1]["filed"] < end:
        return None      # it belongs to an older report
    newest, usual = stated[-1], [e["val"] for e in stated[:-1] if BELIEVABLE[0] <= e["val"] <= BELIEVABLE[1]]
    if not BELIEVABLE[0] <= newest["val"] <= BELIEVABLE[1]:
        return None
    if assets and newest["val"] > 100 * max(assets, 1e8):
        return None      # Onto Innovation has stated billions as trillions for years
    if usual and not 1 / 20 < newest["val"] / statistics.median(usual) < 20:
        return None
    return {"value": newest["val"], "filing": newest["accn"], **({"at": newest["end"]} if start <= newest["end"] < end else {})}
