"""Checker-level tests: the scheduled workflow with an in-memory table and fake SNS.

No AWS calls are made. These tests cover the alert lifecycle, including SNS and
DynamoDB failures, which the unit tests in test_fog.py do not reach.
"""

import os
import re
import sys
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
os.environ.setdefault("AWS_DEFAULT_REGION", "ap-south-1")

import checker  # noqa: E402

NOW = datetime(2026, 12, 20, 2, 30, tzinfo=timezone.utc)
HOURS = [f"2026-12-20T{h:02d}:00" for h in range(2, 9)]


class FakeTable:
    def __init__(self, fail_updates: bool = False):
        self.items: dict[str, dict] = {}
        self.fail_updates = fail_updates

    def add(self, route_id: str, **attrs):
        self.items[route_id] = {"routeId": route_id, **attrs}

    def scan(self, **_):
        return {"Items": [dict(i) for i in self.items.values()]}

    def update_item(self, Key, UpdateExpression, ExpressionAttributeValues, ExpressionAttributeNames=None):
        if self.fail_updates:
            raise RuntimeError("DynamoDB unavailable")
        names = ExpressionAttributeNames or {}
        item = self.items[Key["routeId"]]
        match = re.match(r"^\s*SET\s+(.*?)(\s+REMOVE\s+(.*))?$", UpdateExpression)
        set_part = match.group(1) or ""
        remove_part = match.group(3) or ""
        for part in filter(None, (p.strip() for p in set_part.split(","))):
            left, right = [x.strip() for x in part.split("=")]
            item[names.get(left, left)] = ExpressionAttributeValues[right]
        for attr in filter(None, (p.strip() for p in remove_part.split(","))):
            item.pop(attr, None)


class FakeSns:
    def __init__(self):
        self.published: list[dict] = []
        self.fail = False

    def publish(self, TopicArn, Subject, Message):  # noqa: N803
        if self.fail:
            raise RuntimeError("SNS unavailable")
        self.published.append({"Subject": Subject, "Message": Message})


def forecast(values):
    """Fetch function returning fixed hourly visibility values."""
    def fetch(lat, lon):
        return HOURS[: len(values)], values
    return fetch


def run(table, sns, fetch=None, now=NOW):
    return checker.run_check(table, sns, "arn:test", fetch or forecast([9000.0] * 7), now)


def watch(table, route_id="w1", label="Delhi", status="clear", at_risk=False, **extra):
    table.add(route_id, label=label, latitude=Decimal("28.6"), longitude=Decimal("77.2"),
              thresholdMeters=Decimal("1000"), status=status, atRisk=at_risk, **extra)


class AlertLifecycleTests(unittest.TestCase):
    def test_one_alert_when_risk_starts_and_none_while_it_continues(self):
        table, sns = FakeTable(), FakeSns()
        watch(table)
        risky = forecast([400.0] * 7)
        run(table, sns, risky)
        run(table, sns, risky)
        self.assertEqual(len(sns.published), 1)
        self.assertIn("fog risk forecast", sns.published[0]["Subject"])
        self.assertNotIn("pendingAlert", table.items["w1"])
        self.assertTrue(table.items["w1"]["atRisk"])

    def test_recovery_alert_when_risk_clears(self):
        table, sns = FakeTable(), FakeSns()
        watch(table, status="risk", at_risk=True)
        run(table, sns, forecast([9000.0] * 7))
        self.assertEqual(len(sns.published), 1)
        self.assertIn("cleared", sns.published[0]["Subject"])
        self.assertFalse(table.items["w1"]["atRisk"])

    def test_alert_says_forecast_not_observation(self):
        table, sns = FakeTable(), FakeSns()
        watch(table)
        run(table, sns, forecast([300.0] * 7))
        self.assertIn("forecast, not an observation", sns.published[0]["Message"])

    def test_missing_forecast_never_alerts_or_clears(self):
        table, sns = FakeTable(), FakeSns()
        watch(table, status="risk", at_risk=True)
        run(table, sns, forecast([None] * 7))
        self.assertEqual(sns.published, [])
        self.assertTrue(table.items["w1"]["atRisk"], "missing data must keep the last known state")
        self.assertEqual(table.items["w1"]["status"], "no_data")


class OutboxFailureTests(unittest.TestCase):
    def test_sns_failure_keeps_alert_and_next_run_delivers_it_once(self):
        table, sns = FakeTable(), FakeSns()
        watch(table)
        sns.fail = True
        first = run(table, sns, forecast([300.0] * 7))
        self.assertEqual(first["alertFailed"], 1)
        self.assertIn("pendingAlert", table.items["w1"], "alert must survive an SNS failure")
        self.assertTrue(table.items["w1"]["atRisk"], "state change is recorded with the pending alert")

        sns.fail = False
        second = run(table, sns, forecast([300.0] * 7))
        self.assertEqual(second["retried"], 1)
        self.assertEqual(len(sns.published), 1, "exactly one delivery after recovery")
        self.assertNotIn("pendingAlert", table.items["w1"])

        run(table, sns, forecast([300.0] * 7))
        self.assertEqual(len(sns.published), 1, "a delivered alert is never sent again")

    def test_pending_alert_is_not_overwritten_by_a_newer_transition(self):
        table, sns = FakeTable(), FakeSns()
        watch(table)
        sns.fail = True
        run(table, sns, forecast([300.0] * 7))          # risk alert stored, not sent
        before = dict(table.items["w1"]["pendingAlert"])

        run(table, sns, forecast([9000.0] * 7))         # would be a clear alert, but must wait
        self.assertEqual(table.items["w1"]["pendingAlert"], before)

        sns.fail = False
        run(table, sns, forecast([9000.0] * 7))
        self.assertEqual(len(sns.published), 2, "risk alert first, then the clear alert")
        self.assertIn("fog risk forecast", sns.published[0]["Subject"])
        self.assertIn("cleared", sns.published[1]["Subject"])

    def test_dynamodb_failure_on_one_item_does_not_stop_others(self):
        table, sns = FakeTable(), FakeSns()
        watch(table, "w1", label="First")
        watch(table, "w2", label="Second")
        original = table.update_item

        def flaky(Key, **kwargs):
            if Key["routeId"] == "w1":
                raise RuntimeError("throttled")
            return original(Key, **kwargs)

        table.update_item = flaky
        summary = run(table, sns, forecast([300.0] * 7))
        self.assertEqual(summary["errors"], 1)
        self.assertTrue(table.items["w2"]["atRisk"], "the healthy watch point is still processed")


class FetchFailureTests(unittest.TestCase):
    def test_forecast_timeout_keeps_state_and_other_locations_are_checked(self):
        table, sns = FakeTable(), FakeSns()
        watch(table, "w1", label="Down")
        watch(table, "w2", label="Up")

        def fetch(lat, lon):
            if lat == 28.6:
                raise TimeoutError("open-meteo timed out")
            return HOURS[:7], [300.0] * 7

        table.items["w2"]["latitude"] = Decimal("1.0")
        summary = run(table, sns, fetch)
        self.assertEqual(summary["fetchFailed"], 1)
        self.assertFalse(table.items["w1"].get("atRisk", False), "a failed fetch must not change state")
        self.assertTrue(table.items["w2"]["atRisk"])


if __name__ == "__main__":
    unittest.main()
