import gzip
import json
import tempfile
import unittest
from pathlib import Path

from scripts.archive_rolling_24h import archive_collection, validate_collection


def sample_collection(captured_at="2026-12-28T12:00:00+08:00", capture_ts=1798430400):
    arrival_ts = capture_ts - 600
    flight = {
        "id": "fr24-flight-123",
        "flight": {"time": {"real": {"arrival": arrival_ts}}},
        "airline": {"name": "Example Air"},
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
    def test_rejects_incomplete_pagination(self):
        collection = sample_collection()
        collection["pagination_complete"] = False
        with self.assertRaisesRegex(ValueError, "not marked complete"):
            validate_collection(collection)

    def test_rejects_out_of_window_arrival(self):
        collection = sample_collection()
        collection["arrivals"][0]["actual_arrival_unix"] = collection["window_start_unix"] - 1
        with self.assertRaisesRegex(ValueError, "outside the 24-hour window"):
            validate_collection(collection)

    def test_archives_raw_and_deduplicates_arrivals(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            first = sample_collection()
            first_result = archive_collection(first, root)
            self.assertEqual(first_result["new_records"], 1)
            raw_path = root / first_result["raw_archive"]
            self.assertTrue(raw_path.exists())
            with gzip.open(raw_path, "rt", encoding="utf-8") as stream:
                saved = json.load(stream)
            self.assertEqual(saved["pages"][0]["payload"], first["pages"][0]["payload"])

            second = sample_collection(
                captured_at="2026-12-28T12:30:00+08:00",
                capture_ts=1798432200,
            )
            second_result = archive_collection(second, root)
            self.assertEqual(second_result["new_records"], 0)
            self.assertEqual(second_result["updated_records"], 1)

            day = __import__("datetime").datetime.fromtimestamp(
                first["arrivals"][0]["actual_arrival_unix"],
                __import__("zoneinfo").ZoneInfo("Asia/Shanghai"),
            ).strftime("%Y/%m/%d")
            daily_files = list((root / "arrivals" / day).glob("*.json"))
            self.assertEqual(len(daily_files), 1)
            daily = json.loads(daily_files[0].read_text(encoding="utf-8"))
            self.assertEqual(daily["record_count"], 1)
            record = next(iter(daily["records"].values()))
            self.assertEqual(record["first_seen_at"], first["captured_at"])
            self.assertEqual(record["last_seen_at"], second["captured_at"])
            self.assertTrue((root / "manifest.json").exists())


if __name__ == "__main__":
    unittest.main()
