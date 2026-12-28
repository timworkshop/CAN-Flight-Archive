import unittest

from scripts.collect_rolling_24h import actual_arrival_timestamp, WINDOW_SECONDS


class Rolling24hTests(unittest.TestCase):
    def test_actual_arrival_timestamp(self):
        flight = {"flight": {"time": {"real": {"arrival": 1234567890}}}}
        self.assertEqual(actual_arrival_timestamp(flight), 1234567890)

    def test_missing_actual_arrival_is_not_inferred(self):
        flight = {"flight": {"time": {"scheduled": {"arrival": 123}, "real": {"arrival": None}}}}
        self.assertIsNone(actual_arrival_timestamp(flight))

    def test_window_is_exactly_24_hours(self):
        self.assertEqual(WINDOW_SECONDS, 86400)


if __name__ == "__main__":
    unittest.main()
