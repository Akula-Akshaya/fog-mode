import json
import os
import sys
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from unittest import mock

SRC = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC))
os.environ.setdefault("TABLE_NAME", "fog-mode-watches-test")
os.environ.setdefault("AWS_DEFAULT_REGION", "ap-south-1")
os.environ.setdefault("AWS_ACCESS_KEY_ID", "test")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "test")

import api  # noqa: E402
import fog  # noqa: E402


class ParseWatchInputTests(unittest.TestCase):
    def valid(self, **overrides):
        body = {"label": "Home", "latitude": 12.9, "longitude": 77.6}
        body.update(overrides)
        return body

    def test_accepts_valid_input_and_defaults_threshold(self):
        data = fog.parse_watch_input(self.valid())
        self.assertEqual(data["label"], "Home")
        self.assertEqual(data["thresholdMeters"], fog.DEFAULT_THRESHOLD_M)

    def test_trims_label(self):
        self.assertEqual(fog.parse_watch_input(self.valid(label="  Office  "))["label"], "Office")

    def test_rejects_blank_label(self):
        with self.assertRaises(fog.ValidationError):
            fog.parse_watch_input(self.valid(label="   "))

    def test_rejects_long_label(self):
        with self.assertRaises(fog.ValidationError):
            fog.parse_watch_input(self.valid(label="x" * (fog.MAX_LABEL_LENGTH + 1)))

    def test_rejects_out_of_range_coordinates(self):
        with self.assertRaises(fog.ValidationError):
            fog.parse_watch_input(self.valid(latitude=91))
        with self.assertRaises(fog.ValidationError):
            fog.parse_watch_input(self.valid(longitude=-181))

    def test_rejects_non_numeric_and_boolean_values(self):
        with self.assertRaises(fog.ValidationError):
            fog.parse_watch_input(self.valid(latitude="north"))
        with self.assertRaises(fog.ValidationError):
            fog.parse_watch_input(self.valid(latitude=True))

    def test_rejects_nan(self):
        with self.assertRaises(fog.ValidationError):
            fog.parse_watch_input(self.valid(latitude=float("nan")))

    def test_rejects_threshold_out_of_range(self):
        with self.assertRaises(fog.ValidationError):
            fog.parse_watch_input(self.valid(thresholdMeters=50))

    def test_rejects_non_object_body(self):
        with self.assertRaises(fog.ValidationError):
            fog.parse_watch_input(["not", "an", "object"])


class AssessVisibilityTests(unittest.TestCase):
    NOW = datetime(2026, 12, 20, 2, 30, tzinfo=timezone.utc)

    def test_flags_risk_when_visibility_drops_below_threshold(self):
        times = ["2026-12-20T02:00", "2026-12-20T03:00", "2026-12-20T04:00"]
        vis = [8000.0, 600.0, 5000.0]
        result = fog.assess_visibility(times, vis, self.NOW, threshold_m=1000)
        self.assertTrue(result["atRisk"])
        self.assertEqual(result["worstVisibilityM"], 600.0)
        self.assertEqual(result["worstAt"], "2026-12-20T03:00")

    def test_clear_when_visibility_stays_above_threshold(self):
        times = ["2026-12-20T02:00", "2026-12-20T03:00"]
        result = fog.assess_visibility(times, [5000.0, 3000.0], self.NOW, threshold_m=1000)
        self.assertFalse(result["atRisk"])

    def test_ignores_hours_outside_horizon(self):
        times = ["2026-12-20T01:00", "2026-12-20T20:00"]
        result = fog.assess_visibility(times, [100.0, 100.0], self.NOW, threshold_m=1000)
        self.assertFalse(result["atRisk"])
        self.assertIsNone(result["worstVisibilityM"])

    def test_skips_missing_values(self):
        times = ["2026-12-20T02:00", "2026-12-20T03:00"]
        result = fog.assess_visibility(times, [None, 9000.0], self.NOW, threshold_m=1000)
        self.assertFalse(result["atRisk"])
        self.assertEqual(result["worstVisibilityM"], 9000.0)

    def test_threshold_is_strict(self):
        times = ["2026-12-20T02:00"]
        result = fog.assess_visibility(times, [1000.0], self.NOW, threshold_m=1000)
        self.assertFalse(result["atRisk"])


