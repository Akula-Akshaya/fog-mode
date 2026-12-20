"""Core fog-risk logic for Fog Watch.

Pure functions only (no AWS calls) so they can be unit tested. Visibility
data comes from the Open-Meteo forecast API, which is free and needs no key.
"""

from __future__ import annotations

import json
import math
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
HORIZON_HOURS = 6          # window used for alerts
FORECAST_HOURS = 24        # window stored and shown on the dashboard
FETCH_DAYS = 2             # enough hourly data to cover FORECAST_HOURS from any hour of the day
# Visibility bands, chosen from published guidance (see docs/WEATHER_METRICS.md):
#   under 1 km  = fog, the international definition used for aviation and public forecasts
#   1/4 mile or less (about 400 m) = NWS "dense fog", which triggers a Dense Fog Advisory
DENSE_FOG_M = 400
REDUCED_VISIBILITY_M = 1000
SEVERITY_DENSE = "dense"
SEVERITY_REDUCED = "reduced"
SEVERITY_CLEAR = "clear"
DEFAULT_THRESHOLD_M = REDUCED_VISIBILITY_M
MIN_THRESHOLD_M = 100
MAX_THRESHOLD_M = 20000
MAX_LABEL_LENGTH = 60
MAX_WATCHES = 20
HTTP_TIMEOUT_SECONDS = 5
STALE_AFTER_MINUTES = 45
STATUS_RISK = "risk"
STATUS_CLEAR = "clear"
STATUS_NO_DATA = "no_data"
STATUS_PENDING = "pending"


class ValidationError(ValueError):
    """Raised when user input is invalid. The message is safe to show to the user."""


def parse_watch_input(body: Any) -> dict[str, Any]:
    """Validate a watch-point payload and return normalised values."""
    if not isinstance(body, dict):
        raise ValidationError("Request body must be a JSON object.")

    label = body.get("label")
    if not isinstance(label, str) or not label.strip():
        raise ValidationError("Label is required.")
    label = label.strip()
    if len(label) > MAX_LABEL_LENGTH:
        raise ValidationError(f"Label must be at most {MAX_LABEL_LENGTH} characters.")

    latitude = _parse_number(body.get("latitude"), "Latitude")
    longitude = _parse_number(body.get("longitude"), "Longitude")
    if not -90 <= latitude <= 90:
        raise ValidationError("Latitude must be between -90 and 90.")
    if not -180 <= longitude <= 180:
        raise ValidationError("Longitude must be between -180 and 180.")

    threshold = body.get("thresholdMeters", DEFAULT_THRESHOLD_M)
    threshold = _parse_number(threshold, "Threshold")
    if not MIN_THRESHOLD_M <= threshold <= MAX_THRESHOLD_M:
        raise ValidationError(
            f"Threshold must be between {MIN_THRESHOLD_M} and {MAX_THRESHOLD_M} metres."
        )

    return {
        "label": label,
        "latitude": latitude,
        "longitude": longitude,
        "thresholdMeters": threshold,
    }


def _parse_number(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ValidationError(f"{name} must be a number.")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"{name} must be a number.") from exc
    if not math.isfinite(number):
        raise ValidationError(f"{name} must be a finite number.")
    return number


def assess_visibility(
    times: list[str],
    visibility_m: list[float | None],
    now_utc: datetime,
    threshold_m: float,
    horizon_hours: int = HORIZON_HOURS,
) -> dict[str, Any]:
    """Decide whether visibility dips below the threshold in the next few hours.

    ``times`` are naive UTC hour strings from Open-Meteo (``YYYY-MM-DDTHH:MM``).
    Only hours from the current hour up to ``now + horizon_hours`` are considered.
    """
    if now_utc.tzinfo is not None:
        now_utc = now_utc.astimezone(timezone.utc).replace(tzinfo=None)
    window_start = now_utc.replace(minute=0, second=0, microsecond=0)
    window_end = now_utc + timedelta(hours=horizon_hours)

    worst_value: float | None = None
    worst_time: str | None = None
    for raw_time, value in zip(times, visibility_m):
        if value is None:
            continue
        hour = datetime.fromisoformat(raw_time)
        if not window_start <= hour < window_end:
            continue
        if worst_value is None or value < worst_value:
            worst_value = float(value)
            worst_time = raw_time

    if worst_value is None:
        # No usable visibility values in the window: never report "clear" in this case.
        status = STATUS_NO_DATA
    elif worst_value < threshold_m:
        status = STATUS_RISK
    else:
        status = STATUS_CLEAR
    return {
        "status": status,
        "atRisk": status == STATUS_RISK,
        "worstVisibilityM": round(worst_value, 1) if worst_value is not None else None,
        "worstAt": worst_time,
    }


def severity_for(visibility_m: float | None) -> str | None:
    """Plain severity band for one visibility value. None when there is no value."""
    if visibility_m is None:
        return None
    if visibility_m < DENSE_FOG_M:
        return SEVERITY_DENSE
    if visibility_m < REDUCED_VISIBILITY_M:
        return SEVERITY_REDUCED
    return SEVERITY_CLEAR


