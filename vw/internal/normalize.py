"""Dialect-agnostic argument normalization mechanics."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from collections.abc import Set as AbstractSet
from typing import Any


def _require_ordered(value: object, *, name: str) -> None:
    if isinstance(value, AbstractSet):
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


def normalize_using(
    items: tuple[object, ...],
    keyword_columns: object | None,
    *,
    dialect: str,
    column_type: type[Any],
    is_source: Callable[[object], bool],
    require_source: Callable[[object, str], None],
) -> tuple[tuple[object, ...], tuple[object, ...]]:
    if keyword_columns is not None:
        if items:
            raise TypeError("Using accepts columns either positionally or by keyword, not both")
        source: object = keyword_columns
        force_columns = True
    elif not items:
        source = ()
        force_columns = True
    else:
        force_columns = False
        if len(items) == 1 and isinstance(items[0], Iterable) and not isinstance(items[0], (str, bytes)):
            source = items[0]
        else:
            source = items

    if isinstance(source, (str, bytes)):
        raw: tuple[object, ...] = (source,)
    elif isinstance(source, Iterable):
        _require_ordered(source, name="Using")
        raw = tuple(source)
    else:
        raw = (source,)

    if not raw:
        raise ValueError("Using requires at least one column")

    if force_columns:
        return _normalize_using_columns(raw, dialect=dialect, column_type=column_type)

    source_flags = [is_source(item) for item in raw]
    if any(source_flags):
        if not all(source_flags):
            raise TypeError("Using accepts either columns or table sources, not a mix")
        for item in raw:
            require_source(item, "Using source")
        return (), raw

    return _normalize_using_columns(raw, dialect=dialect, column_type=column_type)


def _normalize_using_columns(
    raw: tuple[object, ...],
    *,
    dialect: str,
    column_type: type[Any],
) -> tuple[tuple[object, ...], tuple[object, ...]]:
    for item in raw:
        if not isinstance(item, column_type):
            raise TypeError(f"Using column must be a {dialect} Column fragment")
        if "." in item.name:
            raise ValueError(f"Using column must be unqualified: {item.name}")
    return raw, ()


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
                not isinstance(item, (str, bytes, Mapping, AbstractSet)) and isinstance(item, Iterable)
                for item in source_items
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


def normalize_assignments(
    source: object,
    *,
    dialect: str,
    name: str,
    column_type: type[Any],
    require_expression: Callable[[object, str], None],
    name_key: Callable[[Any], str] | None = None,
) -> tuple[tuple[Any, Any], ...]:
    if isinstance(source, (str, bytes)):
        raise TypeError(f"{name} assignments must be ordered (Column, expression) pairs")
    if isinstance(source, (Mapping, AbstractSet)):
        raise TypeError(f"{name} assignments must be ordered; mapping and set inputs are not supported")
    if not isinstance(source, Iterable):
        raise TypeError(f"{name} assignments must be ordered (Column, expression) pairs")
    _require_ordered(source, name=f"{name} assignments")
    raw_source = tuple(source)
    if len(raw_source) == 1 and isinstance(raw_source[0], Iterable) and not isinstance(raw_source[0], (str, bytes)):
        _require_ordered(raw_source[0], name=f"{name} assignments")
        raw_source = tuple(raw_source[0])
    if not raw_source:
        raise ValueError(f"{name} requires at least one assignment")

    if all(isinstance(item, (tuple, list)) for item in raw_source):
        candidates: tuple[object, ...] = raw_source
    elif isinstance(raw_source[0], column_type):
        if len(raw_source) % 2 != 0:
            raise TypeError(f"{name} requires column and expression pairs")
        candidates = tuple((raw_source[index], raw_source[index + 1]) for index in range(0, len(raw_source), 2))
    elif len(raw_source) == 2:
        candidates = (raw_source,)
    elif len(raw_source) % 2 == 0:
        candidates = tuple((raw_source[index], raw_source[index + 1]) for index in range(0, len(raw_source), 2))
    else:
        raise TypeError(f"{name} requires column and expression pairs")

    normalized: list[tuple[Any, Any]] = []
    seen: set[str] = set()
    for candidate in candidates:
        if isinstance(candidate, (str, bytes, Mapping, AbstractSet)) or not isinstance(candidate, Iterable):
            raise TypeError(f"Each {name} assignment must be a (Column, expression) pair")
        pair = tuple(candidate)
        if len(pair) != 2:
            raise ValueError(f"Each {name} assignment must contain a column and an expression")
        column, value = pair
        if not isinstance(column, column_type):
            raise TypeError(f"{name} column must be a {dialect} Column fragment")
        if "." in column.name:
            raise ValueError(f"{name} column must be unqualified: {column.name}")
        require_expression(value, f"{name} value")
        key = name_key(column) if name_key is not None else column.name
        if key in seen:
            raise ValueError(f"Duplicate {name} column: {column.name}")
        seen.add(key)
        normalized.append((column, value))
    return tuple(normalized)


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


def normalize_column_constraints(
    constraints: tuple[object, ...],
    *,
    dialect: str,
    allowed: tuple[type[Any], ...],
    allowed_names: str,
) -> tuple[object, ...]:
    seen: set[type[Any]] = set()
    for constraint in constraints:
        if not isinstance(constraint, allowed):
            raise TypeError(
                f"TableColumn constraint must be one of the {dialect} {allowed_names} fragments",
            )
        kind = constraint.__class__
        if kind in seen:
            raise ValueError(f"TableColumn allows at most one {kind.__name__} constraint")
        seen.add(kind)
    return constraints
