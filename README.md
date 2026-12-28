#Financial-Site

A static site showing what US companies reported to the SEC, with Treasury yields, inflation and
the national debt. Every company figure links to the filing it came from. "As Filed" is a working name.

**Before relying on a figure, read [Known issues](KNOWN_ISSUES.md):** what can be wrong, which companies are left out, and why.

## Run it locally

Python 3.10 or later, no packages to install. SEC requires a contact address in the User-Agent. The
script asks for it, or reads `SEC_CONTACT_EMAIL`. It is sent only to SEC and never written to disk.
The SEC step downloads about 3 GB and needs about 5 GB free while it runs.

```bash
python3 -m pipeline                 # fetch everything, build dist/, validate
python3 -m pipeline build           # rebuild from files already in cache/
python3 -m pipeline.issues          # rewrite the lists in known-issues/ from the last build
python3 -m unittest                 # tests, no network
python3 tests/check_10k.py          # compare the build with figures read from the 10-Ks
python3 -m http.server 8137 --directory dist
```

## How it fits together

| Part | Job |
|---|---|
| `pipeline/universe.py` | Which companies are covered, their names and sectors |
| `pipeline/fetch.py`, `http.py` | Download SEC's two bulk archives and other raw files to `cache/`, at most 5 SEC requests a second |
| `pipeline/build.py` | Build every company in parallel and write one JSON file each |
| `pipeline/metrics.py` | Which XBRL tags mean which line item |
| `pipeline/facts.py` | One value per period: latest filing, splits, fiscal years, fourth quarters |
| `pipeline/repairs.py`, `from_filings.json` | Fills holes in SEC's data feed, including figures copied by hand from filings |
| `pipeline/capital.py` | Debt, net debt, return on invested capital, reinvestment and the interest rate on debt |
| `pipeline/credit.py` | Estimated credit strength, and the share value from the 10-K cover |
| `pipeline/industries.py`, `industry_betas.csv`, `industry_companies.csv` | Which industry each company belongs to, and how risky that industry's shares have been |
| `pipeline/industry_list.py` | Rebuilds `industry_companies.csv` from a new copy of the list, once a year |
| `pipeline/economy.py` | Yields, debt and inflation |
| `pipeline/validate.py` | Checks that must pass before a build is published |
| `pipeline/issues.py`, `known-issues/` | Every known gap, company by company |
| `site/` | The pages. `assets/price-chart.js` is the only file that knows about TradingView, and `assets/cost.js` works out the cost of capital |

`cache/` and `dist/` are never committed.

## Which companies are covered

Every company on a US exchange that files 10-Ks and has stated a public float of at least $50 million
(`MIN_FLOAT` in `pipeline/config.py`) on one of its last three. Shells, funds, commodity trusts and foreign
companies that file 20-Fs are left out. This is meant to take in the companies found in the usual US
large- and small-cap indexes. Index member lists are not used: FTSE Russell and BlackRock limit theirs to
personal use and forbid automated downloads. Do not describe the coverage by an index's name.

After a build, `cache/report.txt` lists what was published, what was held back, and why.

- **The ten in `COMPANIES`** were checked by hand against their 10-Ks. Any problem with one stops the build.
- **For the rest**, a company with no usable recent figures is held back, figures that contradict each other
  are left blank with a note, and anything unusual is a warning. The build stops only if fewer than
  `MIN_COMPANIES` can be published or more than `MAX_HELD_SHARE` are held back.

To give a company the stricter treatment, add it to `COMPANIES`, compare its figures with its 10-K, and put
them in `tests/ten_k_figures.json`. If a well-known company has little or no history, it has probably changed
registrant: put its old CIK in `former_ciks`.

SEC's feed leaves out some companies' figures altogether, mostly where one 10-K covers two registrants or the total has a
private tag. `pipeline/from_filings.json` holds those, copied by hand from the income statement, balance sheet and cash
flow statement, by filing number, tag and period. **It needs a new entry each time one of these companies files a 10-K.**
`cache/report.txt` has a line starting "copy the figures" when one is due.

SEC calls NYSE American "NYSE", but TradingView files those stocks under AMEX. The 10-K cover page
usually says which, so `fetch-sec` reads it once per company. Copy `cache/sec/exchanges.json` to
`pipeline/exchanges.json` now and then so nightly runs only look up new ones. Some companies get their own cover page
wrong, so the page has a button to try the other exchange.

## Rules the data follows

- Only 10-K and 10-Q facts count. The newest filing wins, so restated years show restated figures.
- Per-share figures from before a split are adjusted. Splits are found from later restatements.
- Fourth quarters are the year less nine months. If one was restated without the other, they stay blank.
- A full year's figure comes only from annual reports. 10-Qs sometimes give a quarter's figure the year's dates.
- `Revenues` is not always the total. If another revenue figure in the same filing fits gross profit plus cost of
  sales, or operating income plus costs, that one is used. So is a contract total more than twice as large.
