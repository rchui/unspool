"""Core Oracle SQL fragment primitives."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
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
    names: set[str] = field(default_factory=set)

    def add_param(self, name: str, value: Any) -> str:
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
            raise ValueError("Parameter names must be valid SQL parameter identifiers")
        key = name.upper()
        if key in self.names:
            raise ValueError(f"Duplicate parameter name: {name}")
        self.names.add(key)
        self.params[name] = value
        return f":{name}"


class Fragment:
    """An Oracle SQL fragment that can be rendered in a query context."""

    __dialect__: ClassVar[Literal["oracle"]] = "oracle"
    __precedence__: ClassVar[int | None] = None

    def _render(self, context: _RenderContext) -> str:
        raise NotImplementedError


class Expression(Fragment):
    """A Oracle expression fragment usable as an operand or predicate."""


@dataclass(frozen=True)
class Column(Expression):
    """A column identifier, normalized to uppercase unless preserve_case is set."""

    name: str
    preserve_case: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.preserve_case, bool):
            raise TypeError("preserve_case must be a bool")

    @override
    def _render(self, context: _RenderContext) -> str:
        return _quote_identifier(self.name, preserve_case=self.preserve_case)


@dataclass(frozen=True)
class Table(Expression):
    """A table identifier, normalized to uppercase unless preserve_case is set."""

    name: str
    preserve_case: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.preserve_case, bool):
            raise TypeError("preserve_case must be a bool")

    @override
    def _render(self, context: _RenderContext) -> str:
        return _quote_identifier(self.name, preserve_case=self.preserve_case)


@dataclass(frozen=True)
class Param(Expression):
    name: str
    value: Any

    @override
    def _render(self, context: _RenderContext) -> str:
        return context.add_param(self.name, self.value)


def _require_fragment(fragment: object, location: str) -> None:
    if not isinstance(fragment, Fragment):
        raise TypeError(f"{location} must be an Oracle fragment")


def _require_expression(fragment: object, location: str) -> None:
    if not isinstance(fragment, Expression):
        raise TypeError(f"{location} must be an Oracle expression")


def _quote_identifier(name: str, *, preserve_case: bool = False) -> str:
    parts = name.split(".")
    if not name or any(not part for part in parts):
        raise ValueError("Identifier must contain non-empty parts")
    if not preserve_case:
        parts = [part.upper() for part in parts]
    quote = '"'
    return ".".join(quote + part.replace(quote, quote * 2) + quote for part in parts)
