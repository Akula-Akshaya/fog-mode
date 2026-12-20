"""Checker-level tests: the scheduled workflow with in-memory table and SNS fakes.

No AWS calls are made (see tools/fake_aws.py). These tests cover the alert
lifecycle, SNS and DynamoDB failures, concurrent and stale runs, and deleted
watch points.
"""

import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))
os.environ.setdefault("AWS_DEFAULT_REGION", "ap-south-1")

import checker  # noqa: E402
from fake_aws import InMemoryTable, RecordingSns  # noqa: E402

NOW = datetime(2026, 12, 20, 2, 30, tzinfo=timezone.utc)
HOURS = [f"2026-12-20T{h:02d}:00" for h in range(2, 9)]
LOCK_EXPIRED = NOW + timedelta(seconds=checker.LOCK_SECONDS + 1)


def forecast(values):
    """Fetch function returning fixed hourly visibility values."""
    def fetch(lat, lon):
        return HOURS[: len(values)], values
    return fetch


def run(table, sns, fetch=None, now=NOW, owner=None):
    return checker.run_check(table, sns, "arn:test", fetch or forecast([9000.0] * 7), now, owner=owner)


def watch(table, route_id="w1", label="Delhi", status="clear", at_risk=False, **extra):
    table.put_item({
        "routeId": route_id, "label": label, "latitude": Decimal("28.6"), "longitude": Decimal("77.2"),
        "thresholdMeters": Decimal("1000"), "status": status, "atRisk": at_risk, **extra,
    })


class AlertLifecycleTests(unittest.TestCase):
    def test_one_alert_when_risk_starts_and_none_while_it_continues(self):
        table, sns = InMemoryTable(), RecordingSns()
        watch(table)
        risky = forecast([400.0] * 7)
        run(table, sns, risky)
        run(table, sns, risky)
        self.assertEqual(len(sns.published), 1)
        self.assertIn("fog may affect travel", sns.published[0]["Subject"])
        self.assertNotIn("pendingAlert", table.items["w1"])
        self.assertTrue(table.items["w1"]["atRisk"])

    def test_recovery_alert_when_risk_clears(self):
        table, sns = InMemoryTable(), RecordingSns()
        watch(table, status="risk", at_risk=True)
        run(table, sns, forecast([9000.0] * 7))
        self.assertEqual(len(sns.published), 1)
        self.assertIn("cleared", sns.published[0]["Subject"])
        self.assertFalse(table.items["w1"]["atRisk"])

    def test_alert_says_forecast_not_observation(self):
        table, sns = InMemoryTable(), RecordingSns()
        watch(table)
        run(table, sns, forecast([300.0] * 7))
        self.assertIn("forecast, not an observation", sns.published[0]["Message"])

    def test_missing_forecast_never_alerts_or_clears(self):
        table, sns = InMemoryTable(), RecordingSns()
        watch(table, status="risk", at_risk=True)
        run(table, sns, forecast([None] * 7))
        self.assertEqual(sns.published, [])
        self.assertTrue(table.items["w1"]["atRisk"], "missing data must keep the last known state")
        self.assertEqual(table.items["w1"]["status"], "no_data")

    def test_lock_is_released_after_every_run(self):
        table, sns = InMemoryTable(), RecordingSns()
        watch(table)
        run(table, sns, forecast([300.0] * 7))
        run(table, sns, forecast([9000.0] * 7))
        for name in ("lockOwner", "lockUntil"):
            self.assertNotIn(name, table.items["w1"])


