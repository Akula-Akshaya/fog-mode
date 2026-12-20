"""Tests for stale-data handling, structured logs, and the stale flag in the API."""

import io
import json
import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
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


class WatchListPrivacyTests(unittest.TestCase):
    """The public list must not reveal coordinates or internal alert text."""

    def setUp(self):
        self.table = mock.MagicMock()
        self.table.scan.return_value = {"Items": [{
            "routeId": "123e4567-e89b-12d3-a456-426614174000",
            "label": "Home", "latitude": Decimal("28.61"), "longitude": Decimal("77.23"),
            "thresholdMeters": Decimal("1000"), "status": "risk", "atRisk": True,
            "createdAt": "2026-12-20T00:00:00+00:00", "checkedAt": "2026-12-20T00:00:00+00:00",
            "pendingAlert": {"subject": "x", "body": "near Home at 28.61,77.23"},
            "lockOwner": "abc", "lockUntil": "2026-12-20T00:05:00+00:00", "lastAlertAt": "t",
        }]}

    def list_as(self, key):
        headers = {"x-admin-key": key} if key else {}
        event = {"requestContext": {"http": {"method": "GET"}}, "rawPath": "/api/watches", "headers": headers}
        with mock.patch.object(api, "_table", self.table):
            return json.loads(api.handler(event, None)["body"])

    def test_public_view_hides_coordinates_and_internal_fields(self):
        body = self.list_as(key=None)
        self.assertEqual(body["scope"], "public")
        watch = body["watches"][0]
        for hidden in ("latitude", "longitude", "pendingAlert", "lockOwner", "lockUntil", "lastAlertAt"):
            self.assertNotIn(hidden, watch)
        self.assertEqual(watch["label"], "Home")
        self.assertTrue(watch["atRisk"])
        self.assertIn("routeId", watch, "the page needs the id to address a delete")

    def test_admin_view_includes_coordinates_but_never_internal_fields(self):
        body = self.list_as(key="test-admin-key-0123456789")
        self.assertEqual(body["scope"], "admin")
        watch = body["watches"][0]
        self.assertIn("latitude", watch)
        self.assertIn("longitude", watch)
        for hidden in ("pendingAlert", "lockOwner", "lockUntil", "lastAlertAt"):
            self.assertNotIn(hidden, watch)

    def test_wrong_key_gets_the_public_view(self):
        body = self.list_as(key="not-the-right-key-000000")
        self.assertEqual(body["scope"], "public")
        self.assertNotIn("latitude", body["watches"][0])


class DuplicateAndKeyTests(unittest.TestCase):
    """A place can only be on the list once, and writes need the owner key."""

    KEY = "k" * 20

    def setUp(self):
        self.table = mock.MagicMock()
        self.table.scan.return_value = {"Items": [{
            "routeId": "123e4567-e89b-12d3-a456-426614174000", "label": "Home",
            "latitude": Decimal("28.61"), "longitude": Decimal("77.23"), "thresholdMeters": Decimal("1000"),
        }]}
        self.env = mock.patch.dict(os.environ, {"ADMIN_KEY": self.KEY})
        self.env.start()

    def tearDown(self):
        self.env.stop()

    def create(self, lat, lon, key=KEY):
        headers = {"x-admin-key": key} if key else {}
        body = json.dumps({"label": "Work", "latitude": lat, "longitude": lon, "thresholdMeters": 1000})
        event = {"requestContext": {"http": {"method": "POST"}}, "rawPath": "/api/watches",
                 "headers": headers, "body": body}
        with mock.patch.object(api, "_table", self.table):
            return api.handler(event, None)

    def test_same_place_is_rejected_with_409(self):
        res = self.create(28.61, 77.23)
        self.assertEqual(res["statusCode"], 409)
        self.assertIn("already on your list", json.loads(res["body"])["error"])
        self.table.put_item.assert_not_called()

    def test_place_within_rounding_of_same_point_is_rejected(self):
        self.assertEqual(self.create(28.610000001, 77.2300000001)["statusCode"], 409)

    def test_a_different_place_is_accepted(self):
        self.assertEqual(self.create(28.6150, 77.2300)["statusCode"], 201)
        self.table.put_item.assert_called_once()

    def test_wrong_or_missing_key_is_refused_and_writes_nothing(self):
        for key in ("wrong", None):
            res = self.create(19.07, 72.88, key=key)
            self.assertEqual(res["statusCode"], 401, key)
        self.table.put_item.assert_not_called()

    def test_key_is_not_echoed_in_responses(self):
        res = self.create(19.07, 72.88, key="wrong")
        self.assertNotIn("wrong", res["body"])
        res = self.create(19.07, 72.88)
        self.assertNotIn(self.KEY, res["body"])


class AssetRouteTests(unittest.TestCase):
    def test_allowed_image_is_served_as_base64_jpeg(self):
        res = api._asset("fog-winter-road.jpg")
        self.assertEqual(res["statusCode"], 200)
        self.assertEqual(res["headers"]["Content-Type"], "image/jpeg")
        self.assertTrue(res["isBase64Encoded"])
        self.assertTrue(res["body"])

    def test_unknown_or_traversal_names_are_not_found(self):
        for name in ["../template.yaml", "index.html", "..%2Fsecret", "fog-winter-road.jpg/../../x"]:
            self.assertEqual(api._asset(name)["statusCode"], 404, name)


if __name__ == "__main__":
    unittest.main()
