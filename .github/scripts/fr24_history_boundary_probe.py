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
ROOT = pathlib.Path("fr24-history-boundary")
TZ = ZoneInfo("Asia/Shanghai")
# The 12-15h probes already completed successfully. Continue the same
# experiment from 16h through 24h to avoid repeating those requests.
OFFSETS_HOURS = list(range(16, 25))
PAGE_DELAY = 0.4
TIMEOUT = (20, 120)
MAX_ATTEMPTS = 3

def arrivals(payload):
    return payload["result"]["response"]["airport"]["pluginData"]["schedule"]["arrivals"]

def fetch(session, page, timestamp):
    params = [
        ("code", "can"), ("plugin[]", "schedule"),
        ("plugin-setting[schedule][mode]", "arrivals"),
        ("plugin-setting[schedule][timestamp]", str(timestamp)),
        ("page", str(page)), ("limit", "100"),
    ]
    url = BASE + "?" + urlencode(params)
    headers = {"Accept": "application/json",
               "User-Agent": "CAN-Flight-Archive-FR24-History-Research/1.0"}
    last = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        started = time.monotonic()
        try:
            r = session.get(url, timeout=TIMEOUT, headers=headers)
            elapsed = round(time.monotonic() - started, 3)
            if r.status_code >= 400:
                return {"page": page, "http_status": r.status_code,
                        "elapsed_seconds": elapsed, "requested_url": r.url,
                        "error_body": r.text[:2000], "payload": None}
            payload = r.json()
            data = arrivals(payload).get("data")
            if not isinstance(data, list):
                raise ValueError("Missing arrivals.data list")
            return {"page": page, "http_status": r.status_code,
                    "elapsed_seconds": elapsed, "requested_url": r.url,
                    "payload": payload}
        except Exception as exc:
            last = f"{type(exc).__name__}: {exc}"
            if attempt < MAX_ATTEMPTS:
                time.sleep(2 ** attempt)
    return {"page": page, "http_status": None, "error": last, "payload": None}

def main():
    ROOT.mkdir(parents=True, exist_ok=True)
    now = int(time.time())
    started = dt.datetime.now(TZ)
    session = requests.Session()
    report = {
        "experiment": "FR24 historical timestamp boundary probes (16-24h)",
        "airport": "CAN", "mode": "arrivals", "timezone": "Asia/Shanghai",
        "run_started_at": started.isoformat(),
        "reference_timestamp_unix": now,
        "probes": []
    }
    for hours in OFFSETS_HOURS:
        ts = now - hours * 3600
        probe = {
            "offset_hours": hours, "query_timestamp_unix": ts,
            "query_timestamp_local": dt.datetime.fromtimestamp(ts, TZ).isoformat(),
            "captured_at": dt.datetime.now(TZ).isoformat(),
            "pages": [], "complete": False
        }
        first = fetch(session, 1, ts)
        probe["pages"].append(first)
        if first.get("http_status") != 200 or not first.get("payload"):
            probe["status"] = "request_failed"
            probe["http_status"] = first.get("http_status")
            probe["error"] = first.get("error") or first.get("error_body")
        else:
            try:
                schedule = arrivals(first["payload"])
                pg = schedule.get("page") or {}
                total = int(pg.get("total") or 1)
                probe["reported_total_pages"] = total
                probe["record_count"] = len(schedule["data"])
                for page in range(2, total + 1):
                    time.sleep(PAGE_DELAY)
                    item = fetch(session, page, ts)
                    probe["pages"].append(item)
                    if item.get("http_status") != 200 or not item.get("payload"):
                        raise RuntimeError(f"page {page} failed: HTTP {item.get('http_status')} {item.get('error') or item.get('error_body')}")
                    returned = arrivals(item["payload"]).get("page") or {}
                    if int(returned.get("current") or 0) != page or int(returned.get("total") or 0) != total:
                        raise RuntimeError(f"pagination mismatch on page {page}: {returned}")
                    probe["record_count"] += len(arrivals(item["payload"])["data"])
                probe["complete"] = len(probe["pages"]) == total
                probe["status"] = "complete" if probe["complete"] else "incomplete"
            except Exception as exc:
                probe["status"] = "incomplete"
                probe["error"] = f"{type(exc).__name__}: {exc}"
        (ROOT / f"offset_{hours:02d}h.json").write_text(
            json.dumps(probe, ensure_ascii=False), encoding="utf-8")
        report["probes"].append({k:v for k,v in probe.items() if k != "pages"})
        (ROOT / "summary.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(report["probes"][-1], ensure_ascii=False), flush=True)
    (ROOT / "summary.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("PROBES FINISHED; inspect each offset file and completeness flag.", flush=True)

if __name__ == "__main__":
    main()
