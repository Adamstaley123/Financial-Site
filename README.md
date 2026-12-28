#Financial-Site

A static site showing what US companies reported to the SEC, with Treasury yields, inflation and
the national debt. Every company figure links to the filing it came from. "As Filed" is a working name.

## Run it locally

Python 3.10 or later, no packages to install. SEC requires a contact address in the User-Agent. The
script asks for it, or reads `SEC_CONTACT_EMAIL`. It is sent only to SEC and never written to disk.
The SEC step downloads about 3 GB and needs about 5 GB free while it runs.

```bash
python3 -m pipeline                 # fetch everything, build dist/, validate
python3 -m pipeline build           # rebuild from files already in cache/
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
| `pipeline/economy.py` | Yields, debt and inflation |
| `pipeline/validate.py` | Checks that must pass before a build is published |
| `site/` | The pages. `assets/price-chart.js` is the only file that knows about TradingView |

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
- **TradingView**: attribution must stay exactly as the widget draws it. No scraping or storing of prices.
