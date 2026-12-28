#!/usr/bin/env python3
"""Isolated FR24 CAN arrivals collector for the rolling previous 24 hours.

The full page payloads are preserved verbatim. Only records with an actual
arrival timestamp inside the fixed collection interval are placed in arrivals.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import sys
import time
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import requests

BASE = "https://api.flightradar24.com/common/v1/airport.json"
TZ = ZoneInfo("Asia/Shanghai")
WINDOW_SECONDS = 24 * 60 * 60
PAGE_DELAY_SECONDS = 0.4
TIMEOUT = (20, 120)
MAX_ATTEMPTS = 4


def get_schedule(payload: dict) -> dict:
    try:
        schedule = payload["result"]["response"]["airport"]["pluginData"]["schedule"]["arrivals"]
    except (KeyError, TypeError) as exc:
        raise ValueError("FR24 response is missing schedule.arrivals") from exc
    if not isinstance(schedule.get("data"), list):
        raise ValueError("FR24 schedule.arrivals.data is not a list")
    return schedule


def request_page(session: requests.Session, page: int, timestamp: int) -> dict:
    params = [
        ("code", "can"),
        ("plugin[]", "schedule"),
        ("plugin-setting[schedule][mode]", "arrivals"),
        ("plugin-setting[schedule][timestamp]", str(timestamp)),
        ("page", str(page)),
        ("limit", "100"),
    ]
    url = BASE + "?" + urlencode(params)
    headers = {
        "Accept": "application/json",
        "User-Agent": "CAN-Flight-Archive-Rolling24h-Prototype/1.0 "
                      "(https://github.com/timworkshop/CAN-Flight-Archive)",
    }
    for attempt in range(1, MAX_ATTEMPTS + 1):
        started = time.monotonic()
        try:
            response = session.get(url, timeout=TIMEOUT, headers=headers)
            elapsed = round(time.monotonic() - started, 3)
            if response.status_code == 403:
                raise RuntimeError(
                    f"FR24 returned HTTP 403 for page {page}; stopping without blind retries"
                )
            if response.status_code == 429 or response.status_code in (500, 502, 503, 504):
                if attempt == MAX_ATTEMPTS:
                    response.raise_for_status()
                retry_after = response.headers.get("Retry-After")
                try:
                    delay = min(120, max(1, int(retry_after)))
                except (TypeError, ValueError):
                    delay = min(60, 2 ** attempt)
                time.sleep(delay)
                continue
            response.raise_for_status()
            payload = response.json()
            schedule = get_schedule(payload)
            page_info = schedule.get("page") or {}
            current = int(page_info.get("current") or 0)
            total = int(page_info.get("total") or 0)
            if current != page:
                raise RuntimeError(
                    f"Pagination mismatch: requested page {page}, API returned {current}"
                )
            if total < 1:
                raise RuntimeError(f"Invalid page total on page {page}: {total}")
            return {
                "requested_page": page,
                "http_status": response.status_code,
                "requested_url": response.url,
                "elapsed_seconds": elapsed,
                "attempts": attempt,
                "payload": payload,
            }
        except (requests.Timeout, requests.ConnectionError, requests.HTTPError,
                requests.exceptions.JSONDecodeError, ValueError) as exc:
            if isinstance(exc, requests.HTTPError) and response.status_code not in (429, 500, 502, 503, 504):
                raise
            if attempt == MAX_ATTEMPTS:
                raise RuntimeError(f"Page {page} failed after {MAX_ATTEMPTS} attempts: {exc}") from exc
            time.sleep(min(60, 2 ** attempt))
    raise RuntimeError(f"Page {page} exhausted retries")


def actual_arrival_timestamp(flight: dict) -> int | None:
    value = (((flight.get("flight") or {}).get("time") or {}).get("real") or {}).get("arrival")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return int(value)


def collect(session: requests.Session, reference_timestamp: int | None = None) -> dict:
    # Freeze the interval before the first request so pagination duration does
    # not silently move the 24-hour boundary.
    reference = int(time.time()) if reference_timestamp is None else int(reference_timestamp)
    window_start = reference - WINDOW_SECONDS
    first = request_page(session, 1, window_start)
    first_schedule = get_schedule(first["payload"])
    page_total = int((first_schedule.get("page") or {}).get("total") or 1)
    pages = [first]

    for page in range(2, page_total + 1):
        time.sleep(PAGE_DELAY_SECONDS)
        item = request_page(session, page, window_start)
        item_schedule = get_schedule(item["payload"])
        returned_total = int((item_schedule.get("page") or {}).get("total") or 0)
        if returned_total != page_total:
            raise RuntimeError(
                f"Page total changed during collection: expected {page_total}, got {returned_total}"
            )
        pages.append(item)

    if len(pages) != page_total:
        raise RuntimeError(f"Incomplete pagination: fetched {len(pages)}/{page_total} pages")

    all_records = []
    landed_in_window = []
    missing_actual_arrival = 0
    actual_arrival_outside_window = 0
    for page_result in pages:
        schedule = get_schedule(page_result["payload"])
        page_no = page_result["requested_page"]
        for flight in schedule["data"]:
            all_records.append({"page": page_no, "flight": flight})
            arrival_ts = actual_arrival_timestamp(flight)
            if arrival_ts is None:
                missing_actual_arrival += 1
                continue
            if window_start <= arrival_ts <= reference:
                landed_in_window.append({
                    "page": page_no,
                    "actual_arrival_unix": arrival_ts,
                    "flight": flight,
                })
            else:
                actual_arrival_outside_window += 1

    captured_at = dt.datetime.fromtimestamp(reference, TZ).isoformat()
    return {
        "schema_version": 1,
        "source": "FR24 airport schedule API",
        "airport": "CAN",
        "mode": "arrivals",
        "timezone": "Asia/Shanghai",
        "captured_at": captured_at,
        "window_start_unix": window_start,
        "window_end_unix": reference,
        "window_start_local": dt.datetime.fromtimestamp(window_start, TZ).isoformat(),
        "window_end_local": captured_at,
        "window_seconds": WINDOW_SECONDS,
        "query_timestamp_unix": window_start,
        "page_total_reported": page_total,
        "page_count_fetched": len(pages),
        "http_statuses": sorted({p["http_status"] for p in pages}),
        "request_attempts_total": sum(p["attempts"] for p in pages),
        "raw_record_count": len(all_records),
        "actual_arrival_record_count": len(landed_in_window),
        "missing_actual_arrival_count": missing_actual_arrival,
        "actual_arrival_outside_window_count": actual_arrival_outside_window,
        "pagination_complete": len(pages) == page_total,
        # Raw page payloads are retained in full; filtering never deletes source data.
        "pages": pages,
        "arrivals": landed_in_window,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="rolling-24h-output/collection.json")
    args = parser.parse_args()
    output = pathlib.Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    result = collect(requests.Session())
    result["collection_elapsed_seconds"] = round(time.monotonic() - started, 3)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "output": str(output),
        "window_start_local": result["window_start_local"],
        "window_end_local": result["window_end_local"],
        "pages": result["page_count_fetched"],
        "raw_records": result["raw_record_count"],
        "actual_arrivals_in_24h": result["actual_arrival_record_count"],
        "missing_actual_arrival": result["missing_actual_arrival_count"],
        "pagination_complete": result["pagination_complete"],
        "http_statuses": result["http_statuses"],
        "elapsed_seconds": result["collection_elapsed_seconds"],
    }, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ROLLING 24H COLLECTION FAILED: {exc}", file=sys.stderr)
        raise
