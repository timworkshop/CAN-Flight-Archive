#!/usr/bin/env python3
"""Collect CAN arrivals directly from the FR24 airport schedule API."""
from __future__ import annotations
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
ROOT = pathlib.Path(__file__).resolve().parents[1]


def get_schedule(payload):
    try:
        return payload["result"]["response"]["airport"]["pluginData"]["schedule"]["arrivals"]
    except (KeyError, TypeError):
        raise ValueError("Expected FR24 JSON path result.response.airport.pluginData.schedule.arrivals is missing")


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
    response = session.get(url, timeout=(20, 60), headers={
        "Accept": "application/json",
        "User-Agent": "CAN-Flight-Archive/1.0 (+https://github.com/timworkshop/CAN-Flight-Archive)",
    })
    response.raise_for_status()
    try:
        payload = response.json()
    except requests.exceptions.JSONDecodeError as exc:
        raise ValueError(f"Page {page} response was not valid JSON") from exc
    schedule = get_schedule(payload)
    data = schedule.get("data")
    if not isinstance(data, list):
        raise ValueError(f"Page {page} has no arrivals.data list")
    return {
        "requested_url": response.url,
        "http_status": response.status_code,
        "response_headers": {
            k: v for k, v in response.headers.items()
            if k.lower() in ("content-type", "date", "etag", "last-modified", "cache-control")
        },
        "payload": payload,
    }


def nested(obj, *keys):
    for key in keys:
        if not isinstance(obj, dict):
            return None
        obj = obj.get(key)
    return obj


def classify(flight):
    """Conservative classification; never infer cargo solely from airline name."""
    aircraft = flight.get("aircraft") or {}
    model = aircraft.get("model") or {}
    # Use aircraft-model evidence only; airline name/callsign alone is insufficient.
    text = " ".join(str(x or "") for x in (model.get("text"), model.get("code"))).upper()
    cargo_markers = ("B747F", "B777F", "B767F", "A330F", "A300F", "MD11F",
                     "737-800SF", "737-800BCF", "A321P2F", "P2F")
    if any(marker in text for marker in cargo_markers):
        return "cargo"
    return "unknown"


