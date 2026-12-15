"""Shared argument normalization and expression rendering mechanics."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping, Set
from typing import Any, cast

RAW_PRECEDENCE = 0
OR_PRECEDENCE = 1
AND_PRECEDENCE = 2
NOT_PRECEDENCE = 3
COMPARISON_PRECEDENCE = 4
ADDITIVE_PRECEDENCE = 5
MULTIPLICATIVE_PRECEDENCE = 6

# Intentionally accepts simple unquoted, optionally schema-qualified names.
# Dialects with wider identifier rules can still use Raw for exotic names.
_FUNCTION_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_$#]*(?:\.[A-Za-z_][A-Za-z0-9_$#]*)*")


def _require_ordered(value: object, *, name: str) -> None:
    if isinstance(value, Set):
        raise TypeError(f"{name} must be ordered; set inputs are not supported")
    if isinstance(value, Mapping):
        raise TypeError(f"{name} must be ordered; mapping inputs are not supported")


def normalize_in_values(
    left: object,
    items: tuple[object, ...],
    keyword_values: object | None,
    *,
    dialect: str,
    fragment_type: type[Any],
    require: Callable[[object, str], None],
) -> tuple[object, ...]:
    require(left, "In.left")
    if keyword_values is not None:
        if items:
            raise TypeError("In accepts values either positionally or by keyword, not both")
        source: object = keyword_values
    elif len(items) == 1 and not isinstance(items[0], fragment_type):
        source = items[0]
    else:
        source = items

    if isinstance(source, fragment_type):
        raw = (source,)
    elif isinstance(source, (str, bytes)):
        raise TypeError(f"In values must be {dialect} fragments or an ordered iterable of them")
    elif isinstance(source, Iterable):
        _require_ordered(source, name="In values")
        raw = tuple(source)
    elif source is items:
        raw = items
    else:
        raise TypeError(f"In values must be {dialect} fragments or an ordered iterable of them")

    for value in raw:
        require(value, "In value")
    if not raw:
        raise ValueError("In requires at least one value")
    return raw


def normalize_join_columns(
    value: object,
    *,
    name: str,
    dialect: str,
    fragment_type: type[Any],
    require: Callable[[object, str], None],
) -> tuple[object, ...]:
    if isinstance(value, (str, bytes)):
        raise TypeError(f"{name} must be {dialect} fragments or an ordered iterable of them")
    if isinstance(value, fragment_type):
        raw = (value,)
    elif isinstance(value, Iterable):
        _require_ordered(value, name=name)
        raw = tuple(value)
    else:
        raw = (value,)

    for column in raw:
        require(column, f"{name} column")
    if not raw:
        raise ValueError(f"{name} requires at least one column")
    return raw


def resolve_join_condition(
    *,
    on: object | None,
    kind: object,
    using: object | None,
    prefixes: Mapping[str, str],
    dialect: str,
    fragment_type: type[Any],
    on_type: type[Any],
    using_type: type[Any] | None,
    require_fragment: Callable[[object, str], None],
    require_using_column: Callable[[object, str], None],
    unsupported_using_message: str | None = None,
) -> tuple[str, object | None, tuple[object, ...]]:
    if not isinstance(kind, str):
        raise TypeError("Join kind must be a string")
    normalized = " ".join(kind.strip().upper().split())
    if normalized not in prefixes:
        raise ValueError(f"Unsupported Join kind: {kind} ({dialect} does not support this join form)")

    while isinstance(on, on_type):
        on = on.condition

    if using_type is None:
        if using is not None:
            raise ValueError(unsupported_using_message or f"{dialect} does not support USING join conditions")
        using_columns: tuple[object, ...] = ()
    else:
        if isinstance(on, using_type):
            if using is not None:
                raise ValueError("Join cannot specify both ON and USING conditions")
            using = on
            on = None
        if using is not None:
            if isinstance(using, using_type):
                using_columns = cast(tuple[object, ...], using.columns)
            else:
                using_columns = normalize_join_columns(
                    using,
                    name="Join using",
                    dialect=dialect,
                    fragment_type=fragment_type,
                    require=require_using_column,
                )
        else:
            using_columns = ()

    prefix = prefixes[normalized]
    if prefix == "CROSS JOIN":
        if on is not None:
            raise ValueError("Cross Join does not accept an ON condition")
        if using_columns:
            raise ValueError("Cross Join does not accept a USING condition")
    elif prefix.startswith("NATURAL "):
        if on is not None:
            raise ValueError("Natural Join does not accept an ON condition")
        if using_columns:
            raise ValueError("Natural Join does not accept a USING condition")
    else:
        if on is not None and using_columns:
            raise ValueError("Join cannot specify both ON and USING conditions")
        if on is not None:
            require_fragment(on, "Join condition")
        elif not using_columns:
            raise ValueError("Join requires an ON condition or a USING condition")

    return normalized, on, using_columns


def normalize_case_branches(
    branches: tuple[object, ...],
    *,
    name: str,
    dialect: str,
    when_type: type[Any],
    else_type: type[Any],
    require: Callable[[object, str], None],
) -> tuple[object, ...]:
    if len(branches) == 1 and not isinstance(branches[0], (when_type, else_type)):
        source: object = branches[0]
        if isinstance(source, (str, bytes)):
            raise TypeError(f"{name} branches must be {dialect} When or Else fragments or an ordered iterable of them")
        if isinstance(source, Iterable):
            _require_ordered(source, name=f"{name} branches")
            raw = tuple(source)
        else:
            raw = branches
    else:
        raw = branches

    for branch in raw:
        require(branch, f"{name} branch")
    if not raw:
        raise ValueError(f"{name} requires at least one When branch")
    return raw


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
            if char == quote:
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
        elif char in ")]":
            if not stack or stack.pop() != char:
                raise ValueError(f"Cast type has unbalanced delimiters ({dialect})")
        index += 1

    if quote is not None:
        raise ValueError(f"Cast type must not contain an unterminated quote ({dialect})")
    if stack:
        raise ValueError(f"Cast type has unbalanced delimiters ({dialect})")
    return normalized


def normalize_conditions(
    conditions: tuple[object, ...],
    *,
    name: str,
    dialect: str,
    fragment_type: type[Any],
    require: Callable[[object, str], None],
) -> tuple[object, ...]:
    if len(conditions) == 1 and not isinstance(conditions[0], fragment_type):
        source: object = conditions[0]
        if isinstance(source, (str, bytes)):
            raise TypeError(f"{name} conditions must be {dialect} fragments or an ordered iterable of them")
        if isinstance(source, Iterable):
            _require_ordered(source, name=f"{name} conditions")
            raw = tuple(source)
        else:
            raw = conditions
    else:
        raw = conditions

    for condition in raw:
        require(condition, f"{name} condition")
    if not raw:
        raise ValueError(f"{name} requires at least one condition")
    return raw


def validate_count(count: object, *, name: str, param_type: type[Any]) -> None:
    if isinstance(count, bool):
        raise TypeError(f"{name} count must be a non-negative integer or Param")
    if isinstance(count, int):
        if count < 0:
            raise ValueError(f"{name} count must be non-negative")
        return
    if not isinstance(count, param_type):
        raise TypeError(f"{name} count must be a non-negative integer or Param")


def render_count(count: Any, context: Any) -> str:
    """Render a validated non-negative count or bound parameter."""
    if isinstance(count, bool):
        raise TypeError("count must be a non-negative integer or Param")
    if isinstance(count, int):
        return str(count)
    return count._render(context)


def normalize_arguments(
    arguments: tuple[object, ...],
    *,
    name: str,
    dialect: str,
    fragment_type: type[Any],
    require: Callable[[object, str], None],
) -> tuple[object, ...]:
    if len(arguments) == 1 and not isinstance(arguments[0], fragment_type):
        source: object = arguments[0]
        if isinstance(source, (str, bytes)):
            raise TypeError(f"{name} arguments must be {dialect} fragments or an ordered iterable of them")
        if isinstance(source, Iterable):
            _require_ordered(source, name=f"{name} arguments")
            raw = tuple(source)
        else:
            raw = arguments
    else:
        raw = arguments

    for argument in raw:
        require(argument, f"{name} argument")
    return raw


def normalize_function_name(name: object, *, dialect: str) -> str:
    """Validate a simple unquoted, optionally schema-qualified function name."""
    if not isinstance(name, str):
        raise TypeError("Function name must be a string")
    if not _FUNCTION_NAME.fullmatch(name):
        raise ValueError(f"Function name must be a valid SQL function identifier for {dialect}")
    return name


def render_boolean_operand(context: Any, condition: Any, parent_precedence: int) -> str:
    rendered = condition._render(context)
    precedence = condition.__precedence__
    if precedence is None or precedence >= COMPARISON_PRECEDENCE or precedence == NOT_PRECEDENCE:
        return rendered
    if precedence != parent_precedence:
        return f"({rendered})"
    return rendered


def render_not(context: Any, condition: Any) -> str:
    rendered = condition._render(context)
    precedence = condition.__precedence__
    if precedence is not None and precedence < NOT_PRECEDENCE:
        return f"NOT ({rendered})"
    return f"NOT {rendered}"


def render_operand(
    context: Any,
    expression: Any,
    parent_precedence: int,
    *,
    wrap_equal: bool = False,
) -> str:
    rendered = expression._render(context)
    precedence = expression.__precedence__
    if precedence is None:
        return rendered
    if precedence < parent_precedence or (wrap_equal and precedence == parent_precedence):
        return f"({rendered})"
    return rendered


def render_binary(
    context: Any,
    left: Any,
    right: Any,
    operator: str,
    precedence: int,
) -> str:
    """Render a binary arithmetic operator, left-associative in every dialect.

    Same-precedence left children stay unwrapped to preserve natural chains,
    while same-precedence right children are wrapped to preserve explicit
    right-hand grouping.
    """
    left_sql = render_operand(context, left, precedence)
    right_sql = render_operand(context, right, precedence, wrap_equal=True)
    return f"{left_sql} {operator} {right_sql}"
