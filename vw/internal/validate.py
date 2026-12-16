"""Dialect-agnostic validation mechanics."""

from __future__ import annotations

import re
from typing import Any

# Intentionally accepts simple unquoted, optionally schema-qualified names.
# Dialects with wider identifier rules can still use Raw for exotic names.
_FUNCTION_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_$#]*(?:\.[A-Za-z_][A-Za-z0-9_$#]*)*")
_CAST_TYPE_CHARS = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.,()[]'\" ")
_CAST_TYPE_START = re.compile(r"[A-Za-z_\"\[]")


def normalize_cast_type(value: object, *, dialect: str) -> str:
    if not isinstance(value, str):
        raise TypeError("Cast type must be a string")
    normalized = value.strip(" ")
    if not normalized:
        raise ValueError("Cast type must not be empty")
    if not _CAST_TYPE_START.fullmatch(normalized[0]):
        raise ValueError(f"Cast type must be a valid {dialect} SQL type")

    stack: list[str] = []
    quote: str | None = None
    index = 0
    while index < len(normalized):
        char = normalized[index]
        if char not in _CAST_TYPE_CHARS:
            raise ValueError(f"Cast type must be a valid {dialect} SQL type")
        if quote is not None:
            if char != quote:
                index += 1
                continue
            if index + 1 < len(normalized) and normalized[index + 1] == quote:
                index += 2
                continue
            quote = None
            index += 1
            continue
        if char in ("'", '"'):
            quote = char
        elif char in "([":
            stack.append(")" if char == "(" else "]")
        elif char in ")]" and (not stack or stack.pop() != char):
            raise ValueError(f"Cast type has unbalanced delimiters ({dialect})")
        index += 1

    if quote is not None:
        raise ValueError(f"Cast type must not contain an unterminated quote ({dialect})")
    if stack:
        raise ValueError(f"Cast type has unbalanced delimiters ({dialect})")
    return normalized


def validate_count(count: object, *, name: str, param_type: type[Any]) -> None:
    if isinstance(count, bool):
        raise TypeError(f"{name} count must be a non-negative integer or Param")
    if isinstance(count, int):
        if count < 0:
            raise ValueError(f"{name} count must be non-negative")
        return
    if not isinstance(count, param_type):
        raise TypeError(f"{name} count must be a non-negative integer or Param")


def normalize_function_name(name: object, *, dialect: str) -> str:
    """Validate a simple unquoted, optionally schema-qualified function name."""
    if not isinstance(name, str):
        raise TypeError("Function name must be a string")
    if not _FUNCTION_NAME.fullmatch(name):
        raise ValueError(f"Function name must be a valid SQL function identifier for {dialect}")
    return name
