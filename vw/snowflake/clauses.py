"""Snowflake clause fragments."""

from __future__ import annotations

from dataclasses import dataclass

from vw.snowflake.core import Fragment, Param, _RenderContext, _require_fragment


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
