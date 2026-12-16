"""Core ClickHouse SQL fragment primitives."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, ClassVar, Generic, Literal, TypeVar

from typing_extensions import override

from vw.paramstyle import ParamStyle

_Params = TypeVar("_Params")

DEFAULT_PARAMSTYLE = ParamStyle.PYFORMAT

_POSITIONAL_STYLES = frozenset(
    {
        ParamStyle.QMARK,
        ParamStyle.NUMERIC,
        ParamStyle.FORMAT,
        ParamStyle.DOLLAR_NUMERIC,
    }
)


@dataclass(frozen=True)
class SQL(Generic[_Params]):
    """Rendered ClickHouse text and its bound parameters."""

    query: str
    params: _Params


@dataclass
class _RenderContext:
    paramstyle: ParamStyle = DEFAULT_PARAMSTYLE
    params: dict[str, Any] = field(default_factory=dict)
    positional: list[Any] = field(default_factory=list)
    names: set[str] = field(default_factory=set)

    def __post_init__(self) -> None:
        self.paramstyle = ParamStyle(self.paramstyle)

    def add_param(self, name: str, value: Any) -> str:
        if self.paramstyle in _POSITIONAL_STYLES:
            self.positional.append(value)
            index = len(self.positional)
            if self.paramstyle is ParamStyle.QMARK:
                placeholder = "?"
            elif self.paramstyle is ParamStyle.FORMAT:
                placeholder = "%s"
            elif self.paramstyle is ParamStyle.NUMERIC:
                placeholder = f":{index}"
            else:
                placeholder = f"${index}"
            return placeholder
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
            raise ValueError("Parameter names must be valid SQL parameter identifiers")
        if name in self.names:
            raise ValueError(f"Duplicate parameter name: {name}")
        self.names.add(name)
        self.params[name] = value
        if self.paramstyle is ParamStyle.NAMED:
            placeholder = f":{name}"
        elif self.paramstyle is ParamStyle.PYFORMAT:
            placeholder = f"%({name})s"
        elif self.paramstyle is ParamStyle.DOLLAR_NAMED:
            placeholder = f"${name}"
        else:
            raise ValueError(f"Unsupported parameter style: {self.paramstyle}")
        return placeholder

    def finish(self) -> dict[str, Any] | tuple[Any, ...]:
        if self.paramstyle in _POSITIONAL_STYLES:
            return tuple(self.positional)
        return self.params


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
