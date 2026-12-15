"""Shared argument normalization and expression rendering mechanics."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping, Set
from dataclasses import dataclass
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


def normalize_into_columns(
    items: tuple[object, ...],
    keyword_columns: object | None,
    *,
    dialect: str,
    column_type: type[Any],
) -> tuple[object, ...]:
    if keyword_columns is not None:
        if items:
            raise TypeError("Into accepts columns either positionally or by keyword, not both")
        source: object = keyword_columns
    elif not items:
        return ()
    elif len(items) == 1 and not isinstance(items[0], column_type):
        source = items[0]
    else:
        source = items

    if isinstance(source, column_type):
        raw = (source,)
    elif isinstance(source, (str, bytes)):
        raise TypeError(f"Into columns must be {dialect} Column fragments or an ordered iterable of them")
    elif isinstance(source, Iterable):
        _require_ordered(source, name="Into columns")
        raw = tuple(source)
    else:
        raw = (source,)

    if not raw:
        raise ValueError("Into requires at least one column when columns are provided")

    normalized: list[object] = []
    for item in raw:
        if not isinstance(item, column_type):
            raise TypeError(f"Into column must be a {dialect} Column fragment")
        if "." in item.name:
            raise ValueError(f"Into column must be unqualified: {item.name}")
        normalized.append(item)
    return tuple(normalized)


def normalize_value_rows(
    rows: tuple[object, ...],
    *,
    dialect: str,
    expression_type: type[Any],
    require: Callable[[object, str], None],
) -> tuple[tuple[object, ...], ...]:
    if not rows:
        raise ValueError("Values requires at least one row")
    candidates: tuple[object, ...]
    if all(isinstance(row, expression_type) for row in rows):
        candidates = (rows,)
    elif len(rows) == 1 and not isinstance(rows[0], (expression_type, str, bytes)):
        source = rows[0]
        if isinstance(source, Iterable):
            _require_ordered(source, name="Values row")
            source_items = tuple(source)
            if not source_items:
                raise ValueError("Values requires at least one row")
            if all(isinstance(item, expression_type) for item in source_items):
                candidates = (source_items,)
            elif all(
                not isinstance(item, (str, bytes, Mapping, Set)) and isinstance(item, Iterable) for item in source_items
            ):
                candidates = source_items
            else:
                candidates = rows
        else:
            candidates = rows
    else:
        candidates = rows

    normalized: list[tuple[object, ...]] = []
    width: int | None = None
    for row in candidates:
        if isinstance(row, expression_type):
            raw = (row,)
        elif isinstance(row, (str, bytes)):
            raise TypeError(f"Values row must be {dialect} expressions or an ordered iterable of them")
        elif isinstance(row, Iterable):
            _require_ordered(row, name="Values row")
            raw = tuple(row)
        else:
            raw = (row,)
        if not raw:
            raise ValueError("Values row requires at least one expression")
        for value in raw:
            require(value, "Values value")
        if width is None:
            width = len(raw)
        elif len(raw) != width:
            raise ValueError("Values rows must have the same number of expressions")
        normalized.append(raw)
    return tuple(normalized)


@dataclass(frozen=True)
class InsertPlan:
    into: Any
    with_clause: Any | None
    body: tuple[Any, ...]
    source_kind: str
    with_before_insert: bool


def plan_insert(
    clauses: tuple[object, ...],
    *,
    into_type: type[Any],
    values_type: type[Any],
    default_values_type: type[Any] | None,
    select_type: type[Any],
    with_type: type[Any],
    with_before_insert: bool,
) -> InsertPlan:
    intos = [clause for clause in clauses if isinstance(clause, into_type)]
    if not intos:
        raise ValueError("Insert requires exactly one Into clause")
    if len(intos) > 1:
        raise ValueError("Insert allows at most one Into clause")
    into = intos[0]

    body_all = tuple(clause for clause in clauses if not isinstance(clause, into_type))
    withs = [clause for clause in body_all if isinstance(clause, with_type)]
    if len(withs) > 1:
        raise ValueError("Insert allows at most one With clause")
    with_clause = withs[0] if withs else None
    rest = tuple(clause for clause in body_all if not isinstance(clause, with_type))

    selects = sum(isinstance(clause, select_type) for clause in rest)
    values_clauses = tuple(clause for clause in rest if isinstance(clause, values_type))
    defaults_clauses = tuple(
        clause for clause in rest if default_values_type is not None and isinstance(clause, default_values_type)
    )
    if len(values_clauses) > 1:
        raise ValueError("Insert allows at most one Values clause")
    if len(defaults_clauses) > 1:
        raise ValueError("Insert allows at most one DefaultValues clause")

    if selects:
        if values_clauses or defaults_clauses:
            raise ValueError("Insert cannot combine Select with Values or DefaultValues")
        return InsertPlan(into, with_clause, rest, "select", with_before_insert)

    if values_clauses and defaults_clauses:
        raise ValueError("Insert accepts only one of Values or DefaultValues")
    if not values_clauses and not defaults_clauses:
        raise ValueError("Insert requires Values, DefaultValues, or Select")
    if len(rest) != 1:
        raise ValueError("Insert with Values or DefaultValues cannot include other clauses")
    if with_clause is not None and not with_before_insert:
        raise ValueError("Insert With requires Select for this dialect")

    if defaults_clauses:
        if getattr(into, "columns", ()):
            raise ValueError("DefaultValues cannot be combined with Into columns")
        return InsertPlan(into, with_clause, rest, "default", with_before_insert)

    values_clause = values_clauses[0]
    columns = getattr(into, "columns", ())
    if columns:
        rows = values_clause.rows
        if len(rows[0]) != len(columns):
            raise ValueError("Values row width must match Into column count")
    return InsertPlan(into, with_clause, rest, "values", with_before_insert)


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
