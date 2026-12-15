"""Oracle clause fragments."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import cast

from vw._args import normalize_join_columns, render_count, resolve_join_condition, validate_count
from vw.oracle.core import Column, Fragment, Param, _RenderContext, _require_fragment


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
class As(Fragment):
    expression: Fragment
    alias: str
    preserve_case: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.preserve_case, bool):
            raise TypeError("preserve_case must be a bool")
        _require_fragment(self.expression, "As expression")
        if isinstance(self.expression, As):
            raise ValueError("As cannot wrap another As fragment")
        if isinstance(
            self.expression,
            (Distinct, Select, From, Where, Asc, Desc, OrderBy, Limit, Offset, Join, Using, On),
        ):
            raise ValueError("As expression must be an aliasable expression")
        _require_alias(self.alias, "As alias")

    def _render(self, context: _RenderContext) -> str:
        alias = _quote_alias(self.alias, preserve_case=self.preserve_case)
        return f"{self.expression._render(context)} AS {alias}"


@dataclass(frozen=True)
class On(Fragment):
    condition: Fragment

    def __post_init__(self) -> None:
        _require_fragment(self.condition, "On condition")
        if isinstance(self.condition, (On, Using)):
            raise ValueError("On condition must not be an On or Using fragment")

    def _render(self, context: _RenderContext) -> str:
        return "ON " + self.condition._render(context)


_JOIN_PREFIXES = {
    "INNER": "JOIN",
    "JOIN": "JOIN",
    "INNER JOIN": "JOIN",
    "LEFT": "LEFT JOIN",
    "LEFT JOIN": "LEFT JOIN",
    "LEFT OUTER": "LEFT JOIN",
    "LEFT OUTER JOIN": "LEFT JOIN",
    "RIGHT": "RIGHT JOIN",
    "RIGHT JOIN": "RIGHT JOIN",
    "RIGHT OUTER": "RIGHT JOIN",
    "RIGHT OUTER JOIN": "RIGHT JOIN",
    "FULL": "FULL JOIN",
    "FULL JOIN": "FULL JOIN",
    "FULL OUTER": "FULL JOIN",
    "FULL OUTER JOIN": "FULL JOIN",
    "CROSS": "CROSS JOIN",
    "CROSS JOIN": "CROSS JOIN",
    "NATURAL": "NATURAL JOIN",
    "NATURAL JOIN": "NATURAL JOIN",
    "NATURAL INNER": "NATURAL JOIN",
    "NATURAL INNER JOIN": "NATURAL JOIN",
    "NATURAL LEFT": "NATURAL LEFT JOIN",
    "NATURAL LEFT JOIN": "NATURAL LEFT JOIN",
    "NATURAL LEFT OUTER": "NATURAL LEFT JOIN",
    "NATURAL LEFT OUTER JOIN": "NATURAL LEFT JOIN",
    "NATURAL RIGHT": "NATURAL RIGHT JOIN",
    "NATURAL RIGHT JOIN": "NATURAL RIGHT JOIN",
    "NATURAL RIGHT OUTER": "NATURAL RIGHT JOIN",
    "NATURAL RIGHT OUTER JOIN": "NATURAL RIGHT JOIN",
    "NATURAL FULL": "NATURAL FULL JOIN",
    "NATURAL FULL JOIN": "NATURAL FULL JOIN",
    "NATURAL FULL OUTER": "NATURAL FULL JOIN",
    "NATURAL FULL OUTER JOIN": "NATURAL FULL JOIN",
}


@dataclass(frozen=True, init=False)
class Using(Fragment):
    columns: tuple[Column, ...]

    def __init__(self, *items: Fragment | Iterable[Fragment], columns: object | None = None) -> None:
        if columns is not None:
            if items:
                raise TypeError("Using accepts columns either positionally or by keyword, not both")
            source: object = columns
        elif len(items) == 1 and not isinstance(items[0], Column):
            source = items[0]
        else:
            source = items
        raw = normalize_join_columns(
            source,
            name="Using",
            dialect="Oracle",
            fragment_type=Fragment,
            require=_require_using_column,
        )
        object.__setattr__(self, "columns", cast(tuple[Column, ...], raw))

    def _render(self, context: _RenderContext) -> str:
        rendered = ", ".join(column._render(context) for column in self.columns)
        return f"USING ({rendered})"


@dataclass(frozen=True, init=False)
class Join(Fragment):
    source: Fragment
    on: Fragment | None
    using: tuple[Column, ...]
    kind: str

    def __init__(
        self,
        source: Fragment,
        on: Fragment | None = None,
        kind: str = "INNER",
        *,
        using: Using | Fragment | Iterable[Fragment] | None = None,
    ) -> None:
        _require_fragment(source, "Join source")
        _require_source(source, "Join source")
        normalized, resolved_on, using_columns = resolve_join_condition(
            on=on,
            kind=kind,
            using=using,
            prefixes=_JOIN_PREFIXES,
            dialect="Oracle",
            fragment_type=Fragment,
            on_type=On,
            using_type=Using,
            require_fragment=_require_fragment,
            require_using_column=_require_using_column,
        )
        object.__setattr__(self, "source", source)
        object.__setattr__(self, "on", resolved_on)
        object.__setattr__(self, "using", using_columns)
        object.__setattr__(self, "kind", normalized)

    def _render(self, context: _RenderContext) -> str:
        rendered = f"{_JOIN_PREFIXES[self.kind]} {self.source._render(context)}"
        if self.on is not None:
            rendered += " ON " + self.on._render(context)
        elif self.using:
            columns = ", ".join(column._render(context) for column in self.using)
            rendered += f" USING ({columns})"
        return rendered


class InnerJoin(Join):
    def __init__(
        self,
        source: Fragment,
        on: Fragment | None = None,
        *,
        using: Using | Fragment | Iterable[Fragment] | None = None,
    ) -> None:
        super().__init__(source, on, kind="INNER", using=using)


class LeftJoin(Join):
    def __init__(
        self,
        source: Fragment,
        on: Fragment | None = None,
        *,
        using: Using | Fragment | Iterable[Fragment] | None = None,
    ) -> None:
        super().__init__(source, on, kind="LEFT", using=using)


class RightJoin(Join):
    def __init__(
        self,
        source: Fragment,
        on: Fragment | None = None,
        *,
        using: Using | Fragment | Iterable[Fragment] | None = None,
    ) -> None:
        super().__init__(source, on, kind="RIGHT", using=using)


class FullJoin(Join):
    def __init__(
        self,
        source: Fragment,
        on: Fragment | None = None,
        *,
        using: Using | Fragment | Iterable[Fragment] | None = None,
    ) -> None:
        super().__init__(source, on, kind="FULL", using=using)


class CrossJoin(Join):
    def __init__(self, source: Fragment) -> None:
        super().__init__(source, kind="CROSS")


class NaturalJoin(Join):
    def __init__(self, source: Fragment, kind: str = "NATURAL") -> None:
        if not isinstance(kind, str):
            raise TypeError("Join kind must be a string")
        normalized = " ".join(kind.strip().upper().split())
        if not normalized.startswith("NATURAL"):
            normalized = f"NATURAL {normalized}"
        super().__init__(source, kind=normalized)


class NaturalInnerJoin(NaturalJoin):
    def __init__(self, source: Fragment) -> None:
        super().__init__(source, kind="NATURAL INNER")


class NaturalLeftJoin(NaturalJoin):
    def __init__(self, source: Fragment) -> None:
        super().__init__(source, kind="NATURAL LEFT")


class NaturalRightJoin(NaturalJoin):
    def __init__(self, source: Fragment) -> None:
        super().__init__(source, kind="NATURAL RIGHT")


class NaturalFullJoin(NaturalJoin):
    def __init__(self, source: Fragment) -> None:
        super().__init__(source, kind="NATURAL FULL")


def _require_using_column(column: object, location: str) -> None:
    if not isinstance(column, Column):
        raise TypeError(f"{location} must be a Oracle Column fragment")
    if "." in column.name:
        raise ValueError(f"{location} must be unqualified: {column.name}")


def _require_source(fragment: object, location: str) -> None:
    if isinstance(
        fragment,
        (Distinct, Select, From, Where, Asc, Desc, OrderBy, Limit, Offset, Join, On, Using),
    ):
        raise ValueError(f"{location} must be a table or alias expression")


@dataclass(frozen=True, init=False)
class From(Fragment):
    source: Fragment
    joins: tuple[Join, ...]

    def __init__(self, source: Fragment, *joins: Join) -> None:
        _require_fragment(source, "From source")
        _require_source(source, "From source")
        for join in joins:
            if not isinstance(join, Join):
                raise TypeError("From join must be an Oracle Join fragment")
        object.__setattr__(self, "source", source)
        object.__setattr__(self, "joins", joins)

    def _render(self, context: _RenderContext) -> str:
        rendered = "FROM " + self.source._render(context)
        if self.joins:
            rendered += " " + " ".join(join._render(context) for join in self.joins)
        return rendered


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
    """Row limit using a non-negative integer literal or a bound Param."""

    count: int | Param

    def __post_init__(self) -> None:
        validate_count(self.count, name="Limit", param_type=Param)

    def _render(self, context: _RenderContext) -> str:
        return f"FETCH FIRST {render_count(self.count, context)} ROWS ONLY"


@dataclass(frozen=True)
class Offset(Fragment):
    """Row offset using a non-negative integer literal or a bound Param."""

    count: int | Param

    def __post_init__(self) -> None:
        validate_count(self.count, name="Offset", param_type=Param)

    def _render(self, context: _RenderContext) -> str:
        return f"OFFSET {render_count(self.count, context)} ROWS"


def _require_alias(alias: object, location: str) -> None:
    if not isinstance(alias, str):
        raise TypeError(f"{location} must be a string")
    if not alias:
        raise ValueError(f"{location} must not be empty")


def _quote_alias(alias: str, *, preserve_case: bool = False) -> str:
    if not preserve_case:
        alias = alias.upper()
    quote = '"'
    return quote + alias.replace(quote, quote * 2) + quote