class NoDataAndTimelineTests(unittest.TestCase):
    NOW = datetime(2026, 12, 20, 2, 30, tzinfo=timezone.utc)

    def test_no_values_in_window_is_no_data_not_clear(self):
        result = fog.assess_visibility(["2026-12-20T02:00"], [None], self.NOW, threshold_m=1000)
        self.assertEqual(result["status"], fog.STATUS_NO_DATA)
        self.assertFalse(result["atRisk"])

    def test_status_values(self):
        times = ["2026-12-20T02:00"]
        self.assertEqual(fog.assess_visibility(times, [300.0], self.NOW, 1000)["status"], fog.STATUS_RISK)
        self.assertEqual(fog.assess_visibility(times, [5000.0], self.NOW, 1000)["status"], fog.STATUS_CLEAR)

    def test_timeline_keeps_only_horizon_hours_in_order(self):
        times = ["2026-12-20T01:00", "2026-12-20T02:00", "2026-12-20T03:00", "2026-12-20T09:00"]
        values = [100.0, 800.0, None, 900.0]
        timeline = fog.build_timeline(times, values, self.NOW)
        self.assertEqual([p["time"] for p in timeline], ["2026-12-20T02:00", "2026-12-20T03:00"])
        self.assertIsNone(timeline[1]["visibilityM"])

    def test_to_json_safe_handles_nested_decimals(self):
        from decimal import Decimal as D
        item = {"status": "risk", "forecast": [{"time": "t", "visibilityM": D("812.5")}], "n": D("3")}
        converted = fog.to_json_safe(item)
        self.assertEqual(converted["forecast"][0]["visibilityM"], 812.5)
        self.assertEqual(converted["n"], 3)
        json.dumps(converted)  # must not raise

    def test_fetch_pads_partial_response_instead_of_failing(self):
        payload = {"hourly": {"time": ["2026-12-20T02:00", "2026-12-20T03:00"], "visibility": [700.0]}}
        fake = mock.MagicMock()
        fake.__enter__.return_value.read.return_value = json.dumps(payload).encode()
        with mock.patch("fog.urllib.request.urlopen", return_value=fake):
            times, vis = fog.fetch_visibility(12.9, 77.6)
        self.assertEqual(vis, [700.0, None])

    def test_fetch_handles_missing_visibility_key(self):
        fake = mock.MagicMock()
        fake.__enter__.return_value.read.return_value = json.dumps({"hourly": {"time": ["2026-12-20T02:00"]}}).encode()
        with mock.patch("fog.urllib.request.urlopen", return_value=fake):
            _, vis = fog.fetch_visibility(12.9, 77.6)
        self.assertEqual(vis, [None])


class FetchVisibilityTests(unittest.TestCase):
    def test_parses_open_meteo_response(self):
        payload = {"hourly": {"time": ["2026-12-20T02:00"], "visibility": [700.0]}}
        fake = mock.MagicMock()
        fake.__enter__.return_value.read.return_value = json.dumps(payload).encode()
        with mock.patch("fog.urllib.request.urlopen", return_value=fake):
            times, vis = fog.fetch_visibility(12.9, 77.6)
        self.assertEqual(times, ["2026-12-20T02:00"])
        self.assertEqual(vis, [700.0])


