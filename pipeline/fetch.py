"""Download raw source files into cache/. No interpretation happens here."""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import zipfile

from . import config
from .http import Client, FetchError, sec_client
from .universe import ANNUAL, listed

TICKERS = "https://www.sec.gov/files/company_tickers_exchange.json"
# SEC rebuilds these at about 3:00 a.m. New York time. Two downloads replace ten thousand requests.
FACTS_ZIP = "https://www.sec.gov/Archives/edgar/daily-index/xbrl/companyfacts.zip"
FILINGS_ZIP = "https://www.sec.gov/Archives/edgar/daily-index/bulkdata/submissions.zip"
COVER = "https://www.sec.gov/Archives/edgar/data/{cik}/{accession}/R1.htm"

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


def fetch_sec() -> None:
    client = sec_client()
    folder = config.CACHE / "sec"
    body = client.get(TICKERS)
    _save(folder / "company_tickers_exchange.json", body)
    companies = listed(json.loads(body))
    print(f"  {len(companies)} companies on US exchanges", flush=True)
    print("  downloading every company's figures (over 1 GB)", flush=True)
    client.download(FACTS_ZIP, folder / "companyfacts.zip")
    print("  downloading every company's filing list (over 1 GB)", flush=True)
    everyone = folder / "submissions-all.zip"
    client.download(FILINGS_ZIP, everyone)
    _keep_listed(everyone, folder / "submissions.zip", companies)
    everyone.unlink()
    _fetch_covers(client, folder, companies)


def _keep_listed(source, target, companies: list[dict]) -> None:
    """The full archive has a file for every filer ever, and its index alone takes seconds to open."""
    wanted = [f"CIK{cik:010d}.json" for c in companies for cik in [c["cik"], *c.get("former_ciks", [])]]
    partial = target.with_name(target.name + ".part")
    with zipfile.ZipFile(source) as old, zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as new:
        present = set(old.namelist())
        for name in wanted:
            if name in present:
                new.writestr(name, old.read(name))
    partial.replace(target)


def cover_exchange(page: str, ticker: str) -> str | None:
    """The exchange code a 10-K cover page gives for one ticker, such as NYSE or NYSEAMER."""
    cell = r"{}</a></td>\s*((?:<td[^>]*>.*?</td>\s*)+)"

    def column(name: str) -> list[str]:
        cells = re.findall(cell.format(name), page, re.S)
        texts = [[re.sub(r"<[^>]+>|&#160;|\s", "", c) for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)] for row in cells]
        return [next((t for t in row if t), "") for row in texts]

    exchanges = column("Security Exchange Name")
    plain = lambda s: re.sub(r"[^A-Z]", "", s.upper())
    for symbol, exchange in zip(column("Trading Symbol"), exchanges):
        if plain(symbol) == plain(ticker):
            return exchange or None
    return exchanges[0] if len(set(exchanges)) == 1 and exchanges[0] else None


def known_exchanges() -> dict[str, str | None]:
    known = {}
    for path in (config.EXCHANGES, config.CACHE / "sec" / "exchanges.json"):
        if path.exists():
            known.update(json.loads(path.read_text()))
    return known


def _fetch_covers(client: Client, folder, companies: list[dict]) -> None:
    known = known_exchanges()
    todo = []
    with zipfile.ZipFile(folder / "submissions.zip") as archive:
        present = set(archive.namelist())
        for company in companies:
            name = f"CIK{company['cik']:010d}.json"
            if company["exchange"] != "NYSE" or company["ticker"] in known or name not in present:
                continue
            recent = json.loads(archive.read(name))["filings"]["recent"]
            report = next((a for form, a in zip(recent["form"], recent["accessionNumber"]) if form in ANNUAL), None)
            if report:
                todo.append((company, report))
    print(f"  reading {len(todo)} cover pages", flush=True)
    for done, (company, report) in enumerate(todo, 1):
        try:
            page = client.get(COVER.format(cik=company["cik"], accession=report.replace("-", ""))).decode("utf-8", "replace")
            known[company["ticker"]] = cover_exchange(page, company["ticker"])
        except FetchError:
            known[company["ticker"]] = None      # older or unusual filings have no such page
        if done % 200 == 0:
            print(f"    {done}", flush=True)
            _save(folder / "exchanges.json", json.dumps(known, indent=0, sort_keys=True).encode())
    _save(folder / "exchanges.json", json.dumps(known, indent=0, sort_keys=True).encode())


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
