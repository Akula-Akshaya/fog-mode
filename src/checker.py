"""Scheduled checker for Fog Mode (triggered by EventBridge).

For every watch point it fetches the visibility forecast, stores the current
risk state, and publishes an SNS alert only when the state changes
(fog risk starts, or clears). This avoids repeated alerts every run.
"""

from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

import boto3

import fog

logger = logging.getLogger()
logger.setLevel(logging.INFO)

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


def _alert_message(label: str, at_risk: bool, worst_m: float | None, worst_at: str | None) -> tuple[str, str]:
    if at_risk:
        subject = f"Fog Mode: fog risk near {label}"
        body = (
            f"Visibility near {label} may drop to {worst_m:.0f} m around {worst_at} UTC.\n"
            "Consider leaving earlier or checking your connection before you travel."
        )
    else:
        subject = f"Fog Mode: fog risk cleared near {label}"
        body = f"Visibility near {label} is expected to stay above your threshold for the next few hours."
    return subject[:100], body


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    table, sns = _clients()
    topic_arn = os.environ["TOPIC_ARN"]
    now = datetime.now(timezone.utc)
    checked = 0
    alerts = 0
    failed = 0

    for item in _scan_all(table):
        route_id = item["routeId"]
        label = item.get("label", "your watch point")
        threshold = float(item.get("thresholdMeters", fog.DEFAULT_THRESHOLD_M))
        try:
            times, visibility = fog.fetch_visibility(float(item["latitude"]), float(item["longitude"]))
        except Exception:  # noqa: BLE001 - one failing location must not stop the others
            logger.exception("Could not fetch visibility for %s", route_id)
            failed += 1
            continue

        naive_now = now.replace(tzinfo=None)
        result = fog.assess_visibility(times, visibility, naive_now, threshold)
        timeline = fog.build_timeline(times, visibility, naive_now)
        checked += 1
        worst = result["worstVisibilityM"]
        forecast = [
            {"time": point["time"], "visibilityM": Decimal(str(point["visibilityM"])) if point["visibilityM"] is not None else None}
            for point in timeline
        ]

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
            logger.warning("No visibility data for %s", route_id)
            continue

        was_at_risk = bool(item.get("atRisk", False))
        table.update_item(
            Key={"routeId": route_id},
            UpdateExpression=(
                "SET #s = :status, atRisk = :risk, worstVisibilityM = :worst, worstAt = :worstAt, "
                "forecast = :forecast, checkedAt = :checked"
            ),
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={
                ":status": result["status"],
                ":risk": result["atRisk"],
                ":worst": Decimal(str(worst)) if worst is not None else None,
                ":worstAt": result["worstAt"],
                ":forecast": forecast,
                ":checked": now.isoformat(),
            },
        )

        if result["atRisk"] != was_at_risk:
            subject, body = _alert_message(label, result["atRisk"], worst, result["worstAt"])
            sns.publish(TopicArn=topic_arn, Subject=subject, Message=body)
            alerts += 1

    summary = {"checked": checked, "alerts": alerts, "failed": failed}
    logger.info("Fog check complete: %s", summary)
    return summary
