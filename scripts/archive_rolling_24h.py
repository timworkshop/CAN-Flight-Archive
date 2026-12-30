#!/usr/bin/env python3
"""Validate and persist rolling 24-hour FR24 arrivals as a durable archive.

Raw source payloads are gzip-compressed without dropping fields. Actual-arrival
records are merged into Asia/Shanghai arrival-date partitions. This script is
intentionally independent of the existing scheduled collector.
"""
from __future__ import annotations

import argparse
import datetime as dt
import gzip
import hashlib
import json
import os
import pathlib
import tempfile
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Shanghai")


def schedule_data(page_result: dict) -> list:
    try:
        data = page_result["payload"]["result"]["response"]["airport"]["pluginData"]["schedule"]["arrivals"]["data"]
    except (KeyError, TypeError) as exc:
        raise ValueError("Raw FR24 page is missing schedule.arrivals.data") from exc
    if not isinstance(data, list):
        raise ValueError("schedule.arrivals.data must be a list")
    return data


def actual_arrival(flight: dict) -> int | None:
    value = (((flight.get("flight") or {}).get("time") or {}).get("real") or {}).get("arrival")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return int(value)


def record_key(flight: dict) -> str:
    """Return a stable flight identity across repeated captures and metadata changes."""
    flight_info = flight.get("flight") if isinstance(flight.get("flight"), dict) else flight
    identification = flight_info.get("identification") or {}
    candidates = (
        flight.get("id"),
        identification.get("id"),
        identification.get("row"),
    )
    for value in candidates:
        if value not in (None, ""):
            return "fr24:" + str(value)

    # A content hash is not a safe identity: registration, status and other
    # mutable fields can change between captures. Build a fallback from flight
    # identity and scheduled-arrival fields instead.
    number = nested(identification, "number", "default")
    callsign = identification.get("callsign") or flight_info.get("callsign")
    origin = nested(flight_info, "airport", "origin") or {}
    origin_code = nested(origin, "code", "iata") or nested(origin, "code", "icao")
    airline = flight_info.get("airline") or {}
    airline_code = nested(airline, "code", "iata") or nested(airline, "code", "icao")
    scheduled = nested(flight_info, "time", "scheduled", "arrival")

    flight_designator = number or callsign
    if all(value not in (None, "") for value in
           (flight_designator, origin_code, airline_code, scheduled)):
        identity = [str(flight_designator).strip().upper(),
                    str(origin_code).strip().upper(),
                    str(airline_code).strip().upper(),
                    int(scheduled)]
        canonical = json.dumps(identity, ensure_ascii=False, separators=(",", ":"))
        return "composite:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    # Last-resort fallback only when the source omits fields needed for a
    # stable composite identity. This is explicitly less reliable.
    canonical = json.dumps(flight, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def nested(value: dict, *keys):
    for key in keys:
        if not isinstance(value, dict):
            return None
        value = value.get(key)
    return value


def normalized_arrival(flight: dict, page: int, capture: str, raw_reference: str, release_tag: str) -> dict:
    """Compact searchable fields; full original fields remain in the gzip capture."""
    # FR24 schedule rows wrap the actual flight object in a top-level
    # {"flight": {...}} envelope. Keep the legacy fallbacks for older captures.
    flight_info = flight.get("flight") or {}
    ident = flight_info.get("identification") or nested(flight, "flight", "identification") or {}
    airline = flight_info.get("airline") or flight.get("airline") or {}
    aircraft = flight_info.get("aircraft") or flight.get("aircraft") or {}
    airport = nested(flight_info, "airport", "origin") or nested(flight, "airport", "origin") or {}
    model = aircraft.get("model") or {}
    scheduled = nested(flight_info, "time", "scheduled", "arrival")
    if scheduled is None:
        scheduled = nested(flight, "time", "scheduled", "arrival")
    if scheduled is None:
        scheduled = nested(flight, "flight", "time", "scheduled", "arrival")
    estimated = nested(flight_info, "time", "estimated", "arrival")
    if estimated is None:
        estimated = nested(flight, "time", "estimated", "arrival")
    if estimated is None:
        estimated = nested(flight, "flight", "time", "estimated", "arrival")
    status = (
        nested(flight_info, "status", "text")
        or nested(flight_info, "status", "generic", "status", "text")
        or nested(flight, "status", "text")
        or nested(flight, "status", "generic", "status", "text")
    )
    return {
        "fr24_id": flight.get("id") or ident.get("id"),
        "flight_number": nested(ident, "number", "default"),
        "callsign": ident.get("callsign") or flight.get("callsign"),
        "airline_name": normalize_airline_name(airline.get("name")),
        "airline_iata": nested(airline, "code", "iata"),
        "airline_icao": nested(airline, "code", "icao"),
        "origin_iata": nested(airport, "code", "iata"),
        "origin_icao": nested(airport, "code", "icao"),
        "aircraft_model": model.get("text") or model.get("code"),
        "registration": aircraft.get("registration"),
        "status": status,
        "scheduled_arrival_unix": scheduled,
        "estimated_arrival_unix": estimated,
        "actual_arrival_unix": actual_arrival(flight),
        "source_page": page,
        "source_capture": raw_reference,
        "source_release_tag": release_tag,
        "last_seen_at": capture,
    }


def validate_collection(collection: dict) -> None:
    if collection.get("airport") != "CAN" or collection.get("mode") != "arrivals":
        raise ValueError("Collection is not a CAN arrivals response")
    if collection.get("timezone") != "Asia/Shanghai":
        raise ValueError("Unexpected collection timezone")
    if collection.get("pagination_complete") is not True:
        raise ValueError("Pagination is not marked complete")
    page_total = collection.get("page_total_reported")
    fetched = collection.get("page_count_fetched")
    pages = collection.get("pages")
    if not isinstance(page_total, int) or not isinstance(fetched, int):
        raise ValueError("Missing pagination counts")
    if page_total < 1 or fetched != page_total or not isinstance(pages, list) or len(pages) != page_total:
        raise ValueError("Page count mismatch; refusing to archive")
    statuses = collection.get("http_statuses")
    if not isinstance(statuses, list) or not statuses or any(status != 200 for status in statuses):
        raise ValueError("One or more FR24 pages did not return HTTP 200")

    raw_count = 0
    for expected_page, page in enumerate(pages, 1):
        if page.get("requested_page") != expected_page or page.get("http_status") != 200:
            raise ValueError(f"Invalid page metadata at page {expected_page}")
        payload = page.get("payload") or {}
        try:
            page_info = payload["result"]["response"]["airport"]["pluginData"]["schedule"]["arrivals"]["page"]
        except (KeyError, TypeError) as exc:
            raise ValueError(f"Page {expected_page} has no pagination metadata") from exc
        if int(page_info.get("current") or 0) != expected_page:
            raise ValueError(f"FR24 page index mismatch at page {expected_page}")
        if int(page_info.get("total") or 0) != page_total:
            raise ValueError(f"FR24 page total mismatch at page {expected_page}")
        raw_count += len(schedule_data(page))

    if raw_count != collection.get("raw_record_count"):
        raise ValueError(f"Raw record count mismatch: pages={raw_count}, metadata={collection.get('raw_record_count')}")

    start = int(collection["window_start_unix"])
    end = int(collection["window_end_unix"])
    if end - start != 86400:
        raise ValueError("Collection window is not exactly 24 hours")

    arrivals = collection.get("arrivals")
    if not isinstance(arrivals, list):
        raise ValueError("Filtered arrivals is not a list")
    for item in arrivals:
        flight = item.get("flight")
        stamp = actual_arrival(flight or {})
        if stamp is None or stamp != item.get("actual_arrival_unix"):
            raise ValueError("Arrival record has missing or inconsistent actual-arrival timestamp")
        if not start <= stamp <= end:
            raise ValueError("Arrival record falls outside the 24-hour window")
    if len(arrivals) != collection.get("actual_arrival_record_count"):
        raise ValueError("Filtered arrival count does not match metadata")


def atomic_write(path: pathlib.Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_name, path)
    except Exception:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass
        raise


def json_bytes(value: dict) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def merge_coverage_intervals(intervals: list, start: int, end: int) -> list:
    """Merge overlapping or adjacent Unix-time coverage intervals."""
    values = []
    for item in intervals:
        if isinstance(item, dict):
            left, right = int(item["start_unix"]), int(item["end_unix"])
        else:
            left, right = int(item[0]), int(item[1])
        if right > left:
            values.append((left, right))
    if end > start:
        values.append((start, end))
    values.sort()
    merged = []
    for left, right in values:
        if merged and left <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], right))
        else:
            merged.append((left, right))
    return [{"start_unix": left, "end_unix": right} for left, right in merged]


