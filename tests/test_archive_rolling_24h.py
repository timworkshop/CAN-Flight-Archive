import datetime as dt
import gzip
import json
import tempfile
import unittest
from pathlib import Path
from zoneinfo import ZoneInfo

from scripts.archive_rolling_24h import (
    archive_collection, validate_collection, normalize_airline_name, extract_livery_name,
    merge_coverage_intervals, coverage_is_full,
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

    def test_normalizes_missing_closing_livery_parenthesis(self):
        self.assertEqual(
            normalize_airline_name("China Eastern Airlines (SkyTeam Livery"),
            "China Eastern Airlines (SkyTeam Livery)",
        )
        self.assertEqual(normalize_airline_name("China Eastern Airlines"), "China Eastern Airlines")
        self.assertEqual(
            extract_livery_name("China Eastern Airlines (SkyTeam Livery)"),
            "SkyTeam",
        )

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
