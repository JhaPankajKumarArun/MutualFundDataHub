# MutualFundDataHub
Mutual fund data hub

## Monthly fund data

The daily refresh checks AMFI's directory and the configured AMC websites for new factsheets. It keeps earlier snapshots and reports missing AMCs and stale reporting periods in GitHub Actions. Dates indicate the underlying reporting period. PDF extraction requires Poppler and the packages in requirements.txt.

AMFI expense disclosures are collected separately for the preceding month end. A throttled run retains existing disclosures and gives missing AMCs priority on the next run. Some introductory direct TER records came from the public AMFI snapshots in PortfolioManagement commit 808667e. Those records carry the original observation date and source. The production refresh has no dependency on the portfolio repository.

### Published files

* `api/v1/funds/{amfiCode}.json` returns one fund. Check the AMFI code and ISIN before using the data. A record with only expenses has a null latestReportingDate and latest, and empty snapshots. Read expenseHistory separately by observation date.
* `api/v1/index.json` lists factsheets. `api/v1/expenses-index.json` lists expense disclosures. `api/v1/amcs.json` reports the union of available codes for each AMC.
* `api/v1/coverage.json` shows discovery failures, missing and stale AMCs, and scheme-level coverage. A single scheme may have multiple AMFI codes. The AMFI universe includes inactive codes.
* `api/v1/fund-intelligence.json` retains the full factsheet catalog for earlier clients.

Run `python -m unittest discover -s scripts` and `python -m unittest discover -s tests` before building with `python scripts/build_api.py`. For an online refresh run `python scripts/refresh_amc_factsheets.py` and `python scripts/amfi_expenses.py` first.

### JavaScript and document feeds

The scheduled job uses headless Chromium for Axis, Bandhan, ITI, JM Financial, Mahindra Manulife, Navi, NJ, Tata, Taurus and Trust. This step runs before the normal refresh. Individual failures produce workflow warnings while other sources continue. The catalog keeps earlier observations when new documents cannot be verified.

For a local refresh with the same sources, install the Python requirements and Poppler, then run the following in Bash.

```bash
python -m pip install playwright
python -m playwright install chromium
export AMC_DOWNLOAD_DIR="$(mktemp -d)"
python scripts/factsheet_browser.py "$AMC_DOWNLOAD_DIR"
python scripts/refresh_amc_factsheets.py
python scripts/amfi_expenses.py
python scripts/build_api.py
```

The temporary directory holds public downloads and a manifest. Use a new directory for each run. Check `gaps.missingAMCs` and `gaps.staleAMCs` in coverage.json separately. Discovery confirms a link was found. Only validated records count toward factsheet coverage.

The AMC factsheet workflow checks official sources every Monday at 03:30 UTC (09:00 IST). It can also be started manually from GitHub Actions. Each run discovers available reports, parses dated metrics, preserves earlier monthly snapshots, stores validated results in data/factsheets, and publishes the public API after the refresh completes. GitHub may delay scheduled runs. Coverage artifacts record missing and stale AMCs so an inaccessible source remains visible. Sundaram's official digital factsheet feed is included in these checks.

### Publication health

`api/status.json` reports freshness for NAV, latest and historical TRI, AMC factsheets, expenses, and holdings. Its `lastRun` field records the latest completed producer run visible when the site was built. A failed refresh can leave an older snapshot available. A successful publication can contain stale or unavailable feeds.

The daily reference is the previous weekday in India. A market holiday can make a valid older quote appear stale. The monthly reference expects the previous month from the 11th onward. NAV freshness includes fresh and older record counts. The expense and holdings dates describe the latest published records and do not measure complete scheme coverage.

AMC factsheet discovery runs every Monday at 09:00 IST. Once a document has been successfully extracted, later checks compare its content fingerprint before parsing it again. The first run seeds fingerprints. AMFI expense refreshes run independently. Authorized holdings refresh runs on its own schedule. HTTP 403 from the TRI provider requires an approved data source or confirmed access. The publisher keeps validated snapshots and checks the redistribution flag before including any benchmark values.