- Share counts and EPS given in the wrong units or with the wrong sign are corrected, but only if EPS times shares
  then equals net income (or, without EPS, if the count fits the filing's cover). The page says so. Otherwise they are blank.
- Dividends per share are compared with dividends paid, which catches one quarter's dividend given as the year's.
- Mortgage REITs and lenders without deposits show net interest income. Few report a single revenue figure.
- A bank's revenue is net interest income plus noninterest income. The revenue tag is used only if it agrees.
- Years before a gap or a change of year end are dropped if at least three remain after it. Otherwise they stay, provided
  the company reported the time between in shorter periods, and the page says what is missing. A year that a merger or
  bankruptcy split in two is never added up, because the two sides are on different accounting bases.
- Where the feed has no revenue, an unusual tag is accepted only if income plus costs equals it. Failing that, revenue
  is worked out from gross profit plus cost of sales, or operating income plus total costs. The page says so.
- A company whose newest 10-K is that of the blank-check shell it merged with is held back until it files its own.
- If a 10-K gives the year's figure the dates of the fourth quarter as well, that quarter is the year less nine months.
- Debt comes from one balance sheet at a time. Its lines are added up and compared with any total in the same filing. Where
  they disagree and nothing settles it, or the interest does not fit, debt is blank. Zero is shown only if the filing has no
  sign of borrowing. Floor-plan loans are left out, and leases count only where the company includes them in its debt.
- Net debt is debt less cash and securities listed as current. Long-term securities are not deducted.
- Return on invested capital is operating income after the tax rate the company paid (21% if that is unknown or freakish),
  divided by average equity plus net debt. Without operating income, income before tax plus net interest is used. It is blank
  where capital is under 5% of assets.
- Reinvestment is the growth in invested capital over five years as a share of profit after tax.
- Return without goodwill takes goodwill off invested capital. The three-year average is three years' profit over three years' capital.
- The interest rate on debt is the year's interest over average debt. Capitalised interest is added and finance-lease interest
  taken off where they are tagged. It is blank above 15%, where the interest and the debt do not belong together.
- Credit strength is this site's own estimate from interest cover over three years, debt / EBITDA, revenue and the worst fall in yearly profit. It is not a rating. The
  cut-offs are in `credit.py`.
- The cost of capital is worked out in the browser from assumptions the reader can change, and shown as a range. Shares are valued at
  the public float that the 10-K cover states, never at a stored price.
- There are two estimates of what shares cost. One starts from Treasury yields and the risk of the industry's shares. The other adds an extra
  return for owners to the rate on the company's own new debt, and more of it if profit has been unsteady.
- The starting risk (beta) in the first is the industry's average with debt taken out, put back for the company's own debt, then moved a third of the
  way to 1. It is never above 2, nor so low that shares cost less than new debt.
- None of this applies to banks, brokers, funds, insurers, or others that owe policyholders over 10% of their assets. `PARTIAL_DEBT` in `config.py` lists companies whose finance
  arm's debt is partly missing from the feed.
- Fourth-quarter EPS is never derived, because quarterly EPS does not add up to the annual figure.
- A figure we are unsure of is left blank, not estimated.
- Some 10-Ks never reach SEC's data feed. The company stays, with a notice naming the missing report.
- Prices, P/E and market value are not stored or shown. Validation fails if such a field appears.

## Publishing

Live at https://adamstaley123.github.io/Financial-Site/. `.github/workflows/nightly.yml` rebuilds it every
night at 04:37 New York time, after SEC rebuilds its archives, on pushes to `main`, and on demand.

It needs a **public** repository (free accounts can only use Pages with those), Pages set to deploy from
GitHub Actions, and the repository secret `SEC_CONTACT_EMAIL`. The secret `BLS_API_KEY` is optional: without
one, BLS allows 25 requests a day per address, and GitHub's runners share addresses.

If a build fails, nothing is deployed and the last version stays up. The workflow opens an issue, and
GitHub emails whoever last edited the schedule if their Actions notifications are on. If builds stop
altogether, the site itself says its figures are out of date after four days.

GitHub limits, checked 26 December 2026: published sites up to 1 GB; about 100 GB of traffic a month;
deployments time out after 10 minutes; standard runners are free for public repositories; Pages may not
be used mainly to run a business. Schedules in public repositories stop after 60 days without
activity, so the workflow opens an issue after 45 days without a commit.

## Sources and terms, checked 26 December 2026

- **SEC**: may be copied and redistributed; cite SEC. Do not use its seal, or "EDGAR" in a name.
- **Fiscal Data**: free to copy, adapt and redistribute, including commercially.
- **BLS**: cite the retrieval date and show the "cannot vouch" sentence in the footer. Do not present
  changed data as BLS's own, so inflation rates are labelled as calculated here.
- **Treasury yields**: home.treasury.gov has no explicit reuse statement that we could find. US government
  works are generally not under copyright. We credit Treasury.
- **Industry risk averages**: Aswath Damodaran, NYU Stern. His [usage rules](https://pages.stern.nyu.edu/~adamodar/New_Home_Page/datahistory.html#rules)
  say he wants the data widely used and does not require credit. We give it. Checked 28 December 2026. He updates his figures each January. Copy the
  new table into `industry_betas.csv`, run `python3 -m pipeline.industry_list indname.xlsx` on a new copy of his company list, and change `AS_OF` in
  `industries.py`. Update `PREMIUM` and `SPREAD` in `site/assets/cost.js` from his home page and bond spreads at the same time. The build warns once they are over a year old.
- **TradingView**: attribution must stay exactly as the widget draws it. No scraping or storing of prices.
