# CAN Flight Archive

Automated snapshots of Guangzhou Baiyun International Airport (CAN) scheduled arrivals from the Flightradar24 airport schedule API.

## Schedule

GitHub Actions runs twice daily at 00:00 and 12:00 China Standard Time (UTC+8), using UTC cron expressions. GitHub may delay scheduled workflow starts during high load.

## Outputs

- `data/YYYY/MM/DD/HH00.json`: raw API response pages and collection metadata for one run.
- `reports/YYYY-MM-DD_HH00.html`: searchable HTML report for that snapshot.
- `index.html`: latest report index.

The collector requests the API directly. It does not scrape the FR24 airport webpage. It follows the API's page count using a single timestamp for all pages. Failed or malformed responses cause the workflow to fail; incomplete data is not marked as successful.

## Important limitations

- This repository's GitHub Actions runner must be able to resolve and reach `api.flightradar24.com`. This is independent of the earlier TinyFish cloud-browser test and is verified only when the workflow runs.
- HTTP status and response headers are recorded when available from the Python HTTP client.
- Cargo/passenger classification is best-effort and includes an `unknown` category when the API does not provide sufficient evidence.
- The schedule API is not a guarantee of a complete record of every actual aircraft movement.

## Manual run

Open **Actions → CAN arrivals collection → Run workflow**.
