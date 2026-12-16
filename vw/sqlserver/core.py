"""Core SQL Server SQL fragment primitives."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, ClassVar, Literal

from typing_extensions import override


@dataclass(frozen=True)
class SQL:
    """Rendered SQL text and its bound parameters."""

    query: str
    params: tuple[Any, ...]


@dataclass
class _RenderContext:
    params: list[Any]

    def add_param(self, _name: str, value: Any) -> str:
        self.params.append(value)
        return "?"


class Fragment:
    """A SQL Server SQL fragment that can be rendered in a query context."""

    __dialect__: ClassVar[Literal["sqlserver"]] = "sqlserver"
    __precedence__: ClassVar[int | None] = None

    def _render(self, context: _RenderContext) -> str:
        raise NotImplementedError


class Expression(Fragment):
    """A SQL Server expression fragment usable as an operand or predicate."""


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
        raise TypeError(f"{location} must be a SQL Server fragment")


def _require_expression(fragment: object, location: str) -> None:
    if not isinstance(fragment, Expression):
        raise TypeError(f"{location} must be a SQL Server expression")


def _quote_identifier(name: str) -> str:
    parts = name.split(".")
    if not name or any(not part for part in parts):
        raise ValueError("Identifier must contain non-empty parts")
    quote = "["
    return ".".join(quote + part.replace("]", "]]") + "]" for part in parts)
