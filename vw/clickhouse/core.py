"""Core ClickHouse SQL fragment primitives."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, ClassVar, Literal

from typing_extensions import override


@dataclass(frozen=True)
class SQL:
    """Rendered SQL text and its bound parameters."""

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
    """A ClickHouse SQL fragment that can be rendered in a query context."""

    __dialect__: ClassVar[Literal["clickhouse"]] = "clickhouse"
    __precedence__: ClassVar[int | None] = None

    def _render(self, context: _RenderContext) -> str:
        raise NotImplementedError


class Expression(Fragment):
    """A ClickHouse expression fragment usable as an operand or predicate."""


@dataclass(frozen=True)
class Column(Expression):
    name: str

    @override
    def _render(self, context: _RenderContext) -> str:
        return _quote_identifier(self.name)


@dataclass(frozen=True)
class Table(Expression):
    name: str

    @override
    def _render(self, context: _RenderContext) -> str:
        return _quote_identifier(self.name)


@dataclass(frozen=True)
class Param(Expression):
    name: str
    value: Any

    @override
    def _render(self, context: _RenderContext) -> str:
        return context.add_param(self.name, self.value)


def _require_fragment(fragment: object, location: str) -> None:
    if not isinstance(fragment, Fragment):
        raise TypeError(f"{location} must be a ClickHouse fragment")


def _require_expression(fragment: object, location: str) -> None:
    if not isinstance(fragment, Expression):
        raise TypeError(f"{location} must be a ClickHouse expression")


def _quote_identifier(name: str) -> str:
    parts = name.split(".")
    if not name or any(not part for part in parts):
        raise ValueError("Identifier must contain non-empty parts")
    quote = "`"
    return ".".join(quote + part.replace(quote, quote * 2) + quote for part in parts)
