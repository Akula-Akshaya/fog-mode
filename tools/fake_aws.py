"""In-memory stand-ins for the DynamoDB table and SNS topic, used by tests and the local runner.

These are NOT AWS. They implement just enough of the boto3 API for Fog Watch:

* ``update_item`` supports ``SET`` and ``REMOVE``, ``ExpressionAttributeNames``,
  ``ReturnValues="ALL_NEW"`` and ``ConditionExpression`` made of
  ``attribute_exists``/``attribute_not_exists``, ``=``/``<`` comparisons, and
  ``AND``/``OR``/parentheses. A failed condition raises an error shaped like
  botocore's ``ConditionalCheckFailedException``.
* Missing items: real DynamoDB ``update_item`` creates the item if it does not
  exist, and the checker relies on ``attribute_exists(routeId)`` to avoid that.
  This fake matches that behaviour.

Fault injection: set ``fail_when`` to a callable ``(Key, UpdateExpression, values)``
returning True to make that update raise, to test failure paths.
"""

from __future__ import annotations

import re
import threading
from typing import Any, Callable


class ConditionalCheckFailed(Exception):
    response = {"Error": {"Code": "ConditionalCheckFailedException"}}


def _eval_condition(expr: str, item: dict[str, Any], values: dict[str, Any]) -> bool:
    """Evaluate the small condition grammar the checker uses."""
    py = re.sub(r"attribute_not_exists\((\w+)\)", lambda m: f"_ne({m.group(1)!r})", expr)
    py = re.sub(r"attribute_exists\((\w+)\)", lambda m: f"_e({m.group(1)!r})", py)
    py = re.sub(r"(\w+)\s*(<=|<|=)\s*(:\w+)", lambda m: f"_c({m.group(1)!r},{m.group(2)!r},{m.group(3)!r})", py)
    py = py.replace(" AND ", " and ").replace(" OR ", " or ")

    def _cmp(attr: str, op: str, placeholder: str) -> bool:
        if attr not in item:
            return False
        left, right = item[attr], values[placeholder]
        return left == right if op == "=" else left < right if op == "<" else left <= right

    scope = {
        "_e": lambda a: a in item,
        "_ne": lambda a: a not in item,
        "_c": _cmp,
    }
    return bool(eval(py, {"__builtins__": {}}, scope))  # noqa: S307 - fixed grammar, test code only


class InMemoryTable:
    def __init__(self) -> None:
        self.items: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()
        self.fail_when: Callable[[dict, str, dict], bool] | None = None
        self.after_scan: Callable[["InMemoryTable"], None] | None = None

    def scan(self, **_: Any) -> dict[str, Any]:
        snapshot = [dict(item) for item in self.items.values()]
        if self.after_scan is not None:
            self.after_scan(self)
        return {"Items": snapshot}

    def put_item(self, Item: dict[str, Any]) -> None:
        self.items[Item["routeId"]] = dict(Item)

    def get_item(self, Key: dict[str, Any]) -> dict[str, Any]:
        item = self.items.get(Key["routeId"])
        return {"Item": dict(item)} if item is not None else {}

    def delete_item(self, Key: dict[str, Any], ReturnValues: str = "NONE") -> dict[str, Any]:
        removed = self.items.pop(Key["routeId"], None)
        return {"Attributes": removed} if removed is not None else {}

    def update_item(self, Key, UpdateExpression, ExpressionAttributeValues=None, ExpressionAttributeNames=None,
                    ConditionExpression=None, ReturnValues=None):
        # One lock makes each update atomic, like a DynamoDB item write.
        with self._lock:
            return self._update(Key, UpdateExpression, ExpressionAttributeValues, ExpressionAttributeNames,
                                ConditionExpression, ReturnValues)

    def _update(self, Key, UpdateExpression, ExpressionAttributeValues, ExpressionAttributeNames,
                ConditionExpression, ReturnValues):
        values = ExpressionAttributeValues or {}
        names = ExpressionAttributeNames or {}
        if self.fail_when is not None and self.fail_when(Key, UpdateExpression, values):
            raise RuntimeError("injected DynamoDB failure")
        route_id = Key["routeId"]
        item = self.items.get(route_id, {})
        if ConditionExpression is not None and not _eval_condition(ConditionExpression, item, values):
            raise ConditionalCheckFailed("The conditional request failed")
        if route_id not in self.items:
            # Only reachable without a condition, which the checker never does.
            self.items[route_id] = {"routeId": route_id}
            item = self.items[route_id]

        set_part, remove_part = "", ""
        match = re.match(r"^\s*SET\s+(.*?)(\s+REMOVE\s+(.*))?$", UpdateExpression)
        if match:
            set_part, remove_part = match.group(1) or "", match.group(3) or ""
        elif UpdateExpression.strip().startswith("REMOVE"):
            remove_part = UpdateExpression.strip()[len("REMOVE"):]
        for assignment in filter(None, (part.strip() for part in set_part.split(","))):
            left, right = [part.strip() for part in assignment.split("=")]
            item[names.get(left, left)] = values[right]
        for attr in filter(None, (part.strip() for part in remove_part.split(","))):
            item.pop(names.get(attr, attr), None)
        if ReturnValues == "ALL_NEW":
            return {"Attributes": dict(item)}
        return {}


class InMemoryDynamo:
    def __init__(self, table: InMemoryTable) -> None:
        self._table = table

    def Table(self, _name: str) -> InMemoryTable:  # noqa: N802 - mirrors boto3 API
        return self._table


class PrintingSns:
    """Local stand-in for SNS: prints the alert instead of emailing it."""

    def publish(self, TopicArn: str, Subject: str, Message: str) -> None:  # noqa: N803
        print(f"[local SNS, not emailed] {Subject}\n  {Message}")


class RecordingSns:
    """Test stand-in for SNS. Can fail on demand and run a hook before each publish."""

    def __init__(self) -> None:
        self.published: list[dict[str, str]] = []
        self.fail = False
        self.before_publish: Callable[[], None] | None = None

    def publish(self, TopicArn: str, Subject: str, Message: str) -> None:  # noqa: N803
        if self.before_publish is not None:
            hook, self.before_publish = self.before_publish, None
            hook()
        if self.fail:
            raise RuntimeError("SNS unavailable")
        self.published.append({"Subject": Subject, "Message": Message})