def risk_window(
    times: list[str],
    visibility_m: list[float | None],
    now_utc: datetime,
    threshold_m: float,
    horizon_hours: int = HORIZON_HOURS,
) -> dict[str, Any] | None:
    """The first run of consecutive hours below the alert limit inside the horizon.

    Returns {"start", "end", "lowestM"} with inclusive hour strings, or None when
    no hour in the horizon is below the limit. Gaps in the data end a run.
    """
    if now_utc.tzinfo is not None:
        now_utc = now_utc.astimezone(timezone.utc).replace(tzinfo=None)
    window_start = now_utc.replace(minute=0, second=0, microsecond=0)
    window_end = now_utc + timedelta(hours=horizon_hours)
    run: list[tuple[datetime, float]] = []
    previous: datetime | None = None
    for raw_time, value in zip(times, visibility_m):
        hour = datetime.fromisoformat(raw_time)
        if not window_start <= hour < window_end:
            continue
        consecutive = previous is not None and hour - previous == timedelta(hours=1)
        if value is not None and value < threshold_m and (not run or consecutive):
            run.append((hour, float(value)))
        elif run:
            break
        previous = hour
    if not run:
        return None
    return {
        "start": run[0][0].strftime("%Y-%m-%dT%H:%M"),
        "end": run[-1][0].strftime("%Y-%m-%dT%H:%M"),
        "lowestM": round(min(v for _, v in run), 1),
    }


def build_timeline(
    times: list[str],
    visibility_m: list[float | None],
    now_utc: datetime,
    horizon_hours: int = HORIZON_HOURS,
) -> list[dict[str, Any]]:
    """Return the forecast hours in the horizon as [{time, visibilityM}] for charting."""
    if now_utc.tzinfo is not None:
        now_utc = now_utc.astimezone(timezone.utc).replace(tzinfo=None)
    window_start = now_utc.replace(minute=0, second=0, microsecond=0)
    window_end = now_utc + timedelta(hours=horizon_hours)
    timeline = []
    for raw_time, value in zip(times, visibility_m):
        hour = datetime.fromisoformat(raw_time)
        if window_start <= hour < window_end:
            timeline.append(
                {"time": raw_time, "visibilityM": round(float(value), 1) if value is not None else None}
            )
    return timeline


def fetch_visibility(latitude: float, longitude: float) -> tuple[list[str], list[float | None]]:
    """Fetch hourly visibility (metres, UTC) for the next day from Open-Meteo."""
    query = urllib.parse.urlencode(
        {
            "latitude": latitude,
            "longitude": longitude,
            "hourly": "visibility",
            "forecast_days": FETCH_DAYS,
            "timezone": "UTC",
        }
    )
    request = urllib.request.Request(
        f"{OPEN_METEO_URL}?{query}",
        headers={"User-Agent": "fog-mode-hackathon/1.0"},
    )
    with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT_SECONDS) as response:
        payload = json.loads(response.read().decode("utf-8"))
    hourly = payload.get("hourly") or {}
    times = list(hourly.get("time", []))
    values = list(hourly.get("visibility", []))
    if len(values) != len(times):
        # Malformed or partial response: pad so downstream logic sees "no data", not a crash.
        values = (values + [None] * len(times))[: len(times)]
    return times, values


def forecast_age(checked_at: str | None, now_utc: datetime) -> dict[str, Any]:
    """Describe how old the last forecast check is, for display and stale-data warnings.

    The checker runs every 15 minutes, so a check older than STALE_AFTER_MINUTES
    means the checker has probably stopped or is failing for this location.
    """
    if not checked_at:
        return {"forecastAgeMinutes": None, "isStale": True}
    checked = datetime.fromisoformat(checked_at)
    if checked.tzinfo is None:
        checked = checked.replace(tzinfo=timezone.utc)
    now = now_utc if now_utc.tzinfo is not None else now_utc.replace(tzinfo=timezone.utc)
    age_minutes = max(0, int((now - checked).total_seconds() // 60))
    return {"forecastAgeMinutes": age_minutes, "isStale": age_minutes > STALE_AFTER_MINUTES}


def new_watch_item(data: dict[str, Any], created_at: str) -> dict[str, Any]:
    """Build a DynamoDB item for a validated watch point."""
    return {
        "routeId": str(uuid.uuid4()),
        "label": data["label"],
        "latitude": Decimal(str(data["latitude"])),
        "longitude": Decimal(str(data["longitude"])),
        "thresholdMeters": Decimal(str(data["thresholdMeters"])),
        "status": STATUS_PENDING,
        "atRisk": False,
        "worstVisibilityM": None,
        "forecast": [],
        "createdAt": created_at,
    }


def to_json_safe(value: Any) -> Any:
    """Recursively convert DynamoDB Decimal values to plain numbers for JSON responses."""
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, dict):
        return {key: to_json_safe(inner) for key, inner in value.items()}
    if isinstance(value, list):
        return [to_json_safe(inner) for inner in value]
    return value
