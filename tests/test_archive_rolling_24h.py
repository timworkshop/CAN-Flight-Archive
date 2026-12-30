import datetime as dt
import gzip
import json
import tempfile
import unittest
from pathlib import Path
from zoneinfo import ZoneInfo

from scripts.archive_rolling_24h import (
    archive_collection, validate_collection, normalize_airline_name,
    merge_coverage_intervals, coverage_is_full, record_key,
    t1_source_is_eligible,
)


def sample_collection(captured_at="2026-12-28T12:00:00+08:00", capture_ts=1798430400):
    arrival_ts = capture_ts - 600
    # Match the actual FR24 schedule-row envelope: the flight details
    # (including airline, aircraft, status and times) live inside flight.
    flight = {
        "flight": {
            "identification": {
                "id": "fr24-flight-123",
                "number": {"default": "EX123"},
                "callsign": "EXA123",
            },
            "status": {
                "text": "Landed 12:00",
                "generic": {"status": {"text": "landed"}},
            },
            "aircraft": {
                "model": {"code": "A320", "text": "Airbus A320"},
                "registration": "B-TEST",
            },
            "airline": {
                "name": "Example Air",
                "code": {"iata": "EX", "icao": "EXA"},
            },
            "airport": {"origin": {"code": {"iata": "PEK", "icao": "ZBAA"}}},
            "time": {
                "scheduled": {"arrival": arrival_ts - 300},
                "estimated": {"arrival": None},
                "real": {"arrival": arrival_ts},
            },
        }
    }
    payload = {
        "result": {"response": {"airport": {"pluginData": {
            "schedule": {"arrivals": {
                "page": {"current": 1, "total": 1},
                "data": [flight],
            }}
        }}}}
    }
    return {
        "schema_version": 1,
        "source": "FR24 airport schedule API",
        "airport": "CAN",
        "mode": "arrivals",
        "timezone": "Asia/Shanghai",
        "captured_at": captured_at,
        "window_start_unix": capture_ts - 86400,
        "window_end_unix": capture_ts,
        "page_total_reported": 1,
        "page_count_fetched": 1,
        "http_statuses": [200],
        "raw_record_count": 1,
        "actual_arrival_record_count": 1,
        "pagination_complete": True,
        "pages": [{
            "requested_page": 1,
            "http_status": 200,
            "payload": payload,
        }],
        "arrivals": [{
            "page": 1,
            "actual_arrival_unix": arrival_ts,
            "flight": flight,
        }],
    }