def coverage_is_full(intervals: list, day_start: int, day_end: int) -> bool:
    return any(int(item["start_unix"]) <= day_start and int(item["end_unix"]) >= day_end
               for item in intervals)


def t1_source_is_eligible(daily: dict, now: dt.datetime | None = None) -> bool:
    """Allow yesterday's daily file as a T-1 source only after 08:00 and full coverage."""
    try:
        arrival_day = dt.date.fromisoformat(daily["arrival_date"])
    except (KeyError, TypeError, ValueError):
        return False
    local_now = now or dt.datetime.now(TZ)
    if local_now.tzinfo is None:
        local_now = local_now.replace(tzinfo=TZ)
    # This gate is specifically for yesterday, never an older or future file.
    if arrival_day != local_now.astimezone(TZ).date() - dt.timedelta(days=1):
        return False
    eligible_after = dt.datetime.combine(
        arrival_day + dt.timedelta(days=1), dt.time(8, 0), tzinfo=TZ
    )
    if local_now.astimezone(TZ) < eligible_after:
        return False
    if daily.get("coverage") != "full":
        return False
    day_start = int(dt.datetime.combine(arrival_day, dt.time.min, tzinfo=TZ).timestamp())
    day_end = day_start + 86400
    intervals = daily.get("coverage_intervals")
    if not isinstance(intervals, list):
        return False
    return coverage_is_full(intervals, day_start, day_end)


