#!/usr/bin/env python3
"""Rebuild the stable filtered CAN arrivals JSON from archived lightweight snapshots."""
from __future__ import annotations
import datetime as dt
import json
import pathlib
from zoneinfo import ZoneInfo

ROOT = pathlib.Path(__file__).resolve().parents[1]
TZ = ZoneInfo("Asia/Shanghai")


def nested(obj, *keys):
    for key in keys:
        if not isinstance(obj, dict):
            return None
        obj = obj.get(key)
    return obj


def main():
    now = dt.datetime.now(TZ)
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

    print(json.dumps({
        "output": "web-data/airline-parentheses.json",
        "generated_at": filtered_feed["generated_at"],
        "total_count": filtered_feed["total_count"],
        "counts": {key: bucket["count"] for key, bucket in buckets.items()},
        "source_snapshots": len(source_snapshots),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
