#!/usr/bin/env python3
from __future__ import annotations
import datetime as dt
import json
import pathlib
import time
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import requests

BASE = "https://api.flightradar24.com/common/v1/airport.json"
ROOT = pathlib.Path("fr24-observation")
TZ = ZoneInfo("Asia/Shanghai")
INTERVAL_SECONDS = 1800
SNAPSHOTS = 7
PAGE_DELAY = 0.4
CONNECT_TIMEOUT = 20
READ_TIMEOUT = 120
MAX_ATTEMPTS = 4

def get_schedule(payload):
    return payload["result"]["response"]["airport"]["pluginData"]["schedule"]["arrivals"]

def request_page(session, page, timestamp):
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
        "User-Agent": "CAN-Flight-Archive-FR24-Research/1.0 (+https://github.com/timworkshop/CAN-Flight-Archive)",
    }
    last_error = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        started = time.monotonic()
        try:
            response = session.get(url, timeout=(CONNECT_TIMEOUT, READ_TIMEOUT), headers=headers)
            elapsed = round(time.monotonic() - started, 3)
            if response.status_code == 403:
                raise RuntimeError(f"HTTP 403 page={page}; stopping without blind retry; body={response.text[:300]!r}")
            if response.status_code == 429 or response.status_code in (500, 502, 503, 504):
                response.raise_for_status()
            response.raise_for_status()
            payload = response.json()
            schedule = get_schedule(payload)
            if not isinstance(schedule.get("data"), list):
                raise ValueError(f"page={page} missing arrivals.data list")
            return {
                "page": page,
                "http_status": response.status_code,
                "elapsed_seconds": elapsed,
                "attempts": attempt,
                "requested_url": response.url,
                "response_headers": {k:v for k,v in response.headers.items()
                    if k.lower() in ("date","etag","last-modified","cache-control","retry-after","server","cf-ray","cf-mitigated")},
                "payload": payload,
            }
        except Exception as exc:
            last_error = exc
            if isinstance(exc, RuntimeError) and "HTTP 403" in str(exc):
                raise
            if attempt == MAX_ATTEMPTS:
                break
            delay = min(60, 2 ** attempt)
            print(f"RETRY page={page} attempt={attempt}/{MAX_ATTEMPTS} error={type(exc).__name__}: {exc}; wait={delay}s", flush=True)
            time.sleep(delay)
    raise RuntimeError(f"page={page} failed after {MAX_ATTEMPTS} attempts: {last_error}")

def main():
    ROOT.mkdir(parents=True, exist_ok=True)
    timestamp = int(time.time())
    started = dt.datetime.now(TZ)
    (ROOT / "experiment.json").write_text(json.dumps({
        "experiment": "FR24 fixed-timestamp repeated complete snapshots",
        "airport": "CAN",
        "mode": "arrivals",
        "timezone": "Asia/Shanghai",
        "fixed_query_timestamp_unix": timestamp,
        "fixed_query_timestamp_local": dt.datetime.fromtimestamp(timestamp, TZ).isoformat(),
        "planned_snapshots": SNAPSHOTS,
        "interval_seconds": INTERVAL_SECONDS,
        "page_delay_seconds": PAGE_DELAY,
        "connect_timeout_seconds": CONNECT_TIMEOUT,
        "read_timeout_seconds": READ_TIMEOUT,
        "max_attempts_per_page": MAX_ATTEMPTS,
        "started_at": started.isoformat(),
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    session = requests.Session()
    summaries = []
    for index in range(SNAPSHOTS):
        target = started.timestamp() + index * INTERVAL_SECONDS
        if index:
            wait = max(0, target - time.time())
            print(f"Waiting {wait:.1f}s for snapshot {index+1}/{SNAPSHOTS}", flush=True)
            time.sleep(wait)
        captured = dt.datetime.now(TZ)
        snap_dir = ROOT / f"snapshot_{index+1:02d}"
        snap_dir.mkdir(parents=True, exist_ok=True)
        pages = []
        complete = False
        error = None
        try:
            first = request_page(session, 1, timestamp)
            pages.append(first)
            first_schedule = get_schedule(first["payload"])
            page_info = first_schedule.get("page") or {}
            total = int(page_info.get("total") or 1)
            for page in range(2, total + 1):
                time.sleep(PAGE_DELAY)
                result = request_page(session, page, timestamp)
                returned = get_schedule(result["payload"]).get("page") or {}
                current = int(returned.get("current") or 0)
                returned_total = int(returned.get("total") or 0)
                if current != page or returned_total != total:
                    raise RuntimeError(f"pagination validation failed: requested={page}, current={current}, total={returned_total}, expected_total={total}")
                pages.append(result)
            complete = len(pages) == total
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
            print(f"SNAPSHOT {index+1} INCOMPLETE: {error}", flush=True)

        raw_count = sum(len(get_schedule(p["payload"])["data"]) for p in pages)
        raw_doc = {
            "snapshot_index": index + 1,
            "captured_at": captured.isoformat(),
            "fixed_query_timestamp_unix": timestamp,
            "fixed_query_timestamp_local": dt.datetime.fromtimestamp(timestamp, TZ).isoformat(),
            "page_total_reported": (get_schedule(pages[0]["payload"]).get("page") or {}).get("total") if pages else None,
            "pages_fetched": len(pages),
            "record_count_raw": raw_count,
            "complete": complete,
            "error": error,
            "pages": pages,
        }
        (snap_dir / "raw_snapshot.json").write_text(json.dumps(raw_doc, ensure_ascii=False), encoding="utf-8")
        summary = {
            "snapshot_index": index + 1,
            "captured_at": captured.isoformat(),
            "complete": complete,
            "pages_fetched": len(pages),
            "page_total_reported": raw_doc["page_total_reported"],
            "record_count_raw": raw_count,
            "error": error,
        }
        summaries.append(summary)
        (ROOT / "progress.json").write_text(json.dumps(summaries, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(summary, ensure_ascii=False), flush=True)

    (ROOT / "progress.json").write_text(json.dumps({
        "experiment_timestamp_unix": timestamp,
        "experiment_timestamp_local": dt.datetime.fromtimestamp(timestamp, TZ).isoformat(),
        "snapshots": summaries,
        "finished_at": dt.datetime.now(TZ).isoformat(),
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    if not all(s["complete"] for s in summaries):
        raise RuntimeError("One or more snapshots were incomplete; partial raw data retained for artifact upload.")
    print("ALL SEVEN SNAPSHOTS COMPLETE", flush=True)

if __name__ == "__main__":
    main()
