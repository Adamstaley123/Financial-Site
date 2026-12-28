"""Which industry each company belongs to, and how risky that industry's shares have been next to the market.

Both come from Aswath Damodaran (NYU Stern), who offers them for anyone to use and updates them each January.
industry_betas.csv is https://pages.stern.nyu.edu/~adamodar/New_Home_Page/datafile/Betas.html without banks, lenders, brokers, funds,
most insurers, and groups of fewer than five companies. industry_companies.csv says which of his groups a company is in,
and is made by industry_list.py. Companies he does not list, or has in a group left out here, are matched by the rules below.
"""
from __future__ import annotations

import csv
import datetime as dt
from pathlib import Path

AS_OF = "2026-01"      # change this with the tables
COMPANIES = Path(__file__).with_name("industry_companies.csv")

BY_CODE = {
    "Advertising": "7310 7311 7331",
    "Aerospace/Defense": "3480 3720 3721 3724 3728 3760 3812 8744",
    "Air Transport": "4512 4522",
    "Apparel": "2200-2269 2300-2399 3100 3873",
    "Auto & Truck": "3711",
    "Auto Parts": "3011 3714",
    "Beverage (Alcoholic)": "2082 5180",
    "Beverage (Soft)": "2080 2086",
    "Broadcasting": "4832 4833",
    "Building Materials": "2400-2430 3060 3086 3290 3430-3433 3442 3585 3822",
    "Business & Consumer Services": "7200 7320 7340-7363 7380-7389 8111 8700 8734-8742",
    "Cable TV": "4841",
    "Chemical (Basic)": "2820 2821 2860",
    "Chemical (Specialty)": "2800 2810 2851 2870 2890 2891 2990",
    "Coal & Related Energy": "1220 1221",
    "Computer Services": "5045 5065 7373",
    "Computers/Peripherals": "3570-3572 3577",
    "Construction Supplies": "1400 3531 3211 3231-3272 3440 3743",
    "Drugs (Biotechnology)": "2834 2836 8731",
    "Drugs (Pharmaceutical)": "2833",
    "Education": "8200 8351",
    "Electrical Equipment": "3443 3600-3621 3640 3690",
    "Electronics (Consumer & Office)": "3651 3861",
    "Electronics (General)": "3357 3670-3673 3677-3679 3823 3824 3827 3829",
    "Engineering/Construction": "1540-1731 8711",
    "Entertainment": "7812-7841 7900 7990",
    "Environmental & Waste Services": "4953 4955",
    "Farming/Agriculture": "0100-0700 2070 3523 3524 5150",
    "Food Processing": "2000-2060 2090",
    "Food Wholesalers": "5140 5141",
    "Furniture/Home Furnishings": "2273 2510 2511 3630 3634",
    "Healthcare Information and Technology": "3826 8011",
    "Healthcare Products": "2835 3821 3841-3851",
    "Healthcare Support Services": "5047 5122 8000 8071 8082 8090",
    "Homebuilding": "1520 1531 2451",
    "Hospitals/Healthcare Facilities": "8050-8062 8093",
    "Hotel/Gaming": "7000 7011 7948",
    "Household Products": "2670 2673 2840-2844",
    "Insurance (General)": "6411",
    "Machinery": "3050 3080 3089 3360 3390 3420 3460-3470 3490-3510 3530 3537-3550 3560-3569 3580 3590 3713 3715 3990",
    "Metals & Mining": "1000 1090 3330-3350",
    "Office Equipment & Services": "2520-2531 3578 3579",
    "Oil/Gas (Production and Exploration)": "1311 1381 6792",
    "Oil/Gas Distribution": "4610 4922 5171 5172",
    "Oilfield Services/Equipment": "1389 2911 3533",
    "Packaging & Container": "2650 3221 3411 3412",
    "Paper/Forest Products": "2611-2631",
    "Power": "4900 4911 4923 4924",
    "Precious Metals": "1040 6795",
    "Publishing & Newspapers": "2711-2741 2750-2780 4822",
    "R.E.I.T.": "6510-6519 6798",
    "Real Estate (Development)": "6552",
    "Real Estate (Operations & Services)": "6500 6531",
    "Recreation": "3716 3730 3751 3790 3942-3949 7997",
    "Restaurant/Dining": "5810 5812",
    "Retail (Automotive)": "5500 5531",
    "Retail (Building Supply)": "5211",
    "Retail (Distributors)": "5000-5040 5050-5063 5070-5099 5130 5160 5190",
    "Retail (General)": "5311 5331",
    "Retail (Grocery and Food)": "5400-5412",
    "Retail (Special Lines)": "5200 5600-5734 5900-5990",
    "Semiconductor": "3674",
    "Semiconductor Equipment": "3559 3825",
    "Shipbuilding & Marine": "4400 4412",
    "Shoe": "3021 3140",
    "Software (Entertainment)": "7370",
    "Software (System & Application)": "6794 7371 7372 7374",
    "Steel": "3310-3317",
    "Telecom (Wireless)": "4812",
    "Telecom. Equipment": "3576 3661-3669",
    "Telecom. Services": "4813 4899",
    "Tobacco": "2100 2111",
    "Transportation": "4210 4513 4700 4731 7500 7510",
    "Trucking": "4011 4213",
    "Utility (General)": "4931 4932",
    "Utility (Water)": "4941",
}
# Companies not in industry_companies.csv whose SEC code points to the wrong business, or covers several kinds.
BY_TICKER = {
    "Entertainment": "FWONA",
    "Food Processing": "DMC",
    "Green & Renewable Energy": "CWEN HASI",
    "Information Services": "FDS MCO MSCI SPGI",
    "Metals & Mining": "UUUU",
    "Oil/Gas (Production and Exploration)": "CVX XOM",
    "Oil/Gas Distribution": "CQP MMLP SGU SPH SUN",
    "R.E.I.T.": "AHRT OPI",
    "Retail (Distributors)": "SUNB",
    "Software (System & Application)": "JKHY",
}


def _read() -> dict[str, dict]:
    with Path(__file__).with_name("industry_betas.csv").open(newline="") as file:
        return {row["industry"]: {"name": row["industry"], "companies": int(row["companies"]), "beta": float(row["business_beta"]),
                                  "debtToEquity": float(row["debt_to_equity"]), "at": AS_OF} for row in csv.DictReader(file)}


TABLE = _read()
_CODES = [(int(low), int(high or low), name) for name, codes in BY_CODE.items() for code in codes.split() for low, _, high in [code.partition("-")]]
_TICKERS = {ticker: name for name, tickers in BY_TICKER.items() for ticker in tickers.split()}


def _listed() -> dict[int, str]:
    if not COMPANIES.exists():
        return {}
    with COMPANIES.open(newline="") as file:
        return {int(row["cik"]): row["industry"] for row in csv.DictReader(file)}


_LISTED = _listed()


def industry(cik: int, ticker: str, sic: str | None) -> dict | None:
    """`beta` is for the business alone, as if its companies had no debt and no spare cash. `chosenHere` if he does not place the company."""
    if cik in _LISTED:
        return TABLE[_LISTED[cik]]
    name = _TICKERS.get(ticker) or next((n for low, high, n in _CODES if low <= int(sic or 0) <= high), None)
    return {**TABLE[name], "chosenHere": True} if name else None


def out_of_date(today: dt.date) -> bool:
    """He updates the table in the first weeks of January, so by February there should be a new one."""
    return (today - dt.date.fromisoformat(f"{AS_OF}-01")).days > 396
