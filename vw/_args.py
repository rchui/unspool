"""Shared argument normalization and boolean rendering mechanics."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Set
from typing import Any, cast

OR_PRECEDENCE = 1
AND_PRECEDENCE = 2
NOT_PRECEDENCE = 3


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


def render_boolean_operand(context: Any, condition: Any, parent_precedence: int) -> str:
    rendered = condition._render(context)
    precedence = condition.__precedence__
    if precedence is not None and precedence != NOT_PRECEDENCE and precedence != parent_precedence:
        return f"({rendered})"
    return rendered


def render_not(context: Any, condition: Any) -> str:
    rendered = condition._render(context)
    precedence = condition.__precedence__
    if precedence is not None and precedence != NOT_PRECEDENCE:
        return f"NOT ({rendered})"
    return f"NOT {rendered}"
