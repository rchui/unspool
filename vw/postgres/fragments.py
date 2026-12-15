"""Composable, PostgreSQL-specific SQL fragments."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, ClassVar, Literal


@dataclass(frozen=True)
class SQL:
    """Rendered PostgreSQL text and its bound parameters."""

    query: str
    params: dict[str, Any]


class Fragment:
    """A PostgreSQL SQL fragment that can be rendered in a query context."""

    __dialect__: ClassVar[Literal["postgres"]] = "postgres"

    def _render(self, context: _RenderContext) -> str:
        raise NotImplementedError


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


@dataclass(frozen=True)
class Column(Fragment):
    name: str

    def _render(self, context: _RenderContext) -> str:
        return ".".join(_quote_identifier(part) for part in self.name.split("."))


@dataclass(frozen=True)
class Table(Fragment):
    name: str

    def _render(self, context: _RenderContext) -> str:
        return ".".join(_quote_identifier(part) for part in self.name.split("."))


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


@dataclass(frozen=True, init=False)
class Select(Fragment):
    columns: tuple[Fragment, ...]

    def __init__(self, *columns: Fragment) -> None:
        for column in columns:
            _require_fragment(column, "Select column")
        object.__setattr__(self, "columns", columns)

    def _render(self, context: _RenderContext) -> str:
        if not self.columns:
            raise ValueError("Select requires at least one expression")
        return "SELECT " + ", ".join(column._render(context) for column in self.columns)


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
        for clause_type in (From, Where):
            if sum(isinstance(clause, clause_type) for clause in self.clauses) > 1:
                raise ValueError(f"Query allows at most one {clause_type.__name__} clause")
        context = _RenderContext(params={})
        order = {Select: 0, From: 1, Where: 2}
        indexed = sorted(enumerate(self.clauses), key=lambda item: (order.get(type(item[1]), 99), item[0]))
        rendered = [clause._render(context) for _, clause in indexed]
        return SQL(query=" ".join(rendered), params=context.params)


def _require_fragment(fragment: object, location: str) -> None:
    if not isinstance(fragment, Fragment):
        raise TypeError(f"{location} must be a PostgreSQL fragment")


def _quote_identifier(name: str) -> str:
    if not name or any(not part for part in name.split(".")):
        raise ValueError("Identifier must contain non-empty parts")
    return ".".join('"' + part.replace('"', '""') + '"' for part in name.split("."))
