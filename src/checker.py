"""Scheduled checker for Fog Watch (triggered by EventBridge every 15 minutes).

For each watch point it fetches the visibility forecast, stores the current
state and forecast timeline, and sends an alert when fog risk starts or clears.

Concurrency: before touching a watch point, a run claims it with a conditional
update that sets ``lockOwner``/``lockUntil``. The claim succeeds only if the
item exists and no unexpired lock is held. Every later write for that item is
conditional on ``lockOwner`` still being this run's id, so a run whose lock has
expired cannot overwrite the state written by the run that took over.

Alert delivery (outbox):
  1. The new state and the alert text are written together as ``pendingAlert``.
  2. The alert is published to SNS.
  3. Only after SNS accepts it is ``pendingAlert`` removed.
If step 2 fails, ``pendingAlert`` stays and the next run delivers it before
evaluating anything new.

Guarantees (see DEPLOYMENT.md): alerts are at-least-once. If SNS accepts a
message but the follow-up DynamoDB write fails, the same alert is sent again
after the lock expires. Alerts are never dropped while the table is reachable.
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Callable

import boto3

import fog
from log import log_event

# Longer than the checker's 60 s timeout, so a crashed run's lock always expires.
LOCK_SECONDS = 300

_dynamodb = None
_sns = None


class LostLock(Exception):
    """This run no longer owns the watch point's lock (it expired and was taken over)."""


def _clients():
    global _dynamodb, _sns
    if _dynamodb is None:
        _dynamodb = boto3.resource("dynamodb")
        _sns = boto3.client("sns")
    return _dynamodb.Table(os.environ["TABLE_NAME"]), _sns


def _scan_all(table) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    kwargs: dict[str, Any] = {}
    while True:
        response = table.scan(**kwargs)
        items.extend(response.get("Items", []))
        if "LastEvaluatedKey" not in response:
            return items
        kwargs["ExclusiveStartKey"] = response["LastEvaluatedKey"]


def _is_conditional_failure(exc: Exception) -> bool:
    return getattr(exc, "response", {}).get("Error", {}).get("Code") == "ConditionalCheckFailedException"


_SEVERITY_WORDS = {
    fog.SEVERITY_DENSE: "dense fog, under 400 m",
    fog.SEVERITY_REDUCED: "reduced visibility, under 1 km",
}


def alert_text(
    label: str,
    at_risk: bool,
    worst_m: float | None,
    worst_at: str | None,
    severity: str | None = None,
    window: dict[str, Any] | None = None,
    checked_at: str | None = None,
) -> tuple[str, str]:
    """Build the SNS subject and body in plain language.

    Every time is UTC because the checker does not know the place's time zone.
    The text describes a forecast, not an observation, and makes no promise about safety.
    """
    checked = f"Forecast updated {checked_at[:16].replace('T', ' ')} UTC.\n" if checked_at else ""
    if at_risk:
        subject = f"Fog Watch: fog may affect travel near {label}"
        when = (
            f"between {window['start'][11:16]} and {window['end'][11:16]} UTC"
            if window and window["start"] != window["end"]
            else f"around {window['start'][11:16]} UTC" if window else f"around {worst_at} UTC"
        )
        if severity in _SEVERITY_WORDS:
            opening = f"Fog may affect travel near {label} {when}."
            kind = _SEVERITY_WORDS[severity]
        else:
            # Above 1 km: the owner's own alert limit is higher than the fog level.
            opening = f"Visibility near {label} is forecast below your alert limit {when}."
            kind = "above the 1 km fog level, so fog is not expected"
        subject = subject if severity in _SEVERITY_WORDS else f"Fog Watch: visibility below your limit near {label}"
        body = (
            f"{opening}\n"
            f"Severity: {kind}. Lowest forecast visibility is about {worst_m:.0f} m.\n"
            "Why: the forecast visibility drops below your alert limit for these hours.\n"
            f"{checked}"
            "This is a forecast, not an observation, so conditions can change. "
            "Leave with extra time or check conditions before you travel."
        )
    else:
        subject = f"Fog Watch: fog alert cleared near {label}"
        body = (
            f"Visibility conditions are improving near {label}. The forecast is now above "
            "your alert limit for the next six hours.\n"
            f"{checked}"
            "This is a forecast, not an observation."
        )
    return subject[:100], body


