# CAN Flight Archive

Automated snapshots of Guangzhou Baiyun International Airport (CAN) scheduled arrivals from the Flightradar24 airport schedule API. The priority output is a stable latest-data JSON URL.

## Schedule

GitHub Actions runs FR24 collection twice daily at 00:17 and 12:17 China Standard Time (UTC+8). The former airline-parentheses JSON generation schedule has been retired. GitHub may delay or drop scheduled events during high load.

## Outputs

- `web-data/latest.json`: stable URL for the most recently completed FR24 collection (compact normalized records).
- `web-data/YYYY/MM/DD/HH00.json`: timestamped compact snapshot used by the browser-facing dashboard.
- `data/YYYY/MM/DD/HH00.json`: raw API response pages and collection metadata for one run.
- `reports/YYYY-MM-DD_HH00.html`: searchable HTML report for that snapshot.
- `index.html`: latest report index.

The collector requests the API directly. It does not scrape the FR24 airport webpage. Forward pagination starts at `page=1`, reads `arrivals.page.total`, and requests every remaining positive page using one shared timestamp and `limit=100`; successful page requests are spaced by 0.4 seconds. Each response is checked against the requested page number and the initial total, so an API response that silently clamps a page number or changes the page count cannot be mistaken for a complete collection. A live probe of `page=-1` (without the collector's `plugin-setting[schedule][timestamp]` parameter) returned `arrivals.page.current=1`, meaning the negative page value was not honored in that probe. This is a warning, not yet a conclusive test of the timestamped request used by the collector. Reverse/negative-page collection is therefore intentionally not enabled until the exact timestamped request is tested; it must not be simulated by accepting repeated page 1 data. Transient network errors, HTTP 429, and selected 5xx responses receive bounded exponential retries (honoring Retry-After when available). HTTP 403 is reported with a short response-body diagnostic and is not blindly retried. Failed or malformed responses cause the workflow to fail; incomplete data is not marked as successful.

## Important limitations

- This repository's GitHub Actions runner must be able to resolve and reach `api.flightradar24.com`. This is independent of the earlier TinyFish cloud-browser test and is verified only when the workflow runs.
- HTTP status and response headers are recorded when available from the Python HTTP client.
- Cargo/passenger classification is best-effort and includes an `unknown` category when the API does not provide sufficient evidence.
- The schedule API is not a guarantee of a complete record of every actual aircraft movement.

## Manual run

Open **Actions → CAN arrivals collection → Run workflow**.