class OutboxFailureTests(unittest.TestCase):
    def test_sns_failure_keeps_alert_and_next_run_delivers_it_once(self):
        table, sns = InMemoryTable(), RecordingSns()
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
        table, sns = InMemoryTable(), RecordingSns()
        watch(table)
        sns.fail = True
        run(table, sns, forecast([300.0] * 7))          # risk alert stored, not sent
        before = dict(table.items["w1"]["pendingAlert"])

        run(table, sns, forecast([9000.0] * 7))         # clear is due, but the risk alert goes first
        self.assertEqual(table.items["w1"]["pendingAlert"], before)

        sns.fail = False
        run(table, sns, forecast([9000.0] * 7))
        self.assertEqual(len(sns.published), 2, "risk alert first, then the clear alert")
        self.assertIn("fog may affect travel", sns.published[0]["Subject"])
        self.assertIn("cleared", sns.published[1]["Subject"])

    def test_dynamodb_failure_on_one_item_does_not_stop_others(self):
        table, sns = InMemoryTable(), RecordingSns()
        watch(table, "w1", label="First")
        watch(table, "w2", label="Second")
        table.fail_when = lambda key, expr, values: key["routeId"] == "w1"

        summary = run(table, sns, forecast([300.0] * 7))
        self.assertEqual(summary["errors"], 1)
        self.assertTrue(table.items["w2"]["atRisk"], "the healthy watch point is still processed")

    def test_sns_success_then_dynamodb_failure_resends_after_lock_expiry(self):
        """Documented at-least-once case: SNS accepted the alert, but clearing it failed."""
        table, sns = InMemoryTable(), RecordingSns()
        watch(table)
        table.fail_when = lambda key, expr, values: ":sent" in values
        first = run(table, sns, forecast([300.0] * 7))
        self.assertEqual(first["errors"], 1)
        self.assertEqual(len(sns.published), 1)
        self.assertIn("pendingAlert", table.items["w1"], "pending alert is kept because clearing failed")

        table.fail_when = None
        run(table, sns, forecast([300.0] * 7), now=NOW + timedelta(minutes=15))
        self.assertEqual(len(sns.published), 2, "the alert is re-sent; the user may see a duplicate")
        self.assertNotIn("pendingAlert", table.items["w1"])

    def test_failed_state_write_sends_nothing_and_keeps_old_state(self):
        table, sns = InMemoryTable(), RecordingSns()
        watch(table)
        table.fail_when = lambda key, expr, values: ":alert" in values
        summary = run(table, sns, forecast([300.0] * 7))
        self.assertEqual(sns.published, [])
        self.assertFalse(table.items["w1"]["atRisk"])
        self.assertEqual(summary["errors"], 1)


class ConcurrencyTests(unittest.TestCase):
    def test_overlapping_run_is_skipped_while_first_run_sends(self):
        table, sns = InMemoryTable(), RecordingSns()
        watch(table)
        risky = forecast([300.0] * 7)
        nested = {}

        def second_checker_starts():
            nested.update(run(table, sns, risky, owner="second"))

        sns.before_publish = second_checker_starts
        first = run(table, sns, risky, owner="first")
        self.assertEqual(len(sns.published), 1, "two overlapping checkers must not both send")
        self.assertEqual(nested["skipped"], 1)
        self.assertEqual(first["alerts"], 1)

    def test_crashed_run_with_expired_lock_is_recovered(self):
        table, sns = InMemoryTable(), RecordingSns()
        watch(table, lockOwner="crashed", lockUntil=(NOW - timedelta(minutes=1)).isoformat())
        summary = run(table, sns, forecast([300.0] * 7))
        self.assertEqual(summary["skipped"], 0)
        self.assertEqual(len(sns.published), 1)

    def test_unexpired_lock_blocks_other_runs(self):
        table, sns = InMemoryTable(), RecordingSns()
        watch(table, lockOwner="busy", lockUntil=(NOW + timedelta(minutes=1)).isoformat())
        summary = run(table, sns, forecast([300.0] * 7))
        self.assertEqual(summary["skipped"], 1)
        self.assertEqual(sns.published, [])
        self.assertEqual(table.items["w1"]["lockOwner"], "busy", "a skipped run must not touch the lock")

    def test_deleted_watch_point_is_not_recreated(self):
        table, sns = InMemoryTable(), RecordingSns()
        watch(table)
        table.after_scan = lambda t: t.items.pop("w1")  # user deletes it right after the scan
        summary = run(table, sns, forecast([300.0] * 7))
        self.assertEqual(summary["skipped"], 1)
        self.assertNotIn("w1", table.items)
        self.assertEqual(sns.published, [])

    def test_stale_run_cannot_overwrite_state_after_losing_its_lock(self):
        """A slow run whose lock expires is taken over; its later writes must be refused."""
        table, sns = InMemoryTable(), RecordingSns()
        watch(table)
        risky = forecast([300.0] * 7)
        outcome = {}

        def takeover():
            sns.before_publish = None
            outcome.update(run(table, sns, risky, now=LOCK_EXPIRED, owner="takeover"))

        sns.before_publish = takeover
        slow = run(table, sns, risky, owner="slow")
        self.assertEqual(slow["lostLock"], 1, "the slow run must not write after losing its lock")
        self.assertEqual(outcome["alerts"], 1)
        # Known limit: the takeover run sends the pending alert, then the slow run's SNS call
        # goes through too, so two copies are delivered. Documented in DEPLOYMENT.md.
        self.assertEqual(len(sns.published), 2)
        self.assertNotIn("pendingAlert", table.items["w1"])
        self.assertNotIn("lockOwner", table.items["w1"])