def _claim(table, route_id: str, owner: str, now: datetime) -> dict[str, Any] | None:
    """Take the watch point's lock. Returns the item as it is after the claim, or None if unavailable."""
    until = (now + timedelta(seconds=LOCK_SECONDS)).isoformat()
    try:
        response = table.update_item(
            Key={"routeId": route_id},
            UpdateExpression="SET lockOwner = :owner, lockUntil = :until",
            ConditionExpression=(
                "attribute_exists(routeId) AND (attribute_not_exists(lockUntil) OR lockUntil < :now)"
            ),
            ExpressionAttributeValues={":owner": owner, ":until": until, ":now": now.isoformat()},
            ReturnValues="ALL_NEW",
        )
    except Exception as exc:  # noqa: BLE001
        if _is_conditional_failure(exc):
            return None  # deleted, or another run holds an unexpired lock
        raise
    return response["Attributes"]


def _write(table, route_id: str, owner: str, update: str, values: dict[str, Any], names: dict[str, str] | None = None) -> None:
    """Write for the lock holder only. Raises LostLock if the lock has been taken over."""
    try:
        table.update_item(
            Key={"routeId": route_id},
            UpdateExpression=update,
            ConditionExpression="lockOwner = :owner",
            ExpressionAttributeNames=names or {},
            ExpressionAttributeValues={**values, ":owner": owner},
        )
    except Exception as exc:  # noqa: BLE001
        if _is_conditional_failure(exc):
            raise LostLock(route_id) from exc
        raise


def _release(table, route_id: str, owner: str) -> None:
    """Drop the lock so the next run can retry promptly. Best effort: a stale lock expires anyway."""
    try:
        _write(table, route_id, owner, "REMOVE lockOwner, lockUntil", {})
    except Exception:  # noqa: BLE001
        log_event("lock_release_failed", level="WARNING", routeId=route_id)


def _publish(sns, topic_arn: str, route_id: str, pending: dict[str, Any]) -> bool:
    try:
        sns.publish(TopicArn=topic_arn, Subject=pending["subject"], Message=pending["body"])
    except Exception as exc:  # noqa: BLE001 - keep the alert stored for the next run
        log_event("alert_send_failed", level="ERROR", routeId=route_id, error=repr(exc))
        return False
    log_event("alert_sent", routeId=route_id, subject=pending["subject"])
    return True