class ApiHandlerTests(unittest.TestCase):
    KEY = "test-admin-key-0123456789"

    def setUp(self):
        self.table = mock.MagicMock()
        self.table.scan.return_value = {"Items": []}
        patcher = mock.patch.object(api, "_table", self.table)
        patcher.start()
        self.addCleanup(patcher.stop)
        env = mock.patch.dict(os.environ, {"ADMIN_KEY": self.KEY})
        env.start()
        self.addCleanup(env.stop)

    def request(self, method, path, body=None, key=KEY):
        headers = {"x-admin-key": key} if key else {}
        event = {
            "requestContext": {"http": {"method": method}},
            "rawPath": path,
            "body": body,
            "headers": headers,
        }
        return api.handler(event, None)

    def test_reads_are_public(self):
        self.assertEqual(self.request("GET", "/api/watches", key=None)["statusCode"], 200)

    def test_create_without_key_is_rejected(self):
        body = json.dumps({"label": "Home", "latitude": 1, "longitude": 1})
        response = self.request("POST", "/api/watches", body, key=None)
        self.assertEqual(response["statusCode"], 401)
        self.table.put_item.assert_not_called()

    def test_create_with_wrong_key_is_rejected(self):
        body = json.dumps({"label": "Home", "latitude": 1, "longitude": 1})
        response = self.request("POST", "/api/watches", body, key="wrong-key-value-xxxx")
        self.assertEqual(response["statusCode"], 401)
        self.table.put_item.assert_not_called()

    def test_delete_without_key_is_rejected(self):
        response = self.request("DELETE", "/api/watches/123e4567-e89b-12d3-a456-426614174000", key=None)
        self.assertEqual(response["statusCode"], 401)
        self.table.delete_item.assert_not_called()

    def test_writes_fail_closed_when_admin_key_unset(self):
        with mock.patch.dict(os.environ, {"ADMIN_KEY": ""}):
            body = json.dumps({"label": "Home", "latitude": 1, "longitude": 1})
            response = self.request("POST", "/api/watches", body)
        self.assertEqual(response["statusCode"], 401)

    def test_is_admin_is_case_insensitive_on_header_name(self):
        self.assertTrue(api.is_admin({"X-Admin-Key": self.KEY}))
        self.assertFalse(api.is_admin({"X-Admin-Key": "nope"}))
        self.assertFalse(api.is_admin({}))

    def test_serves_html_at_root(self):
        response = self.request("GET", "/")
        self.assertEqual(response["statusCode"], 200)
        self.assertIn("text/html", response["headers"]["Content-Type"])

    def test_create_watch_persists_valid_input(self):
        body = json.dumps({"label": "Home", "latitude": 12.9, "longitude": 77.6})
        response = self.request("POST", "/api/watches", body)
        self.assertEqual(response["statusCode"], 201)
        self.table.put_item.assert_called_once()
        item = self.table.put_item.call_args.kwargs["Item"]
        self.assertIsInstance(item["latitude"], Decimal)

    def test_create_watch_rejects_invalid_json(self):
        response = self.request("POST", "/api/watches", "{not json")
        self.assertEqual(response["statusCode"], 400)

    def test_create_watch_rejects_when_limit_reached(self):
        self.table.scan.return_value = {"Items": [{}] * fog.MAX_WATCHES}
        body = json.dumps({"label": "Home", "latitude": 1, "longitude": 1})
        response = self.request("POST", "/api/watches", body)
        self.assertEqual(response["statusCode"], 409)
        self.table.put_item.assert_not_called()

    def test_delete_rejects_malformed_id(self):
        response = self.request("DELETE", "/api/watches/not-a-uuid")
        self.assertEqual(response["statusCode"], 400)

    def test_delete_missing_watch_returns_404(self):
        self.table.delete_item.return_value = {}
        response = self.request("DELETE", "/api/watches/123e4567-e89b-12d3-a456-426614174000")
        self.assertEqual(response["statusCode"], 404)

    def test_unknown_route_returns_404(self):
        self.assertEqual(self.request("GET", "/nope")["statusCode"], 404)


class SeverityAndWindowTests(unittest.TestCase):
    NOW = datetime(2026, 12, 20, 2, 30, tzinfo=timezone.utc)

    def test_severity_bands_follow_published_thresholds(self):
        self.assertIsNone(fog.severity_for(None))
        self.assertEqual(fog.severity_for(399.9), fog.SEVERITY_DENSE)
        self.assertEqual(fog.severity_for(400), fog.SEVERITY_REDUCED)
        self.assertEqual(fog.severity_for(999.9), fog.SEVERITY_REDUCED)
        self.assertEqual(fog.severity_for(1000), fog.SEVERITY_CLEAR)
        self.assertEqual(fog.DEFAULT_THRESHOLD_M, 1000)

    def test_risk_window_is_first_consecutive_run_below_limit(self):
        times = [f"2026-12-20T{h:02d}:00" for h in range(2, 9)]
        values = [9000.0, 700.0, 300.0, 9000.0, 500.0, 500.0, 500.0]
        window = fog.risk_window(times, values, self.NOW, 1000)
        self.assertEqual(window, {"start": "2026-12-20T03:00", "end": "2026-12-20T04:00", "lowestM": 300.0})

    def test_risk_window_is_none_when_clear_or_missing(self):
        times = ["2026-12-20T02:00", "2026-12-20T03:00"]
        self.assertIsNone(fog.risk_window(times, [5000.0, 6000.0], self.NOW, 1000))
        self.assertIsNone(fog.risk_window(times, [None, None], self.NOW, 1000))

    def test_gap_in_hours_ends_a_run(self):
        times = ["2026-12-20T02:00", "2026-12-20T03:00", "2026-12-20T05:00"]
        window = fog.risk_window(times, [300.0, 300.0, 300.0], self.NOW, 1000)
        self.assertEqual(window["end"], "2026-12-20T03:00")

    def test_fetch_requests_two_days_of_hourly_visibility(self):
        fake = mock.MagicMock()
        fake.__enter__.return_value.read.return_value = json.dumps({"hourly": {"time": [], "visibility": []}}).encode()
        with mock.patch("fog.urllib.request.urlopen", return_value=fake) as opened:
            fog.fetch_visibility(12.9, 77.6)
        self.assertIn("forecast_days=2", opened.call_args[0][0].full_url)


if __name__ == "__main__":
    unittest.main()