class FetchFailureTests(unittest.TestCase):
    def test_forecast_timeout_keeps_state_and_other_locations_are_checked(self):
        table, sns = InMemoryTable(), RecordingSns()
        watch(table, "w1", label="Down")
        watch(table, "w2", label="Up", latitude=Decimal("1.0"))

        def fetch(lat, lon):
            if lat == 28.6:
                raise TimeoutError("open-meteo timed out")
            return HOURS[:7], [300.0] * 7

        summary = run(table, sns, fetch)
        self.assertEqual(summary["fetchFailed"], 1)
        self.assertFalse(table.items["w1"].get("atRisk", False), "a failed fetch must not change state")
        self.assertNotIn("lockOwner", table.items["w1"], "a failed fetch must release the lock")
        self.assertTrue(table.items["w2"]["atRisk"])


class PlainLanguageAlertTests(unittest.TestCase):
    def test_alert_names_window_severity_and_update_time(self):
        table, sns = InMemoryTable(), RecordingSns()
        watch(table)
        # 03:00-04:00 UTC below the limit, with the lowest hour at 04:00 (under 400 m).
        values = [9000.0, 700.0, 300.0, 9000.0, 9000.0, 9000.0, 9000.0]
        run(table, sns, forecast(values))
        body = sns.published[0]["Message"]
        self.assertIn("between 03:00 and 04:00 UTC", body)
        self.assertIn("Severity: dense fog", body)
        self.assertIn("Forecast updated 2026-12-20 02:30 UTC", body)
        self.assertIn("This is a forecast, not an observation", body)

    def test_custom_limit_above_fog_level_is_not_described_as_fog(self):
        table, sns = InMemoryTable(), RecordingSns()
        watch(table, thresholdMeters=Decimal("20000"))
        run(table, sns, forecast([4700.0] * 7))
        self.assertEqual(len(sns.published), 1)
        self.assertIn("visibility below your limit", sns.published[0]["Subject"])
        self.assertIn("above the 1 km fog level, so fog is not expected", sns.published[0]["Message"])
        self.assertNotIn("Fog may affect travel", sns.published[0]["Message"])

    def test_escalation_from_reduced_to_dense_sends_no_second_alert(self):
        table, sns = InMemoryTable(), RecordingSns()
        watch(table)
        run(table, sns, forecast([700.0] * 7))        # reduced visibility: one alert
        run(table, sns, forecast([300.0] * 7))        # now dense, same event: no new alert
        run(table, sns, forecast([350.0, 600.0, 800.0, 700.0, 650.0, 500.0, 900.0]))
        self.assertEqual(len(sns.published), 1)
        self.assertEqual(table.items["w1"]["severity"], "dense", "severity is updated, silently")

    def test_stored_severity_and_24_hour_forecast(self):
        table, sns = InMemoryTable(), RecordingSns()
        watch(table)
        hours = [datetime(2026, 12, 20, 2, tzinfo=timezone.utc) + timedelta(hours=h) for h in range(30)]
        times = [h.strftime("%Y-%m-%dT%H:%M") for h in hours]
        values = [300.0] * 30

        def fetch(lat, lon):
            return times, values

        run(table, sns, fetch)
        stored = table.items["w1"]
        self.assertEqual(stored["severity"], "dense")
        # The current hour through 24 hours ahead, inclusive: 25 hourly values.
        self.assertEqual(len(stored["forecast"]), 25)


if __name__ == "__main__":
    unittest.main()
