"""Dialect-agnostic validation mechanics."""

from __future__ import annotations

import re
from typing import Any

# Intentionally accepts simple unquoted, optionally schema-qualified names.
# Dialects with wider identifier rules can still use Raw for exotic names.
_FUNCTION_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_$#]*(?:\.[A-Za-z_][A-Za-z0-9_$#]*)*")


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
