"""Run Fog Watch locally for development and demos.

This runs the same Lambda handlers as the deployed stack (src/api.py and
src/checker.py) behind a small local HTTP server. Local substitutes (see
tools/fake_aws.py):

  * DynamoDB  -> an in-memory table (data is lost when the process stops)
  * SNS       -> printed to the console (no email is sent)
  * Open-Meteo forecasts are fetched live over the internet (real data)

Usage (from the fog-mode folder):

    python tools/local_server.py                 # serve on http://127.0.0.1:8080
    python tools/local_server.py --check-once    # run one forecast check and exit
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))
os.environ.setdefault("TABLE_NAME", "fog-mode-watches-local")
os.environ.setdefault("TOPIC_ARN", "local:fog-mode-alerts")
os.environ.setdefault("ADMIN_KEY", "local-dev-admin-key-change-me")

import api  # noqa: E402
import checker  # noqa: E402
from fake_aws import InMemoryDynamo, InMemoryTable, PrintingSns  # noqa: E402

TABLE = InMemoryTable()
api._table = TABLE
checker._dynamodb = InMemoryDynamo(TABLE)
checker._sns = PrintingSns()


def run_check_once() -> None:
    summary = checker.handler({}, None)
    print("Check summary:", json.dumps(summary))
    for item in TABLE.items.values():
        print(f"  {item.get('label')}: status={item.get('status')} worst={item.get('worstVisibilityM')}")


class Handler(BaseHTTPRequestHandler):
    def _dispatch(self, method: str) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length).decode("utf-8") if length else None
        event = {
            "requestContext": {"http": {"method": method}},
            "rawPath": self.path.split("?", 1)[0],
            "headers": {k.lower(): v for k, v in self.headers.items()},
            "body": body,
        }
        if method == "POST" and event["rawPath"] == "/local/check":
            # Local stand-in for the EventBridge schedule. Not part of the deployed API.
            result = {"statusCode": 200, "headers": {"Content-Type": "application/json"},
                      "body": json.dumps({"ranCheck": checker.handler({}, None)})}
        else:
            result = api.handler(event, None)
        if result.get("isBase64Encoded"):
            import base64
            payload = base64.b64decode(result["body"])
        else:
            payload = result["body"].encode("utf-8")
        self.send_response(result["statusCode"])
        for key, value in result["headers"].items():
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self) -> None:  # noqa: N802
        self._dispatch("GET")

    def do_POST(self) -> None:  # noqa: N802
        self._dispatch("POST")

    def do_DELETE(self) -> None:  # noqa: N802
        self._dispatch("DELETE")

    def log_message(self, fmt: str, *args: Any) -> None:
        print(f"{self.address_string()} {fmt % args}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--host", default="127.0.0.1",
                        help="Address to bind. Use 0.0.0.0 to reach the server from other devices on your network.")
    parser.add_argument("--check-once", action="store_true", help="Run one forecast check and exit")
    args = parser.parse_args()

    if args.check_once:
        run_check_once()
        return

    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"Fog Watch running locally at http://{args.host}:{args.port}  (Ctrl+C to stop)")
    print("Admin key for local writes: value of ADMIN_KEY in tools/local_server.py")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
