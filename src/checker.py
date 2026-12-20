"""Scheduled checker for Fog Watch (triggered by EventBridge every 15 minutes).

For each watch point it fetches the visibility forecast, stores the current
state and forecast timeline, and sends an alert when fog risk starts or clears.

Alert delivery uses an outbox pattern so an SNS failure cannot lose an alert:

  1. The new state and the alert text are written together to DynamoDB as a
     ``pendingAlert`` on the watch point.
  2. The alert is published to SNS.
  3. Only after SNS accepts it is ``pendingAlert`` removed.

If step 2 fails, ``pendingAlert`` stays in the table. The next run delivers it
before evaluating anything new, and a watch point with an undelivered alert is
not re-evaluated until that alert has gone out, so an older alert is never
overwritten. Each watch point is isolated: one failure does not stop the run.
"""

from __future__ import annotations

import os
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Callable

import boto3

import fog
from log import log_event

_dynamodb = None
_sns = None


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


def alert_text(label: str, at_risk: bool, worst_m: float | None, worst_at: str | None) -> tuple[str, str]:
    """Build the SNS subject and body. Wording describes a forecast, not an observation."""
    if at_risk:
        subject = f"Fog Watch: fog risk forecast near {label}"
        body = (
            f"The visibility forecast for {label} drops to about {worst_m:.0f} m around "
            f"{worst_at} UTC, below your alert limit.\n"
            "This is a forecast, not an observation. Consider leaving earlier or checking "
            "conditions before you travel."
        )
    else:
        subject = f"Fog Watch: fog risk cleared near {label}"
        body = (
            f"The visibility forecast for {label} is now above your alert limit for the "
            "next six hours. This is a forecast, not an observation."
        )
    return subject[:100], body


def deliver_pending(table, sns, topic_arn: str, route_id: str, pending: dict[str, Any], now: datetime) -> bool:
    """Publish a stored alert and clear it only after SNS accepts it."""
    try:
        sns.publish(TopicArn=topic_arn, Subject=pending["subject"], Message=pending["body"])
    except Exception as exc:  # noqa: BLE001 - keep the alert stored for the next run
        log_event("alert_send_failed", level="ERROR", routeId=route_id, error=repr(exc))
        return False
    log_event("alert_sent", routeId=route_id, subject=pending["subject"])
    table.update_item(
        Key={"routeId": route_id},
        UpdateExpression="SET lastAlertAt = :sent REMOVE pendingAlert",
        ExpressionAttributeValues={":sent": now.isoformat()},
    )
    return True


def _evaluate(table, sns, topic_arn: str, fetch: Callable, item: dict[str, Any], now: datetime, summary: dict) -> None:
    route_id = item["routeId"]
    label = item.get("label", "your watch point")
    threshold = float(item.get("thresholdMeters", fog.DEFAULT_THRESHOLD_M))
    try:
        times, visibility = fetch(float(item["latitude"]), float(item["longitude"]))
    except Exception as exc:  # noqa: BLE001 - keep the previous state; try again next run
        log_event("forecast_fetch_failed", level="ERROR", routeId=route_id, error=repr(exc))
        summary["fetchFailed"] += 1
        return

    naive_now = now.replace(tzinfo=None)
    result = fog.assess_visibility(times, visibility, naive_now, threshold)
    forecast = [
        {
            "time": point["time"],
            "visibilityM": Decimal(str(point["visibilityM"])) if point["visibilityM"] is not None else None,
        }
        for point in fog.build_timeline(times, visibility, naive_now)
    ]
    summary["checked"] += 1

    if result["status"] == fog.STATUS_NO_DATA:
        # Keep the last known risk state and do not alert: missing data is not "clear".
        table.update_item(
            Key={"routeId": route_id},
            UpdateExpression="SET #s = :status, forecast = :forecast, checkedAt = :checked",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={
                ":status": fog.STATUS_NO_DATA,
                ":forecast": forecast,
                ":checked": now.isoformat(),
            },
        )
        log_event("no_forecast_data", level="WARNING", routeId=route_id)
        return

    was_at_risk = bool(item.get("atRisk", False))
    worst = result["worstVisibilityM"]
    values: dict[str, Any] = {
        ":status": result["status"],
        ":risk": result["atRisk"],
        ":worst": Decimal(str(worst)) if worst is not None else None,
        ":worstAt": result["worstAt"],
        ":forecast": forecast,
        ":checked": now.isoformat(),
    }
    update = (
        "SET #s = :status, atRisk = :risk, worstVisibilityM = :worst, worstAt = :worstAt, "
        "forecast = :forecast, checkedAt = :checked"
    )
    alert = None
    if result["atRisk"] != was_at_risk:
        subject, body = alert_text(label, result["atRisk"], worst, result["worstAt"])
        alert = {"subject": subject, "body": body}
        values[":alert"] = alert
        update += ", pendingAlert = :alert"

    table.update_item(
        Key={"routeId": route_id},
        UpdateExpression=update,
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues=values,
    )

    if alert is not None:
        if deliver_pending(table, sns, topic_arn, route_id, alert, now):
            summary["alerts"] += 1
        else:
            summary["alertFailed"] += 1


def run_check(table, sns, topic_arn: str, fetch: Callable, now: datetime) -> dict[str, int]:
    """Core checker workflow. Dependencies are passed in so it can be tested without AWS."""
    summary = {"checked": 0, "alerts": 0, "alertFailed": 0, "retried": 0, "fetchFailed": 0, "errors": 0}
    items = _scan_all(table)
    blocked: set[str] = set()

    # 1) Deliver alerts left over from earlier runs before evaluating anything new.
    for item in items:
        if "pendingAlert" not in item:
            continue
        summary["retried"] += 1
        try:
            delivered = deliver_pending(table, sns, topic_arn, item["routeId"], item["pendingAlert"], now)
        except Exception as exc:  # noqa: BLE001 - e.g. DynamoDB error while clearing
            log_event("pending_alert_error", level="ERROR", routeId=item["routeId"], error=repr(exc))
            summary["errors"] += 1
            blocked.add(item["routeId"])
            continue
        if delivered:
            summary["alerts"] += 1
        else:
            blocked.add(item["routeId"])
            summary["alertFailed"] += 1

    # 2) Evaluate every watch point. A failure on one must not stop the others.
    for item in items:
        if item["routeId"] in blocked:
            continue
        try:
            _evaluate(table, sns, topic_arn, fetch, item, now, summary)
        except Exception as exc:  # noqa: BLE001
            log_event("watch_point_error", level="ERROR", routeId=item.get("routeId"), error=repr(exc))
            summary["errors"] += 1

    return summary


def handler(event: dict[str, Any], context: Any) -> dict[str, int]:
    table, sns = _clients()
    summary = run_check(table, sns, os.environ["TOPIC_ARN"], fog.fetch_visibility, datetime.now(timezone.utc))
    log_event("check_complete", **summary)
    return summary
