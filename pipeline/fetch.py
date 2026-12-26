"""Download raw source files into cache/. No interpretation happens here."""
from __future__ import annotations

import datetime as dt
import json
import os

from . import config
from .http import Client, sec_client

TREASURY = ("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
            "daily-treasury-rates.csv/{year}/all?type=daily_treasury_yield_curve"
            "&field_tdr_date_value={year}&page&_format=csv")
DEBT = ("https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v2/accounting/od/debt_to_penny"
        "?fields=record_date,tot_pub_debt_out_amt,debt_held_public_amt,intragov_hold_amt"
        "&filter=record_date:gte:{since}&sort=record_date&page%5Bsize%5D=10000")
BLS_V1 = "https://api.bls.gov/publicAPI/v1/timeseries/data/"
BLS_V2 = "https://api.bls.gov/publicAPI/v2/timeseries/data/"
CPI_SERIES = {"all": "CUUR0000SA0", "core": "CUUR0000SA0L1E", "allAdjusted": "CUSR0000SA0"}
YIELD_YEARS = 5


def _save(path, body: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".part")
    partial.write_bytes(body)
    partial.replace(path)


def ticker_table(raw: dict) -> dict[str, dict]:
    rows = (dict(zip(raw["fields"], row)) for row in raw["data"])
    return {row["ticker"]: row for row in rows}


def fetch_sec() -> None:
    client = sec_client()
    folder = config.CACHE / "sec"
    body = client.get("https://www.sec.gov/files/company_tickers_exchange.json")
    table = ticker_table(json.loads(body))
    _save(folder / "company_tickers_exchange.json", body)
    for company in config.COMPANIES:
        ticker = company["ticker"]
        if ticker not in table:
            raise SystemExit(f"{ticker} is not in SEC's ticker list")
        for number in [table[ticker]["cik"], *company.get("former_ciks", [])]:
            cik = f"CIK{number:010d}"
            _save(folder / "submissions" / f"{cik}.json",
                  client.get(f"https://data.sec.gov/submissions/{cik}.json"))
            _save(folder / "companyfacts" / f"{cik}.json",
                  client.get(f"https://data.sec.gov/api/xbrl/companyfacts/{cik}.json"))
        print(f"  {ticker} saved")


def fetch_economy(today: dt.date | None = None) -> None:
    today = today or dt.date.today()
    client = Client()
    folder = config.CACHE / "economy"
    for year in range(today.year - YIELD_YEARS, today.year + 1):
        _save(folder / f"yields-{year}.csv", client.get(TREASURY.format(year=year)))
    _save(folder / "debt.json", client.get(DEBT.format(since=f"{today.year - 20}-01-01")))

    # v1 needs no key but allows 25 queries a day per address. A free v2 key avoids
    # sharing that allowance with everyone else on the same GitHub runner address.
    # v1 also returns at most 10 years, so ask for 10 (9 years of annual change).
    payload = {"seriesid": list(CPI_SERIES.values()),
               "startyear": str(today.year - 9), "endyear": str(today.year)}
    key = os.environ.get("BLS_API_KEY", "").strip()
    if key:
        payload["registrationkey"] = key
    cpi = client.get_json(BLS_V2 if key else BLS_V1, payload)
    if cpi.get("status") != "REQUEST_SUCCEEDED":
        raise SystemExit(f"BLS refused the request: {cpi.get('message')}")
    cpi["retrieved"] = today.isoformat()
    _save(folder / "cpi.json", json.dumps(cpi).encode())
    print("  yields, debt and CPI saved")