def _process(table, sns, topic_arn: str, fetch: Callable, item: dict[str, Any], owner: str, now: datetime, summary: dict) -> None:
    """Runs while holding the lock. Every path ends by releasing it or writing a final state."""
    route_id = item["routeId"]
    now_iso = now.isoformat()

    # Step 1: deliver an alert left over from an earlier run before evaluating anything new.
    if "pendingAlert" in item:
        summary["retried"] += 1
        if not _publish(sns, topic_arn, route_id, item["pendingAlert"]):
            summary["alertFailed"] += 1
            _release(table, route_id, owner)
            return
        _write(table, route_id, owner, "SET lastAlertAt = :sent REMOVE pendingAlert", {":sent": now_iso})
        summary["alerts"] += 1

    # Step 2: evaluate the forecast.
    label = item.get("label", "your watch point")
    threshold = float(item.get("thresholdMeters", fog.DEFAULT_THRESHOLD_M))
    try:
        times, visibility = fetch(float(item["latitude"]), float(item["longitude"]))
    except Exception as exc:  # noqa: BLE001 - keep the previous state; try again next run
        log_event("forecast_fetch_failed", level="ERROR", routeId=route_id, error=repr(exc))
        summary["fetchFailed"] += 1
        _release(table, route_id, owner)
        return

    naive_now = now.replace(tzinfo=None)
    result = fog.assess_visibility(times, visibility, naive_now, threshold)
    forecast = [
        {
            "time": point["time"],
            "visibilityM": Decimal(str(point["visibilityM"])) if point["visibilityM"] is not None else None,
        }
        for point in fog.build_timeline(times, visibility, naive_now, horizon_hours=fog.FORECAST_HOURS)
    ]
    summary["checked"] += 1

    if result["status"] == fog.STATUS_NO_DATA:
        # Keep the last known risk state and do not alert: missing data is not "clear".
        log_event("no_forecast_data", level="WARNING", routeId=route_id)
        _write(
            table, route_id, owner,
            "SET #s = :status, forecast = :forecast, checkedAt = :checked REMOVE lockOwner, lockUntil",
            {":status": fog.STATUS_NO_DATA, ":forecast": forecast, ":checked": now_iso},
            {"#s": "status"},
        )
        return

    was_at_risk = bool(item.get("atRisk", False))
    worst = result["worstVisibilityM"]
    window = fog.risk_window(times, visibility, naive_now, threshold)
    severity = fog.severity_for(worst)
    values: dict[str, Any] = {
        ":status": result["status"],
        ":risk": result["atRisk"],
        ":worst": Decimal(str(worst)) if worst is not None else None,
        ":worstAt": result["worstAt"],
        ":severity": severity,
        ":forecast": forecast,
        ":checked": now_iso,
    }
    base = (
        "SET #s = :status, atRisk = :risk, worstVisibilityM = :worst, worstAt = :worstAt, "
        "severity = :severity, forecast = :forecast, checkedAt = :checked"
    )

    if result["atRisk"] == was_at_risk:
        # Same state as last run: update the data but send nothing, so an ongoing
        # event (including a change from reduced to dense) is not re-announced.
        _write(table, route_id, owner, base + " REMOVE lockOwner, lockUntil", values, {"#s": "status"})
        return

    # State changed: store the state and the alert together, then send it.
    subject, body = alert_text(
        label, result["atRisk"], worst, result["worstAt"],
        severity=severity, window=window, checked_at=now_iso,
    )
    alert = {"subject": subject, "body": body}
    _write(table, route_id, owner, base + ", pendingAlert = :alert", {**values, ":alert": alert}, {"#s": "status"})
    if _publish(sns, topic_arn, route_id, alert):
        _write(table, route_id, owner, "SET lastAlertAt = :sent REMOVE pendingAlert, lockOwner, lockUntil", {":sent": now_iso})
        summary["alerts"] += 1
    else:
        summary["alertFailed"] += 1
        _release(table, route_id, owner)  # pendingAlert stays for the next run


def run_check(table, sns, topic_arn: str, fetch: Callable, now: datetime, owner: str | None = None) -> dict[str, int]:
    """Core checker workflow. Dependencies are passed in so it can be tested without AWS."""
    owner = owner or uuid.uuid4().hex
    summary = {
        "checked": 0, "alerts": 0, "alertFailed": 0, "retried": 0,
        "fetchFailed": 0, "skipped": 0, "lostLock": 0, "errors": 0,
    }
    for listed in _scan_all(table):
        route_id = listed["routeId"]
        try:
            item = _claim(table, route_id, owner, now)
        except Exception as exc:  # noqa: BLE001 - e.g. DynamoDB unavailable
            log_event("claim_failed", level="ERROR", routeId=route_id, error=repr(exc))
            summary["errors"] += 1
            continue
        if item is None:
            summary["skipped"] += 1  # deleted since the scan, or being checked by another run
            continue
        try:
            _process(table, sns, topic_arn, fetch, item, owner, now, summary)
        except LostLock:
            log_event("lock_lost", level="WARNING", routeId=route_id)
            summary["lostLock"] += 1
        except Exception as exc:  # noqa: BLE001 - one watch point must not stop the run
            log_event("watch_point_error", level="ERROR", routeId=route_id, error=repr(exc))
            summary["errors"] += 1
            _release(table, route_id, owner)
    return summary


def handler(event: dict[str, Any], context: Any) -> dict[str, int]:
    table, sns = _clients()
    summary = run_check(table, sns, os.environ["TOPIC_ARN"], fog.fetch_visibility, datetime.now(timezone.utc))
    log_event("check_complete", **summary)
    return summary