def main():
    now = dt.datetime.now(TZ)
    stamp = int(time.time())
    session = requests.Session()
    first = request_page(session, 1, stamp)
    first_sched = get_schedule(first["payload"])
    page_info = first_sched.get("page") or {}
    page_total = int(page_info.get("total") or 1)
    item_info = first_sched.get("item") or {}
    pages = [first]
    for page in range(2, page_total + 1):
        pages.append(request_page(session, page, stamp))

    records = []
    seen = set()
    duplicate_count = 0
    for page_no, result in enumerate(pages, 1):
        schedule = get_schedule(result["payload"])
        page_data = schedule["data"]
        for flight in page_data:
            key = (
                flight.get("id")
                or flight.get("flight", {}).get("identification", {}).get("id")
                or flight.get("flight", {}).get("identification", {}).get("number", {}).get("default")
                or json.dumps(flight, sort_keys=True, ensure_ascii=False)
            )
            if key in seen:
                duplicate_count += 1
                continue
            seen.add(key)
            records.append({
                "page": page_no,
                "classification": classify(flight),
                "flight": flight,
            })

    if len(pages) != page_total:
        raise RuntimeError(f"Pagination incomplete: fetched {len(pages)}/{page_total} pages")

    raw = {
        "source": "FR24 airport schedule API",
        "airport": "CAN",
        "mode": "arrivals",
        "timezone": "Asia/Shanghai",
        "collected_at": now.isoformat(),
        "request_timestamp_unix": stamp,
        "page_total": page_total,
        "item_total_reported": item_info.get("total"),
        "page_count_fetched": len(pages),
        "record_count_raw": sum(len(get_schedule(p["payload"])["data"]) for p in pages),
        "record_count_unique": len(records),
        "duplicate_count_removed_from_normalized_records": duplicate_count,
        "pages": pages,
        "records": records,
    }

    out_dir = ROOT / "data" / now.strftime("%Y") / now.strftime("%m") / now.strftime("%d")
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = now.strftime("%H00")
    json_path = out_dir / f"{stem}.json"
    json_path.write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")

    # Lightweight browser-facing dataset: retain normalized flight records, omit
    # duplicated page payloads so the dashboard does not download 10+ MB snapshots.
    web_data_dir = ROOT / "web-data" / now.strftime("%Y") / now.strftime("%m") / now.strftime("%d")
    web_data_dir.mkdir(parents=True, exist_ok=True)
    web_data = {
        "airport": "CAN",
        "timezone": "Asia/Shanghai",
        "collected_at": raw["collected_at"],
        "request_timestamp_unix": stamp,
        "page_total": page_total,
        "record_count_raw": raw["record_count_raw"],
        "record_count_unique": len(records),
        "records": records,
    }
    (web_data_dir / f"{stem}.json").write_text(
        json.dumps(web_data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
    )

    # Stable filtered feed: airline names containing an opening parenthesis.
    # Rebuild from all lightweight snapshots so yesterday/today/tomorrow remain
    # complete even when a flight's arrival date differs from the collection date.
    today = now.date()
    target_dates = {
        "yesterday": today - dt.timedelta(days=1),
        "today": today,
        "tomorrow": today + dt.timedelta(days=1),
    }
    buckets = {
        key: {"date": value.isoformat(), "count": 0, "flights": []}
        for key, value in target_dates.items()
    }
    filtered_seen = {key: set() for key in target_dates}
    source_snapshots = []
    for snapshot_path in sorted((ROOT / "web-data").glob("*/*/*/*.json")):
        try:
            snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"Cannot read existing snapshot {snapshot_path}: {exc}") from exc
        source_snapshots.append(snapshot_path.relative_to(ROOT).as_posix())
        for record in snapshot.get("records", []):
            flight = record.get("flight") or {}
            inner = flight.get("flight") if isinstance(flight, dict) else None
            flight_data = inner if isinstance(inner, dict) else flight
            airline_name = nested(flight_data, "airline", "name") or nested(flight, "airline", "name") or ""
            if "(" not in str(airline_name):
                continue
            arrival = nested(flight_data, "time", "scheduled", "arrival")
            if arrival is None:
                arrival = nested(flight, "time", "scheduled", "arrival")
            try:
                arrival_dt = dt.datetime.fromtimestamp(int(arrival), TZ)
            except (TypeError, ValueError, OSError):
                continue
            day = arrival_dt.date()
            bucket_key = next((k for k, v in target_dates.items() if v == day), None)
            if bucket_key is None:
                continue
            identity = (flight.get("id") if isinstance(flight, dict) else None) or nested(flight_data, "identification", "id") or nested(flight_data, "identification", "number", "default") or json.dumps(flight, sort_keys=True, ensure_ascii=False)
            if identity in filtered_seen[bucket_key]:
                continue
            filtered_seen[bucket_key].add(identity)
            enriched = dict(record)
            enriched["airline_name"] = str(airline_name)
            enriched["scheduled_arrival_local"] = arrival_dt.isoformat()
            buckets[bucket_key]["flights"].append(enriched)
    for bucket in buckets.values():
        bucket["flights"].sort(key=lambda x: x.get("scheduled_arrival_local", ""))
        bucket["count"] = len(bucket["flights"])
    filtered_feed = {
        "source": "FR24 airport schedule API snapshots",
        "airport": "CAN",
        "timezone": "Asia/Shanghai",
        "generated_at": now.isoformat(),
        "filter": {"field": "airline.name", "operator": "contains", "value": "("},
        "date_basis": "scheduled arrival date in Asia/Shanghai",
        "total_count": sum(bucket["count"] for bucket in buckets.values()),
        "source_snapshots": source_snapshots,
        "dates": buckets,
    }
    (ROOT / "web-data" / "airline-parentheses.json").write_text(
        json.dumps(filtered_feed, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )

    # Static manifest avoids unauthenticated GitHub Contents API rate limits.
    manifest_path = ROOT / "web-data" / "manifest.json"
    snapshot_paths = sorted(
        p.relative_to(ROOT).as_posix()
        for p in (ROOT / "web-data").glob("*/*/*/*.json")
    )
    manifest_path.write_text(
        json.dumps({
            "airport": "CAN",
            "timezone": "Asia/Shanghai",
            "generated_at": now.isoformat(),
            "snapshots": snapshot_paths,
        }, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )

    report_dir = ROOT / "reports"
    report_dir.mkdir(exist_ok=True)
    report_path = report_dir / f"{now:%Y-%m-%d}_{stem}.html"
    build_html(raw, report_path)
    print(json.dumps({
        "json": str(json_path.relative_to(ROOT)),
        "web_data": str((web_data_dir / f"{stem}.json").relative_to(ROOT)),
        "html": str(report_path.relative_to(ROOT)),
        "pages": page_total,
        "raw_records": raw["record_count_raw"],
        "unique_records": len(records),
        "duplicates": duplicate_count,
        "http_statuses": sorted({p["http_status"] for p in pages}),
    }, ensure_ascii=False))


def build_html(raw, path):
    rows = []
    for item in raw["records"]:
        f = item["flight"]
        ident = nested(f, "flight", "identification", "number", "default") or f.get("callsign") or f.get("id") or ""
        airline = nested(f, "airline", "name") or ""
        origin = nested(f, "flight", "airport", "origin", "code", "iata") or nested(f, "airport", "origin", "code", "iata") or ""
        aircraft = f.get("aircraft") or {}
        model = nested(aircraft, "model", "text") or nested(aircraft, "model", "code") or ""
        reg = aircraft.get("registration") or ""
        status = nested(f, "status", "text") or nested(f, "status", "generic", "status", "text") or ""
        sched = nested(f, "time", "scheduled", "arrival") or nested(f, "time", "scheduled", "estimated") or ""
        rows.append([ident, airline, origin, model, reg, item["classification"], status, str(sched)])
    data_json = json.dumps(rows, ensure_ascii=False).replace("</", "<\\/")
    html = """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>CAN 到达航班归档</title>
<style>
body{font:14px system-ui,sans-serif;margin:24px;background:#f5f7fa;color:#182230}h1{margin-bottom:4px}
small,.muted{color:#667085}.stats{display:flex;gap:12px;flex-wrap:wrap;margin:18px 0}
.card{background:white;border:1px solid #e4e7ec;border-radius:10px;padding:14px;min-width:130px}
input,select{padding:10px;border:1px solid #d0d5dd;border-radius:7px;margin:4px}
table{border-collapse:collapse;width:100%;background:white;margin-top:14px}
th,td{padding:9px;border-bottom:1px solid #eaecf0;text-align:left}th{background:#f9fafb;position:sticky;top:0}
.wrap{overflow:auto;max-height:70vh}.tag{font-size:12px;padding:3px 7px;border-radius:12px;background:#eef2f6}
</style></head><body><h1>广州白云机场（CAN）到达航班</h1>
<div class="muted">来源：FR24 机场时刻表 API · 时区：Asia/Shanghai · 采集时间：COLLECTED</div>
<div class="stats"><div class="card"><b>记录总数</b><h2 id="total">0</h2></div>
<div class="card"><b>页数</b><h2>PAGES</h2></div><div class="card"><b>去重后</b><h2>UNIQUE</h2></div>
<div class="card"><b>重复记录</b><h2>DUPES</h2></div></div>
<input id="q" placeholder="搜索航班号、航空公司、出发地、机型">
<select id="kind"><option value="">全部类别</option><option value="cargo">货机/货运标记</option><option value="unknown">未能分类</option></select>
<div class="wrap"><table><thead><tr><th>航班号</th><th>航空公司</th><th>出发地</th><th>机型</th><th>注册号</th><th>分类</th><th>状态</th><th>计划时间字段</th></tr></thead><tbody id="body"></tbody></table></div>
<script>
const rows=DATA;document.getElementById('total').textContent=rows.length;
const q=document.getElementById('q'),kind=document.getElementById('kind'),body=document.getElementById('body');
function esc(v){return String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
function render(){const term=q.value.toLowerCase();const filtered=rows.filter(r=>(!kind.value||r[5]===kind.value)&&r.join(' ').toLowerCase().includes(term));
body.innerHTML=filtered.map(r=>'<tr>'+r.map((v,i)=>'<td>'+(i===5?'<span class="tag">'+esc(v)+'</span>':esc(v))+'</td>').join('')+'</tr>').join('');
}q.addEventListener('input',render);kind.addEventListener('change',render);render();
</script></body></html>"""
    html = (html.replace("COLLECTED", raw["collected_at"])
            .replace("PAGES", str(raw["page_count_fetched"]))
            .replace("UNIQUE", str(raw["record_count_unique"]))
            .replace("DUPES", str(raw["duplicate_count_removed_from_normalized_records"]))
            .replace("DATA", data_json))
    path.write_text(html, encoding="utf-8")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"COLLECTION FAILED: {exc}", file=sys.stderr)
        raise
