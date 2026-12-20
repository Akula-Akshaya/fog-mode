"""Tests for stale-data handling, structured logs, and the stale flag in the API."""

import io
import json
import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
os.environ.setdefault("AWS_DEFAULT_REGION", "ap-south-1")
os.environ.setdefault("TABLE_NAME", "fog-mode-watches-test")
os.environ.setdefault("ADMIN_KEY", "test-admin-key-0123456789")

import api  # noqa: E402
import fog  # noqa: E402
from log import log_event  # noqa: E402

NOW = datetime(2026, 12, 20, 3, 0, tzinfo=timezone.utc)


class ForecastAgeTests(unittest.TestCase):
    def test_recent_check_is_fresh(self):
        checked = (NOW - timedelta(minutes=10)).isoformat()
        self.assertEqual(fog.forecast_age(checked, NOW), {"forecastAgeMinutes": 10, "isStale": False})

    def test_check_older_than_threshold_is_stale(self):
        checked = (NOW - timedelta(minutes=fog.STALE_AFTER_MINUTES + 1)).isoformat()
        result = fog.forecast_age(checked, NOW)
        self.assertTrue(result["isStale"])
        self.assertEqual(result["forecastAgeMinutes"], fog.STALE_AFTER_MINUTES + 1)

    def test_exactly_at_threshold_is_not_stale(self):
        checked = (NOW - timedelta(minutes=fog.STALE_AFTER_MINUTES)).isoformat()
        self.assertFalse(fog.forecast_age(checked, NOW)["isStale"])

    def test_never_checked_is_stale_with_unknown_age(self):
        self.assertEqual(fog.forecast_age(None, NOW), {"forecastAgeMinutes": None, "isStale": True})

    def test_naive_timestamp_is_treated_as_utc(self):
        checked = (NOW - timedelta(minutes=5)).replace(tzinfo=None).isoformat()
        self.assertEqual(fog.forecast_age(checked, NOW)["forecastAgeMinutes"], 5)

    def test_future_timestamp_does_not_give_negative_age(self):
        checked = (NOW + timedelta(minutes=5)).isoformat()
        self.assertEqual(fog.forecast_age(checked, NOW)["forecastAgeMinutes"], 0)


class StructuredLogTests(unittest.TestCase):
    def test_writes_one_json_object_per_line(self):
        buffer = io.StringIO()
        log_event("alert_sent", stream=buffer, routeId="abc", subject="Fog Watch")
        line = buffer.getvalue().strip()
        self.assertNotIn("\n", line)
        record = json.loads(line)
        self.assertEqual(record["event"], "alert_sent")
        self.assertEqual(record["level"], "INFO")
        self.assertEqual(record["routeId"], "abc")
        self.assertIn("ts", record)

    def test_non_json_values_are_serialised_safely(self):
        buffer = io.StringIO()
        log_event("x", stream=buffer, value=datetime(2026, 1, 1))
        self.assertEqual(json.loads(buffer.getvalue())["value"], "2026-01-01 00:00:00")


class ApiStaleFlagTests(unittest.TestCase):
    def test_list_marks_old_forecasts_stale(self):
        table = mock.MagicMock()
        old = (datetime.now(timezone.utc) - timedelta(hours=3)).isoformat()
        fresh = datetime.now(timezone.utc).isoformat()
        table.scan.return_value = {"Items": [
            {"routeId": "a", "label": "Old", "createdAt": "1", "checkedAt": old},
            {"routeId": "b", "label": "Fresh", "createdAt": "2", "checkedAt": fresh},
        ]}
        with mock.patch.object(api, "_table", table):
            body = json.loads(api.handler({"requestContext": {"http": {"method": "GET"}}, "rawPath": "/api/watches"}, None)["body"])
        by_label = {w["label"]: w for w in body["watches"]}
        self.assertTrue(by_label["Old"]["isStale"])
        self.assertFalse(by_label["Fresh"]["isStale"])
        self.assertGreaterEqual(by_label["Old"]["forecastAgeMinutes"], 180)


if __name__ == "__main__":
    unittest.main()