def normalize_airline_name(value):
    if not isinstance(value, str):
        return value
    # FR24 occasionally omits the closing parenthesis on livery labels.
    if value.count("(") > value.count(")"):
        value += ")" * (value.count("(") - value.count(")"))
    return value


def archive_collection(
    collection: dict,
    archive_root: pathlib.Path,
    raw_output_dir: pathlib.Path | None = None,
) -> dict:
    validate_collection(collection)
    captured = int(collection["window_end_unix"])
    captured_local = dt.datetime.fromtimestamp(captured, TZ)
    stamp = captured_local.strftime("%Y%m%dT%H%M%S")
    raw_asset_name = f"CAN-{stamp}.json.gz"
    raw_release_tag = f"fr24-raw-{captured_local:%Y-%m}"
    if raw_output_dir is None:
        raw_rel = pathlib.Path("raw") / captured_local.strftime("%Y/%m/%d") / raw_asset_name
        raw_path = archive_root / raw_rel
        raw_reference = raw_rel.as_posix()
    else:
        raw_rel = pathlib.Path(raw_asset_name)
        raw_path = raw_output_dir / raw_rel
        raw_reference = raw_asset_name
    raw_payload = json.dumps(collection, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    atomic_write(raw_path, gzip.compress(raw_payload, compresslevel=9, mtime=0))

    grouped = {}
    for item in collection["arrivals"]:
        flight = item["flight"]
        arrival_ts = int(item["actual_arrival_unix"])
        arrival_day = dt.datetime.fromtimestamp(arrival_ts, TZ).strftime("%Y-%m-%d")
        grouped.setdefault(arrival_day, []).append((flight, arrival_ts, int(item["page"])))

    touched_dates = set(grouped)
    inserted = 0
    updated = 0
    for arrival_day, items in grouped.items():
        daily_path = archive_root / "arrivals" / arrival_day[:4] / arrival_day[5:7] / f"{arrival_day}.json"
        if daily_path.exists():
            daily = json.loads(daily_path.read_text(encoding="utf-8"))
        else:
            daily = {
                "schema_version": 1,
                "airport": "CAN",
                "timezone": "Asia/Shanghai",
                "arrival_date": arrival_day,
                "records": {},
            }
        records = daily.setdefault("records", {})
        for flight, arrival_ts, page in items:
            key = record_key(flight)
            previous = records.get(key)
            entry = {
                "record_key": key,
                "actual_arrival_unix": arrival_ts,
                **normalized_arrival(flight, page, collection["captured_at"], raw_reference, raw_release_tag),
                "first_seen_at": previous.get("first_seen_at") if previous else collection["captured_at"],
            }
            if previous:
                updated += 1
            else:
                inserted += 1
            records[key] = entry
        daily["record_count"] = len(records)
        daily["updated_at"] = collection["captured_at"]
        atomic_write(daily_path, json_bytes(daily))

    # Record the actual time coverage contributed by every complete 24-hour
    # capture. Intervals are clipped to each local calendar day and merged so
    # a day is "full" only when every second from midnight to midnight is covered.
    arrivals_dir = archive_root / "arrivals"
    daily_files = sorted(arrivals_dir.glob("*/*/*.json")) if arrivals_dir.exists() else []
    window_start = int(collection["window_start_unix"])
    window_end = int(collection["window_end_unix"])
    for daily_path in daily_files:
        daily = json.loads(daily_path.read_text(encoding="utf-8"))
        day = dt.datetime.strptime(daily["arrival_date"], "%Y-%m-%d").replace(tzinfo=TZ)
        day_start = int(day.timestamp())
        day_end = day_start + 86400
        clipped_start = max(window_start, day_start)
        clipped_end = min(window_end, day_end)
        if clipped_end <= clipped_start:
            continue
        intervals = merge_coverage_intervals(
            daily.get("coverage_intervals", []), clipped_start, clipped_end
        )
        daily["coverage_intervals"] = intervals
        first_capture = daily.get("first_capture_at")
        if not first_capture or collection["captured_at"] < first_capture:
            daily["first_capture_at"] = collection["captured_at"]
        daily["coverage"] = "full" if coverage_is_full(intervals, day_start, day_end) else "partial"
        atomic_write(daily_path, json_bytes(daily))

    # Rebuild a small manifest only after all data files and coverage metadata
    # have been written.
    daily_files = sorted(arrivals_dir.glob("*/*/*.json")) if arrivals_dir.exists() else []
    manifest = {
        "schema_version": 1,
        "airport": "CAN",
        "timezone": "Asia/Shanghai",
        "generated_at": collection["captured_at"],
        "arrival_days": [
            {
                "date": json.loads(path.read_text(encoding="utf-8"))["arrival_date"],
                "path": path.relative_to(archive_root).as_posix(),
                "record_count": json.loads(path.read_text(encoding="utf-8"))["record_count"],
                "coverage": json.loads(path.read_text(encoding="utf-8")).get("coverage", "partial"),
                "first_capture_at": json.loads(path.read_text(encoding="utf-8")).get("first_capture_at"),
            }
            for path in daily_files
        ],
        "raw_capture": raw_reference,
        "raw_release_tag": raw_release_tag if raw_output_dir is not None else None,
    }
    atomic_write(archive_root / "manifest.json", json_bytes(manifest))

    # Stable public entry point: consumers fetch this one file to discover all
    # daily partitions without downloading the entire archive.
    history_index = {
        "schema_version": 1,
        "name": "广州白云机场历史到达航班数据",
        "airport": "CAN",
        "timezone": "Asia/Shanghai",
        "last_updated": collection["captured_at"],
        "total_records": sum(item["record_count"] for item in manifest["arrival_days"]),
        "data_format": "daily_json",
        "days": [
            {
                "date": item["date"],
                "record_count": item["record_count"],
                "file": item["path"],
                "coverage": item["coverage"],
                "first_capture_at": item["first_capture_at"],
            }
            for item in manifest["arrival_days"]
        ],
    }
    atomic_write(archive_root / "history-arrivals.json", json_bytes(history_index))
    return {
        "raw_archive": raw_reference,
        "raw_archive_path": str(raw_path),
        "raw_release_tag": raw_release_tag,
        "arrival_days_touched": sorted(touched_dates),
        "arrival_records_in_capture": len(collection["arrivals"]),
        "new_records": inserted,
        "updated_records": updated,
        "manifest": "manifest.json",
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--archive-root", default="rolling-archive")
    parser.add_argument("--raw-output-dir", default=None)
    args = parser.parse_args()
    collection = json.loads(pathlib.Path(args.input).read_text(encoding="utf-8"))
    raw_output_dir = pathlib.Path(args.raw_output_dir) if args.raw_output_dir else None
    result = archive_collection(collection, pathlib.Path(args.archive_root), raw_output_dir)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
