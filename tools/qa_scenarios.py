"""Serve the local app with QA scenarios that cannot be reached on demand.

Run from the fog-mode folder:

    python tools/qa_scenarios.py --port 8081

Seeds the in-memory table, then serves the same handlers as tools/local_server.py:

- "QA no data": the real checker runs, but the upstream forecast returns null
  visibility values (timestamps are real). Exercises the no_data status.
- "QA stale": a real check runs, then checkedAt is backdated three hours.
  Exercises the stale warning.
- "QA clear": a normal place for comparison.

Nothing here reaches AWS. The admin key is the local development placeholder.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import local_server as ls  # noqa: E402  (sets up the in-memory table and placeholder key)
import api  # noqa: E402
import checker  # noqa: E402
import fog  # noqa: E402


def call(method: str, path: str, body: dict | None = None) -> dict:
    event = {
        "requestContext": {"http": {"method": method}},
        "rawPath": path,
        "headers": {"x-admin-key": ls.os.environ["ADMIN_KEY"]},
        "body": json.dumps(body) if body else None,
    }
    return api.handler(event, None)


def add(label: str, lat: float, lon: float) -> str:
    res = call("POST", "/api/watches", {"label": label, "latitude": lat, "longitude": lon, "thresholdMeters": 1000})
    if res["statusCode"] != 201:
        raise RuntimeError(res)
    return json.loads(res["body"])["watch"]["routeId"]


def seed() -> None:
    add("QA no data", 10.0, 10.0)
    stale_id = add("QA stale", 19.07, 72.88)
    add("QA clear", 26.91, 75.79)

    real_fetch = fog.fetch_visibility

    def fetch(lat: float, lon: float):
        if lat == 10.0:
            times, _ = real_fetch(19.07, 72.88)
            return times, [None] * len(times)
        return real_fetch(lat, lon)

    fog.fetch_visibility = fetch
    try:
        checker.handler({}, None)
    finally:
        fog.fetch_visibility = real_fetch

    ls.TABLE.items[stale_id]["checkedAt"] = (datetime.now(timezone.utc) - timedelta(hours=3)).isoformat()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8081)
    args = parser.parse_args()
    seed()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), ls.Handler)
    print(f"QA scenarios on http://127.0.0.1:{args.port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
