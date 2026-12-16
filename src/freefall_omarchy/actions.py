"""Validation for the deliberately small model-to-desktop action protocol."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from typing import Any


class ActionError(ValueError):
    """Raised when a model response is not a supported action."""


@dataclass(frozen=True)
class Action:
    name: str
    arguments: dict[str, Any]


def parse_action(content: str) -> Action:
    """Parse and bound one JSON action; never accept executable command strings."""
    try:
        value = json.loads(content)
    except json.JSONDecodeError as error:
        raise ActionError("The model response was not valid JSON.") from error
    if not isinstance(value, dict) or not isinstance(value.get("action"), str):
        raise ActionError("The model response must be an object with an action name.")

    name = value["action"]
    if name == "click":
        x = _coordinate(value.get("x"), "x")
        y = _coordinate(value.get("y"), "y")
        return Action(name, {"x": x, "y": y})
    if name == "type":
        text = value.get("text")
        if not isinstance(text, str) or not text:
            raise ActionError("A type action needs non-empty text.")
        if len(text) > 2000:
            raise ActionError("Text actions are limited to 2000 characters.")
        return Action(name, {"text": text})
    if name == "key":
        key = value.get("key")
        if not isinstance(key, str) or not key or len(key) > 32:
            raise ActionError("A key action needs a short key name.")
        return Action(name, {"key": key})
    if name == "scroll":
        direction = value.get("direction")
        if not isinstance(direction, str) or direction not in {"up", "down"}:
            raise ActionError("Scroll direction must be up or down.")
        amount = value.get("amount", 3)
        if isinstance(amount, bool) or not isinstance(amount, int) or not 1 <= amount <= 20:
            raise ActionError("Scroll amount must be an integer from 1 to 20.")
        x = value.get("x")
        y = value.get("y")
        if (x is None) != (y is None):
            raise ActionError("Scroll coordinates must include both x and y.")
        arguments: dict[str, Any] = {"direction": direction, "amount": amount}
        if x is not None:
            arguments.update({"x": _coordinate(x, "x"), "y": _coordinate(y, "y")})
        return Action(name, arguments)
    if name == "confirm":
        message = value.get("message")
        if not isinstance(message, str) or not message.strip() or len(message) > 300:
            raise ActionError("A confirmation needs a message of 1 to 300 characters.")
        return Action(name, {"message": message.strip()})
    if name == "say":
        message = value.get("message")
        if not isinstance(message, str) or len(message) > 1000:
            raise ActionError("A message must be text no longer than 1000 characters.")
        return Action(name, {"message": message})
    if name in {"look", "done"}:
        return Action(name, {})
    raise ActionError(f"Unsupported action: {name!r}.")


def _coordinate(value: Any, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ActionError(f"{label} coordinate must be a number.")
    if not math.isfinite(value) or not 0 <= value <= 100_000:
        raise ActionError(f"{label} coordinate is out of range.")
    return round(value)
