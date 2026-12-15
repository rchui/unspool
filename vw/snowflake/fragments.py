"""Composable, Snowflake SQL fragments."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, ClassVar, Literal


@dataclass(frozen=True)
class SQL:
    """Rendered SQL text and bound parameters."""

    query: str
    params: dict[str, Any]


@dataclass
class _RenderContext:
    params: dict[str, Any]

    def add_param(self, name: str, value: Any) -> str:
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
            raise ValueError("Parameter names must be valid SQL parameter identifiers")
        if name in self.params:
            raise ValueError(f"Duplicate parameter name: {name}")
        self.params[name] = value
        return f"%({name})s"


class Fragment:
    """A Snowflake SQL fragment."""

    __dialect__: ClassVar[Literal["snowflake"]] = "snowflake"

    def _render(self, context: _RenderContext) -> str:
        raise NotImplementedError


@dataclass(frozen=True)
class Column(Fragment):
    name: str

    def _render(self, context: _RenderContext) -> str:
        return _quote_identifier(self.name)


@dataclass(frozen=True)
class Table(Fragment):
    name: str

    def _render(self, context: _RenderContext) -> str:
        return _quote_identifier(self.name)


@dataclass(frozen=True)
class Param(Fragment):
    name: str
    value: Any

    def _render(self, context: _RenderContext) -> str:
        return context.add_param(self.name, self.value)


@dataclass(frozen=True)
class Eq(Fragment):
    left: Fragment
    right: Fragment

    def __post_init__(self) -> None:
        _require_fragment(self.left, "Eq.left")
        _require_fragment(self.right, "Eq.right")

    def _render(self, context: _RenderContext) -> str:
        return f"{self.left._render(context)} = {self.right._render(context)}"


@dataclass(frozen=True)
class Distinct(Fragment):
    def _render(self, context: _RenderContext) -> str:
        return "DISTINCT"


@dataclass(frozen=True, init=False)
class Select(Fragment):
    columns: tuple[Fragment, ...]
    distinct: bool

    def __init__(self, *items: Fragment) -> None:
        for item in items:
            _require_fragment(item, "Select item")
        distinct = isinstance(items[0], Distinct) if items else False
        if distinct:
            items = items[1:]
        if any(isinstance(item, Distinct) for item in items):
            raise ValueError("Select accepts Distinct only as its first item")
        object.__setattr__(self, "columns", items)
        object.__setattr__(self, "distinct", distinct)

    def _render(self, context: _RenderContext) -> str:
        if not self.columns:
            raise ValueError("Select requires at least one expression")
        prefix = "SELECT DISTINCT " if self.distinct else "SELECT "
        return prefix + ", ".join(column._render(context) for column in self.columns)


@dataclass(frozen=True)
class From(Fragment):
    source: Fragment

    def __post_init__(self) -> None:
        _require_fragment(self.source, "From source")

    def _render(self, context: _RenderContext) -> str:
        return "FROM " + self.source._render(context)


@dataclass(frozen=True)
class Where(Fragment):
    condition: Fragment

    def __post_init__(self) -> None:
        _require_fragment(self.condition, "Where condition")

    def _render(self, context: _RenderContext) -> str:
        return "WHERE " + self.condition._render(context)


@dataclass(frozen=True)
class Asc(Fragment):
    expression: Fragment

    def __post_init__(self) -> None:
        _require_fragment(self.expression, "Asc expression")

    def _render(self, context: _RenderContext) -> str:
        return f"{self.expression._render(context)} ASC"


@dataclass(frozen=True)
class Desc(Fragment):
    expression: Fragment

    def __post_init__(self) -> None:
        _require_fragment(self.expression, "Desc expression")

    def _render(self, context: _RenderContext) -> str:
        return f"{self.expression._render(context)} DESC"


@dataclass(frozen=True, init=False)
class OrderBy(Fragment):
    terms: tuple[Fragment, ...]

    def __init__(self, *terms: Fragment) -> None:
        for term in terms:
            _require_fragment(term, "OrderBy term")
        object.__setattr__(self, "terms", terms)

    def _render(self, context: _RenderContext) -> str:
        if not self.terms:
            raise ValueError("OrderBy requires at least one expression")
        return "ORDER BY " + ", ".join(term._render(context) for term in self.terms)


@dataclass(frozen=True)
class Limit(Fragment):
    """LIMIT clause using a non-negative integer literal or a bound Param."""

    count: int | Param

    def __post_init__(self) -> None:
        if isinstance(self.count, bool):
            raise TypeError("Limit count must be a non-negative integer or Param")
        if isinstance(self.count, int):
            if self.count < 0:
                raise ValueError("Limit count must be non-negative")
            return
        if not isinstance(self.count, Param):
            raise TypeError("Limit count must be a non-negative integer or Param")

    def _render(self, context: _RenderContext) -> str:
        if isinstance(self.count, int):
            return f"LIMIT {self.count}"
        return "LIMIT " + self.count._render(context)


@dataclass(frozen=True)
class Offset(Fragment):
    """OFFSET clause using a non-negative integer literal or a bound Param."""

    count: int | Param

    def __post_init__(self) -> None:
        if isinstance(self.count, bool):
            raise TypeError("Offset count must be a non-negative integer or Param")
        if isinstance(self.count, int):
            if self.count < 0:
                raise ValueError("Offset count must be non-negative")
            return
        if not isinstance(self.count, Param):
            raise TypeError("Offset count must be a non-negative integer or Param")

    def _render(self, context: _RenderContext) -> str:
        if isinstance(self.count, int):
            return f"OFFSET {self.count}"
        return "OFFSET " + self.count._render(context)


@dataclass(frozen=True, init=False)
class Query:
    clauses: tuple[Fragment, ...]

    def __init__(self, *clauses: Fragment) -> None:
        for clause in clauses:
            _require_fragment(clause, "Query clause")
        object.__setattr__(self, "clauses", clauses)

    def render(self) -> SQL:
        selects = sum(isinstance(clause, Select) for clause in self.clauses)
        if selects != 1:
            raise ValueError("Query requires exactly one Select clause")
        for clause_type in (From, Where, OrderBy, Limit, Offset):
            if sum(isinstance(clause, clause_type) for clause in self.clauses) > 1:
                raise ValueError(f"Query allows at most one {clause_type.__name__} clause")
        has_limit = any(isinstance(clause, Limit) for clause in self.clauses)
        if not has_limit and any(isinstance(clause, Offset) for clause in self.clauses):
            raise ValueError("Snowflake Offset requires Limit")
        context = _RenderContext(params={})
        order = {Select: 0, From: 1, Where: 2, OrderBy: 3, Limit: 4, Offset: 5}
        indexed = sorted(enumerate(self.clauses), key=lambda item: (order.get(type(item[1]), 99), item[0]))
        rendered = [clause._render(context) for _, clause in indexed]
        return SQL(query=" ".join(rendered), params=context.params)


def _require_fragment(fragment: object, location: str) -> None:
    if not isinstance(fragment, Fragment):
        raise TypeError(f"{location} must be a Snowflake fragment")


def _quote_identifier(name: str) -> str:
    parts = name.split(".")
    if not name or any(not part for part in parts):
        raise ValueError("Identifier must contain non-empty parts")
    quote = '"'
    return ".".join(quote + part.replace(quote, quote * 2) + quote for part in parts)
