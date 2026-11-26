"""Tests that do not require network access."""
import unittest
from datetime import date
from src.pipeline import transform_requests, transform_weather


class TransformTests(unittest.TestCase):
    def test_service_request_flags_and_dedup(self):
        rows = [
            {"unique_key": "123", "created_date": "2026-10-01T12:00:00", "closed_date": "2026-10-02T12:00:00", "borough": "Bronx", "status": "Closed", "complaint_type": "Street Light Condition"},
            {"unique_key": "123", "created_date": "2026-10-01T12:00:00", "closed_date": "2026-10-02T12:00:00", "borough": "Bronx", "status": "Closed", "complaint_type": "Street Light Condition"},
            {"unique_key": "456", "created_date": "2026-10-01T12:00:00", "borough": "Queens", "status": "In Progress", "complaint_type": "Traffic Signal Condition"},
        ]
        df = transform_requests(rows, date(2026, 10, 12))
        self.assertEqual(len(df), 2)
        self.assertEqual(int(df["closed_flag"].sum()), 1)
        self.assertEqual(int(df["open_flag"].sum()), 1)
        self.assertEqual(int(df["within_7d_flag"].sum()), 1)
        self.assertEqual(int(df["open_over_7d_flag"].sum()), 1)
        self.assertAlmostEqual(float(df.loc[df["request_id"] == "123", "resolution_hours"].iloc[0]), 24)

    def test_weather(self):
        payload = {"daily": {"time": ["2026-10-01", "2026-10-02"], "precipitation_sum": [0.1, 5.3], "temperature_2m_max": [22.0, 21.0]}}
        df = transform_weather(payload)
        self.assertEqual(df["rainy_day_flag"].tolist(), [0, 1])


if __name__ == "__main__":
    unittest.main()
