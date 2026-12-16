"""Core DuckDB SQL fragment primitives."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, ClassVar, Generic, Literal, TypeVar

from typing_extensions import override

from vw.paramstyle import ParamStyle

_Params = TypeVar("_Params")

DEFAULT_PARAMSTYLE = ParamStyle.DOLLAR_NAMED

_POSITIONAL_STYLES = frozenset(
    {
        ParamStyle.QMARK,
        ParamStyle.NUMERIC,
        ParamStyle.FORMAT,
        ParamStyle.DOLLAR_NUMERIC,
    }
)


class DataType(Enum):
    """DuckDB column and cast type names."""

    INTEGER = "INTEGER"
    BIGINT = "BIGINT"
    SMALLINT = "SMALLINT"
    TINYINT = "TINYINT"
    DECIMAL = "DECIMAL"
    DOUBLE = "DOUBLE"
    REAL = "REAL"
    BOOLEAN = "BOOLEAN"
    TEXT = "TEXT"
    VARCHAR = "VARCHAR"
    CHAR = "CHAR"
    DATE = "DATE"
    TIME = "TIME"
    TIMESTAMP = "TIMESTAMP"
    TIMESTAMPTZ = "TIMESTAMPTZ"
    BLOB = "BLOB"
    JSON = "JSON"
    UUID = "UUID"

    TIMESTAMP_WITH_TIME_ZONE = "TIMESTAMP WITH TIME ZONE"

    def render(self) -> str:
        return self.value

    def __call__(self, *modifiers: int) -> TypeSpec:
        if not modifiers:
            raise ValueError("DataType modifiers must not be empty")
        return TypeSpec(self, modifiers)


@dataclass(frozen=True)
class TypeSpec:
    """A DuckDB SQL type with optional numeric modifiers."""

    base: DataType
    modifiers: tuple[int, ...] = ()
    arrays: int = 0

    def __post_init__(self) -> None:
        if not isinstance(self.base, DataType):
            raise TypeError("TypeSpec base must be a DuckDB DataType")
        for modifier in self.modifiers:
            if isinstance(modifier, bool) or not isinstance(modifier, int):
                raise TypeError("TypeSpec modifiers must be integers")
            if modifier < 0:
                raise ValueError("TypeSpec modifiers must be non-negative")
        if isinstance(self.arrays, bool) or not isinstance(self.arrays, int):
            raise TypeError("TypeSpec arrays must be an integer")
        if self.arrays < 0:
            raise ValueError("TypeSpec arrays must be non-negative")

    def array(self) -> TypeSpec:
        return TypeSpec(self.base, self.modifiers, self.arrays + 1)

    def render(self) -> str:
        if self.modifiers:
            modifiers = ", ".join(str(modifier) for modifier in self.modifiers)
            rendered = f"{self.base.value}({modifiers})"
        else:
            rendered = self.base.value
        return rendered + "[]" * self.arrays


@dataclass(frozen=True)
class SQL(Generic[_Params]):
    """Rendered DuckDB text and its bound parameters."""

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
    """A DuckDB SQL fragment."""

    __dialect__: ClassVar[Literal["duckdb"]] = "duckdb"
    __precedence__: ClassVar[int | None] = None

    def _render(self, context: _RenderContext) -> str:
        raise NotImplementedError


class Expression(Fragment):
    """A DuckDB expression fragment usable as an operand or predicate."""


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
        raise TypeError(f"{location} must be a DuckDB fragment")


def _require_expression(fragment: object, location: str) -> None:
    if not isinstance(fragment, Expression):
        raise TypeError(f"{location} must be a DuckDB expression")


def _quote_identifier(name: str) -> str:
    parts = name.split(".")
    if not name or any(not part for part in parts):
        raise ValueError("Identifier must contain non-empty parts")
    quote = '"'
    return ".".join(quote + part.replace(quote, quote * 2) + quote for part in parts)