class RollingArchiveTests(unittest.TestCase):
    def test_coverage_intervals_require_contiguous_full_calendar_day(self):
        day_start = 1798416000
        intervals = merge_coverage_intervals([], day_start, day_start + 12 * 3600)
        intervals = merge_coverage_intervals(intervals, day_start + 12 * 3600, day_start + 86400)
        self.assertTrue(coverage_is_full(intervals, day_start, day_start + 86400))
        gap = merge_coverage_intervals([], day_start, day_start + 10)
        gap = merge_coverage_intervals(gap, day_start + 11, day_start + 86400)
        self.assertFalse(coverage_is_full(gap, day_start, day_start + 86400))

    def test_t1_source_waits_until_0800_and_requires_full_coverage(self):
        tz = ZoneInfo("Asia/Shanghai")
        day_start = int(dt.datetime(2026, 12, 28, tzinfo=tz).timestamp())
        day_end = day_start + 86400
        daily = {
            "arrival_date": "2026-12-28",
            "coverage": "full",
            "coverage_intervals": [{"start_unix": day_start, "end_unix": day_end}],
        }
        self.assertFalse(t1_source_is_eligible(
            daily, dt.datetime(2026, 12, 29, 7, 59, tzinfo=tz)
        ))
        self.assertTrue(t1_source_is_eligible(
            daily, dt.datetime(2026, 12, 29, 8, 0, tzinfo=tz)
        ))
        partial = dict(daily, coverage="partial")
        self.assertFalse(t1_source_is_eligible(
            partial, dt.datetime(2026, 12, 29, 9, 0, tzinfo=tz)
        ))
        gap = dict(daily, coverage_intervals=[
            {"start_unix": day_start, "end_unix": day_end - 1}
        ])
        self.assertFalse(t1_source_is_eligible(
            gap, dt.datetime(2026, 12, 29, 9, 0, tzinfo=tz)
        ))
        self.assertFalse(t1_source_is_eligible(
            daily, dt.datetime(2026, 12, 30, 9, 0, tzinfo=tz)
        ))

    def test_fallback_record_key_survives_mutable_metadata_and_six_captures(self):
        tz = ZoneInfo("Asia/Shanghai")
        base_capture = int(dt.datetime(2026, 12, 28, 12, 0, tzinfo=tz).timestamp())
        fixed_arrival = base_capture - 600
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive_root = root / "archive"
            raw_output_dir = root / "raw"
            for i in range(6):
                capture_ts = base_capture + i * 4 * 3600
                captured_at = dt.datetime.fromtimestamp(capture_ts, tz).isoformat()
                collection = sample_collection(captured_at=captured_at, capture_ts=capture_ts)
                flight = collection["arrivals"][0]["flight"]
                ident = flight["flight"]["identification"]
                ident.pop("id", None)
                ident.pop("row", None)
                flight["flight"]["time"]["real"]["arrival"] = fixed_arrival
                flight["flight"]["time"]["scheduled"]["arrival"] = fixed_arrival - 300
                collection["arrivals"][0]["actual_arrival_unix"] = fixed_arrival
                flight["flight"]["aircraft"]["registration"] = f"B-TEST{i}"
                flight["flight"]["status"]["text"] = f"Landed update {i}"
                result = archive_collection(collection, archive_root, raw_output_dir)
                self.assertEqual(result["new_records"], 1 if i == 0 else 0)
                self.assertEqual(result["updated_records"], 0 if i == 0 else 1)

            daily_path = archive_root / "arrivals/2026/12/2026-12-28.json"
            daily = json.loads(daily_path.read_text(encoding="utf-8"))
            self.assertEqual(daily["record_count"], 1)
            self.assertEqual(len(daily["records"]), 1)
            history = json.loads((archive_root / "history-arrivals.json").read_text(encoding="utf-8"))
            self.assertEqual(history["total_records"], 1)

    def test_next_day_capture_assigns_late_night_arrival_to_previous_day(self):
        tz = ZoneInfo("Asia/Shanghai")
        capture_ts = int(dt.datetime(2026, 12, 30, 0, 17, tzinfo=tz).timestamp())
        arrival_ts = int(dt.datetime(2026, 12, 29, 23, 59, tzinfo=tz).timestamp())
        captured_at = dt.datetime.fromtimestamp(capture_ts, tz).isoformat()
        collection = sample_collection(captured_at=captured_at, capture_ts=capture_ts)
        flight = collection["arrivals"][0]["flight"]
        flight["flight"]["time"]["real"]["arrival"] = arrival_ts
        flight["flight"]["time"]["scheduled"]["arrival"] = arrival_ts - 300
        collection["arrivals"][0]["actual_arrival_unix"] = arrival_ts

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive_root = root / "archive"
            result = archive_collection(collection, archive_root, root / "raw")
            self.assertEqual(result["arrival_days_touched"], ["2026-12-29"])
            previous_day = archive_root / "arrivals/2026/12/2026-12-29.json"
            next_day = archive_root / "arrivals/2026/12/2026-12-30.json"
            self.assertTrue(previous_day.exists())
            self.assertFalse(next_day.exists())
            daily = json.loads(previous_day.read_text(encoding="utf-8"))
            self.assertEqual(daily["record_count"], 1)
            self.assertEqual(next(iter(daily["records"].values()))["actual_arrival_unix"], arrival_ts)

    def test_normalizes_missing_closing_livery_parenthesis(self):
        self.assertEqual(
            normalize_airline_name("China Eastern Airlines (SkyTeam Livery"),
            "China Eastern Airlines (SkyTeam Livery)",
        )
        self.assertEqual(normalize_airline_name("China Eastern Airlines"), "China Eastern Airlines")

    def test_rejects_incomplete_pagination(self):
        collection = sample_collection()
        collection["pagination_complete"] = False
        with self.assertRaisesRegex(ValueError, "not marked complete"):
            validate_collection(collection)

    def test_rejects_out_of_window_arrival(self):
        collection = sample_collection()
        outside = collection["window_start_unix"] - 1
        collection["arrivals"][0]["actual_arrival_unix"] = outside
        collection["arrivals"][0]["flight"]["flight"]["time"]["real"]["arrival"] = outside
        with self.assertRaisesRegex(ValueError, "outside the 24-hour window"):
            validate_collection(collection)

    def test_archives_raw_and_deduplicates_arrivals(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            first = sample_collection()
            archive_root = root / "archive"
            raw_output_dir = root / "raw-output"
            first_result = archive_collection(first, archive_root, raw_output_dir)
            self.assertEqual(first_result["new_records"], 1)
            raw_path = raw_output_dir / first_result["raw_archive"]
            self.assertFalse((archive_root / "raw").exists())
            self.assertTrue(raw_path.exists())
            with gzip.open(raw_path, "rt", encoding="utf-8") as stream:
                saved = json.load(stream)
            self.assertEqual(saved["pages"][0]["payload"], first["pages"][0]["payload"])

            second = sample_collection(
                captured_at="2026-12-28T12:30:00+08:00",
                capture_ts=1798432200,
            )
            second_result = archive_collection(second, archive_root, raw_output_dir)
            self.assertEqual(second_result["new_records"], 0)
            self.assertEqual(second_result["updated_records"], 1)

            day = dt.datetime.fromtimestamp(
                first["arrivals"][0]["actual_arrival_unix"], ZoneInfo("Asia/Shanghai")
            ).strftime("%Y/%m")
            daily_files = list((archive_root / "arrivals" / day).glob("*.json"))
            self.assertEqual(len(daily_files), 1)
            daily = json.loads(daily_files[0].read_text(encoding="utf-8"))
            self.assertEqual(daily["record_count"], 1)
            self.assertEqual(daily["coverage"], "partial")
            self.assertEqual(daily["first_capture_at"], first["captured_at"])
            record = next(iter(daily["records"].values()))
            self.assertEqual(record["first_seen_at"], first["captured_at"])
            self.assertEqual(record["last_seen_at"], second["captured_at"])
            self.assertEqual(record["actual_arrival_unix"], second["arrivals"][0]["actual_arrival_unix"])
            self.assertNotIn("flight", record)
            self.assertEqual(record["source_release_tag"], "fr24-raw-2026-12")
            self.assertEqual(record["registration"], "B-TEST")
            self.assertEqual(record["airline_name"], "Example Air")
            self.assertEqual(record["airline_iata"], "EX")
            self.assertEqual(record["aircraft_model"], "Airbus A320")
            self.assertEqual(record["status"], "Landed 12:00")
            self.assertEqual(record["flight_number"], "EX123")
            self.assertEqual(record["origin_iata"], "PEK")
            self.assertTrue((archive_root / "manifest.json").exists())
            history_index = json.loads((archive_root / "history-arrivals.json").read_text(encoding="utf-8"))
            self.assertEqual(history_index["airport"], "CAN")
            self.assertEqual(history_index["total_records"], 1)
            self.assertEqual(history_index["days"][0]["record_count"], 1)
            self.assertEqual(history_index["days"][0]["coverage"], "partial")
            self.assertEqual(history_index["days"][0]["first_capture_at"], first["captured_at"])
            self.assertEqual(history_index["days"][0]["file"], "arrivals/2026/12/2026-12-28.json")
            self.assertEqual(history_index["last_updated"], second["captured_at"])
            self.assertEqual(second_result["raw_release_tag"], "fr24-raw-2026-12")


if __name__ == "__main__":
    unittest.main()
