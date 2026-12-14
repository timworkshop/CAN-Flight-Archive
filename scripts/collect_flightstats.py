#!/usr/bin/env python3
"""FlightStats pagination-discovery probe. Never publishes incomplete flight data."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import time
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import requests

TZ = ZoneInfo("Asia/Shanghai")
BASE = "https://www.flightstats.com/v2/flight-tracker/arrivals/CAN/"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def get_next_data(response: requests.Response) -> dict:
    match = re.search(
        r"""<script[^>]+id=["']__NEXT_DATA__["'][^>]*>(.*?)</script>""",
        response.text,
        flags=re.I | re.S,
    )
    if not match:
        raise RuntimeError(
            "No __NEXT_DATA__ script found. "
            f"status={response.status_code}; "
            f"content_type={response.headers.get('content-type')!r}; "
            f"server={response.headers.get('server')!r}; "
            f"body_prefix={response.text[:500]!r}"
        )
    return json.loads(match.group(1))


def inspect_date(session: requests.Session, day: dt.date, hour: int) -> dict:
    url = BASE + "?" + urlencode({
        "year": day.year, "month": day.month, "date": day.day, "hour": hour
    })
    started = time.monotonic()
    response = session.get(
        url,
        headers={
            "User-Agent": UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        },
        timeout=(20, 60),
    )
    elapsed = round(time.monotonic() - started, 3)
    response.raise_for_status()
    nd = get_next_data(response)
    props = nd.get("props", {}).get("pageProps", {})
    arrivals = props.get("arrivals")
    flights = props.get("flights")
    pagination = props.get("pagination") or {}
    if isinstance(flights, dict):
        pagination = flights.get("pagination") or pagination
        records = flights.get("results") or flights.get("data") or []
    elif isinstance(flights, list):
        records = flights
    elif isinstance(arrivals, list):
        records = arrivals
    else:
        records = []
    return {
        "date": day.isoformat(),
        "hour_parameter": hour,
        "url": response.url,
        "http_status": response.status_code,
        "content_type": response.headers.get("content-type"),
        "server": response.headers.get("server"),
        "elapsed_seconds": elapsed,
        "build_id": nd.get("buildId"),
        "page_props_keys": sorted(props.keys()),
        "records_array_key": "flights" if flights is not None else ("arrivals" if arrivals is not None else None),
        "records_in_initial_html": len(records),
        "flights_count_reported": props.get("flightsCount"),
        "pagination": pagination,
        "page_props_date": props.get("date"),
        "airport_code": props.get("airportCode"),
        "pagination_metadata_found": bool(isinstance(pagination, dict) and pagination.get("totalPages")),
        "completeness_proven": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--days", type=int, default=3, choices=(1, 2, 3))
    parser.add_argument("--date", help="Anchor date YYYY-MM-DD; defaults to Asia/Shanghai today")
    parser.add_argument("--hour", type=int, default=18, choices=(0, 6, 12, 18))
    args = parser.parse_args()

    anchor = dt.date.fromisoformat(args.date) if args.date else dt.datetime.now(TZ).date()
    dates = [anchor + dt.timedelta(days=i) for i in range(-1, args.days - 1)]
    session = requests.Session()
    results = []
    for day in dates:
        print(f"PROBING FlightStats CAN date={day} hour={args.hour}", flush=True)
        item = inspect_date(session, day, args.hour)
        results.append(item)
        print(json.dumps(item, ensure_ascii=False), flush=True)

    print(json.dumps({
        "probe": "FlightStats pagination discovery only",
        "date_range": [dates[0].isoformat(), dates[-1].isoformat()],
        "results": results,
        "publishable": False,
        "reason": "The browser pagination request/endpoint has not yet been identified and reproduced by plain HTTP. Initial HTML records are not treated as complete.",
    }, ensure_ascii=False), flush=True)

    if any(not item["pagination_metadata_found"] for item in results):
        raise RuntimeError(
            "Pagination metadata is absent from the initial HTML. "
            "This probe intentionally publishes no JSON and must not be used as a collector."
        )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"FLIGHTSTATS PROBE INCOMPLETE: {exc}", file=sys.stderr)
        raise
