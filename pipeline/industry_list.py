"""python3 -m pipeline.industry_list indname.xlsx

Rewrites industry_companies.csv from Aswath Damodaran's list of which companies are in each of his industries.
Run it after a build, each January when he has updated his figures. The list is at
https://pages.stern.nyu.edu/~adamodar/pc/datasets/indname.xlsx
"""
from __future__ import annotations

import csv
import json
import re
import sys
import zipfile
from xml.etree.ElementTree import iterparse

from . import config
from .industries import COMPANIES, TABLE

SHEET = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
US_EXCHANGE = re.compile(r"(Nasdaq\w*|NYSE\w*|BATS|OTC\w*):(.+)")
SPELLINGS = {"Heathcare Information and Technology": "Healthcare Information and Technology", "Furn/Home Furnishings": "Furniture/Home Furnishings",
             "Oilfield Svcs/Equip.": "Oilfield Services/Equipment", "Semiconductor Equip": "Semiconductor Equipment"}
# Allbirds sold shoes when the 2026 list was made. It has since changed its name and its business.
CHANGED_BUSINESS = {"BIRD"}


def read(path: str) -> dict[str, tuple[str, str]]:
    """US ticker -> (company name, industry), from the first sheet."""
    found = {}
    with zipfile.ZipFile(path) as book:
        words = []
        for _, node in iterparse(book.open("xl/sharedStrings.xml")):
            if node.tag == SHEET + "si":
                words.append("".join(t.text or "" for t in node.iter(SHEET + "t")))
                node.clear()
        for _, node in iterparse(book.open("xl/worksheets/sheet1.xml")):
            if node.tag != SHEET + "row":
                continue
            row = {re.sub(r"\d", "", cell.get("r")): words[int(cell.find(SHEET + "v").text)]
                   for cell in node if cell.get("t") == "s" and cell.find(SHEET + "v") is not None}
            node.clear()
            if match := US_EXCHANGE.fullmatch(row.get("B", "")):
                ticker, listed = match[2].replace(".", "-"), not match[1].startswith("OTC")
                if listed or ticker not in found:
                    name = row["C"].strip()
                    found[ticker] = (row["A"], SPELLINGS.get(name, name))
    return found


def _words(name: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]{3,}", name.lower())) - {"inc", "corp", "the", "corporation", "company", "ltd", "plc", "holdings", "group"}


def main(path: str) -> None:
    listed, rows, unused = read(path), [], []
    for file in (config.DIST / "data" / "companies").glob("*.json"):
        company = json.loads(file.read_text())
        ticker = company["ticker"]
        if "financing" not in company or ticker in CHANGED_BUSINESS:
            continue
        name, industry = listed.get(ticker) or next(
            (listed[t] for t in company["also"] if t in listed and _words(listed[t][0]) & _words(company["name"])), (None, None))
        if industry in TABLE:
            rows.append((int(company["cik"]), ticker, industry))
        elif industry:
            unused.append(f"{ticker} ({industry})")
    with COMPANIES.open("w", newline="") as file:
        csv.writer(file, lineterminator="\n").writerows([("cik", "ticker", "industry"), *sorted(rows, key=lambda r: r[1])])
    print(f"{len(rows)} companies matched. {len(unused)} are in groups this site does not use: {', '.join(sorted(unused))}")


if __name__ == "__main__":
    main(sys.argv[1])
