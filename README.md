# As Filed

A static site showing what US companies reported to the SEC, with Treasury yields, inflation and
the national debt. Every company figure links to the filing it came from. "As Filed" is a working name.

## Run it locally

Python 3.10 or later, no packages to install. SEC requires a contact address in the User-Agent,
so set `SEC_CONTACT_EMAIL` in your shell first. It is sent only to SEC and never written to disk.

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
| `pipeline/fetch.py`, `http.py` | Download raw files to `cache/`, at most 5 SEC requests a second |
| `pipeline/metrics.py` | Which XBRL tags mean which line item |
| `pipeline/facts.py` | One value per period: latest filing, splits, fiscal years, fourth quarters |
| `pipeline/economy.py` | Yields, debt and inflation |
| `pipeline/validate.py` | Checks that must pass before a build is published |
| `site/` | The pages. `assets/price-chart.js` is the only file that knows about TradingView |

`cache/` and `dist/` are never committed.

## Add a company

Add its SEC ticker to `COMPANIES` in `pipeline/config.py` and run the pipeline. Then read the
warnings, compare a few figures with its 10-K, add them to `tests/ten_k_figures.json`, and check its
price chart with `tests/widgets.html`. If validation says there are no fiscal years, the company has
probably changed registrant: put its old CIK in `former_ciks`.

## Rules the data follows

- Only 10-K and 10-Q facts count. The newest filing wins, so restated years show restated figures.
- Per-share figures from before a split are adjusted. Splits are found from later restatements.
- Fourth quarters are the year less nine months. If one was restated without the other, they stay blank.
- Fourth-quarter EPS is never derived, because quarterly EPS does not add up to the annual figure.
- A figure we are unsure of is left blank, not estimated.
- Prices, P/E and market value are not stored or shown. Validation fails if such a field appears.

## Publishing

Live at https://adamstaley123.github.io/Financial-Site/. `.github/workflows/nightly.yml` rebuilds it every
night at 03:23 New York time, on pushes to `main`, and on demand.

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
