"""HTTP API handler for Fog Watch (API Gateway HTTP API, payload format 2.0)."""

from __future__ import annotations

import hmac
import json
import logging
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import boto3

import fog

logger = logging.getLogger()
logger.setLevel(logging.INFO)

_table = None
_HTML_PATH = Path(__file__).parent / "static" / "index.html"
_UUID_RE = re.compile(r"^[0-9a-fA-F-]{36}$")


def get_table():
    """Lazily create the DynamoDB table handle (keeps imports cheap for tests)."""
    global _table
    if _table is None:
        _table = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
    return _table


def is_admin(headers: dict[str, str] | None) -> bool:
    """Check the X-Admin-Key header against the configured key in constant time.

    Writes are refused entirely when ADMIN_KEY is unset, so a misconfigured
    deployment fails closed.
    """
    expected = os.environ.get("ADMIN_KEY", "")
    supplied = {k.lower(): v for k, v in (headers or {}).items()}.get("x-admin-key", "")
    if not expected or not supplied:
        return False
    return hmac.compare_digest(supplied.encode("utf-8"), expected.encode("utf-8"))


def _json(status: int, body: Any) -> dict[str, Any]:
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json", "Cache-Control": "no-store"},
        "body": json.dumps(body),
    }


def _html(status: int, body: str) -> dict[str, Any]:
    return {
        "statusCode": status,
        "headers": {"Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-cache"},
        "body": body,
    }


def _scan_all(table) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    kwargs: dict[str, Any] = {}
    while True:
        response = table.scan(**kwargs)
        items.extend(response.get("Items", []))
        if "LastEvaluatedKey" not in response:
            return items
        kwargs["ExclusiveStartKey"] = response["LastEvaluatedKey"]


# Fields the public (no key) list may return. Coordinates are withheld, so the
# page cannot be used to map where people's places are. routeId is kept so the
# page can address a delete; delete still needs the admin key.
PUBLIC_WATCH_FIELDS = {
    "routeId", "label", "status", "severity", "atRisk", "worstVisibilityM", "worstAt",
    "forecast", "checkedAt", "createdAt", "thresholdMeters",
}
# Internal bookkeeping that is never returned to anyone.
INTERNAL_WATCH_FIELDS = {"lockOwner", "lockUntil", "pendingAlert", "lastAlertAt"}


def _list_watches(headers: dict[str, str] | None) -> dict[str, Any]:
    """List watch points. Public callers get a redacted view; the admin key gets coordinates too."""
    now = datetime.now(timezone.utc)
    admin = is_admin(headers)
    items = []
    for raw in _scan_all(get_table()):
        item = fog.to_json_safe(raw)
        for field in INTERNAL_WATCH_FIELDS:
            item.pop(field, None)
        if not admin:
            item = {key: value for key, value in item.items() if key in PUBLIC_WATCH_FIELDS}
        item.update(fog.forecast_age(item.get("checkedAt"), now))
        items.append(item)
    items.sort(key=lambda item: item.get("createdAt", ""))
    return _json(200, {"watches": items, "scope": "admin" if admin else "public"})


def _create_watch(raw_body: str | None) -> dict[str, Any]:
    try:
        body = json.loads(raw_body or "{}")
    except json.JSONDecodeError:
        return _json(400, {"error": "Body must be valid JSON."})

    try:
        data = fog.parse_watch_input(body)
    except fog.ValidationError as exc:
        return _json(400, {"error": str(exc)})

    table = get_table()
    existing = _scan_all(table)
    if len(existing) >= fog.MAX_WATCHES:
        return _json(409, {"error": f"Limit of {fog.MAX_WATCHES} watch points reached."})
    # Same place = same coordinates to 4 decimal places (about 11 m).
    same_place = {(round(float(w["latitude"]), 4), round(float(w["longitude"]), 4)) for w in existing}
    if (round(data["latitude"], 4), round(data["longitude"], 4)) in same_place:
        return _json(409, {"error": "This place is already on your list."})

    item = fog.new_watch_item(data, created_at=datetime.now(timezone.utc).isoformat())
    table.put_item(Item=item)
    return _json(201, {"watch": fog.to_json_safe(item)})


def _delete_watch(route_id: str) -> dict[str, Any]:
    if not _UUID_RE.match(route_id):
        return _json(400, {"error": "Invalid watch id."})
    response = get_table().delete_item(Key={"routeId": route_id}, ReturnValues="ALL_OLD")
    if "Attributes" not in response:
        return _json(404, {"error": "Watch point not found."})
    return _json(200, {"deleted": route_id})


_UNAUTHORIZED = {"error": "Admin key required to change watch points."}

# Static images served by the API. Only these exact names are allowed, so the
# path can never reach another file.
ASSET_TYPES = {
    "fog-winter-road.jpg": "image/jpeg",
    "fog-empty-road.jpg": "image/jpeg",
}
_ASSET_DIR = Path(__file__).parent / "static" / "assets"


def _asset(name: str) -> dict[str, Any]:
    import base64

    content_type = ASSET_TYPES.get(name)
    if content_type is None:
        return _json(404, {"error": "Not found."})
    data = (_ASSET_DIR / name).read_bytes()
    return {
        "statusCode": 200,
        "headers": {"Content-Type": content_type, "Cache-Control": "public, max-age=86400"},
        "body": base64.b64encode(data).decode("ascii"),
        "isBase64Encoded": True,
    }


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    method = event.get("requestContext", {}).get("http", {}).get("method", "GET")
    path = event.get("rawPath", "/")
    headers = event.get("headers") or {}
    logger.info("%s %s", method, path)

    try:
        if method == "GET" and path == "/":
            return _html(200, _HTML_PATH.read_text(encoding="utf-8"))
        if method == "GET" and path.startswith("/assets/"):
            return _asset(path[len("/assets/"):])
        if method == "GET" and path == "/api/watches":
            return _list_watches(headers)
        if method == "POST" and path == "/api/watches":
            if not is_admin(headers):
                return _json(401, _UNAUTHORIZED)
            return _create_watch(event.get("body"))
        if method == "DELETE" and path.startswith("/api/watches/"):
            if not is_admin(headers):
                return _json(401, _UNAUTHORIZED)
            return _delete_watch(path.rsplit("/", 1)[-1])
        return _json(404, {"error": "Not found."})
    except Exception:  # noqa: BLE001 - never leak internals to the client
        logger.exception("Unhandled error for %s %s", method, path)
        return _json(500, {"error": "Something went wrong. Please try again."})
