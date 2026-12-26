"""Shape Treasury, Fiscal Data and BLS downloads for the site."""
from __future__ import annotations

import csv
import datetime as dt
import json
from pathlib import Path

from .fetch import CPI_SERIES

MATURITIES = {"1 Mo": "1M", "3 Mo": "3M", "6 Mo": "6M", "1 Yr": "1Y", "2 Yr": "2Y", "3 Yr": "3Y",
              "5 Yr": "5Y", "7 Yr": "7Y", "10 Yr": "10Y", "20 Yr": "20Y", "30 Yr": "30Y"}
HISTORY = ("3M", "2Y", "10Y", "30Y")


def _number(text: str | None) -> float | None:
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def yields(folder: Path) -> dict:
    days = {}
    for path in sorted(folder.glob("yields-*.csv")):
        with path.open(newline="", encoding="utf-8-sig") as handle:
            for row in csv.DictReader(handle):
                day = dt.datetime.strptime(row["Date"], "%m/%d/%Y").date().isoformat()
                days[day] = {short: _number(row.get(long)) for long, short in MATURITIES.items()}
    ordered = sorted(days)
    latest = ordered[-1]
    target = (dt.date.fromisoformat(latest) - dt.timedelta(days=365)).isoformat()
    year_ago = max(day for day in ordered if day <= target)
    return {
        "latest": {"date": latest, "curve": days[latest]},
        "previous": {"date": ordered[-2], "curve": days[ordered[-2]]},
        "yearAgo": {"date": year_ago, "curve": days[year_ago]},
        "history": {"dates": ordered, **{m: [days[d][m] for d in ordered] for m in HISTORY}},
    }


def debt(folder: Path) -> dict:
    records = json.loads((folder / "debt.json").read_text())["data"]
    month_end = {}
    for record in records:       # sorted by date, so the last one in each month stays
        month_end[record["record_date"][:7]] = record

    def shape(record):
        return {"date": record["record_date"], "total": float(record["tot_pub_debt_out_amt"]),
                "public": _number(record["debt_held_public_amt"]),
                "intragovernmental": _number(record["intragov_hold_amt"])}

    months = [shape(month_end[m]) for m in sorted(month_end)]
    latest = months[-1]
    target = (dt.date.fromisoformat(latest["date"]) - dt.timedelta(days=365)).isoformat()
    year_ago = shape([r for r in records if r["record_date"] <= target][-1])
    return {"latest": latest, "yearAgo": year_ago,
            "history": {"dates": [m["date"] for m in months], "total": [m["total"] for m in months]}}


def inflation(folder: Path) -> dict:
    raw = json.loads((folder / "cpi.json").read_text())
    by_id = {s["seriesID"]: s["data"] for s in raw["Results"]["series"]}
    index, notes = {}, {}
    for name, series_id in CPI_SERIES.items():
        index[name] = {}
        for entry in by_id[series_id]:
            if not "M01" <= entry["period"] <= "M12":
                continue
            month = f"{entry['year']}-{entry['period'][1:]}"
            index[name][month] = _number(entry["value"])
            if index[name][month] is None:
                notes[month] = " ".join(f["text"] for f in entry["footnotes"] if f.get("text"))
    first, last = min(index["all"]), max(index["all"])
    months, cursor = [], first
    while cursor <= last:
        months.append(cursor)
        year, month = map(int, cursor.split("-"))
        cursor = f"{year + month // 12}-{month % 12 + 1:02d}"

    def change(name: str, month: str, back: int) -> float | None:
        position = months.index(month) - back
        if position < 0:
            return None
        now, then = index[name].get(month), index[name].get(months[position])
        return round((now / then - 1) * 100, 1) if now and then else None

    shown = months[12:]
    history = {"dates": shown, "all": [change("all", m, 12) for m in shown],
               "core": [change("core", m, 12) for m in shown]}
    latest = max(m for m in shown if index["all"].get(m))
    return {
        "latest": {"month": latest, "all": change("all", latest, 12), "core": change("core", latest, 12),
                   "monthly": change("allAdjusted", latest, 1), "index": index["all"][latest]},
        "history": history, "missing": notes, "retrieved": raw["retrieved"],
    }


def build(folder: Path) -> dict:
    return {"yields": yields(folder), "debt": debt(folder), "inflation": inflation(folder)}
