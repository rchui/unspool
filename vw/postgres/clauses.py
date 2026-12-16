"""PostgreSQL clause fragments."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING, ClassVar, cast

from typing_extensions import override

from vw.internal.normalize import (
    normalize_arguments,
    normalize_assignments,
    normalize_column_constraints,
    normalize_into_columns,
    normalize_join_columns,
    normalize_using,
    normalize_value_rows,
)
from vw.internal.render import render_count
from vw.internal.validate import validate_count
from vw.postgres.core import (
    Column,
    DataType,
    Expression,
    Fragment,
    Param,
    Table,
    TypeSpec,
    _RenderContext,
    _require_expression,
    _require_fragment,
)
from vw.postgres.expressions import Raw

if TYPE_CHECKING:
    from vw.postgres.query import Query


@dataclass(frozen=True)
class Distinct(Fragment):
    @override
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

    @override
    def _render(self, context: _RenderContext) -> str:
        if not self.columns:
            raise ValueError("Select requires at least one expression")
        prefix = "SELECT DISTINCT " if self.distinct else "SELECT "
        return prefix + ", ".join(column._render(context) for column in self.columns)


@dataclass(frozen=True, init=False)
class Into(Fragment):
    table: Table
    columns: tuple[Column, ...]

    def __init__(self, table: Fragment, *items: object, columns: object | None = None) -> None:
        _require_fragment(table, "Into table")
        if not isinstance(table, Table):
            raise TypeError("Into table must be a PostgreSQL Table fragment")
        normalized = normalize_into_columns(
            items,
            columns,
            dialect="PostgreSQL",
            column_type=Column,
        )
        object.__setattr__(self, "table", table)
        object.__setattr__(self, "columns", tuple(normalized))

    @override
    def _render(self, context: _RenderContext) -> str:
        rendered = f"INTO {self.table._render(context)}"
        if self.columns:
            columns = ", ".join(column._render(context) for column in self.columns)
            rendered += f" ({columns})"
        return rendered


@dataclass(frozen=True, init=False)
class Values(Fragment):
    rows: tuple[tuple[Expression, ...], ...]

    def __init__(self, *items: object, rows: object | None = None) -> None:
        if rows is not None:
            if items:
                raise TypeError("Values accepts rows either positionally or by keyword, not both")
            source: tuple[object, ...] = (rows,)
        else:
            source = items
        normalized = normalize_value_rows(
            source,
            dialect="PostgreSQL",
            expression_type=Expression,
            require=_require_expression,
        )
        object.__setattr__(self, "rows", normalized)

    @override
    def _render(self, context: _RenderContext) -> str:
        rows = ", ".join("(" + ", ".join(value._render(context) for value in row) + ")" for row in self.rows)
        return f"VALUES {rows}"


@dataclass(frozen=True)
class DefaultValues(Fragment):
    @override
    def _render(self, context: _RenderContext) -> str:
        return "DEFAULT VALUES"


@dataclass(frozen=True, init=False)
class Set(Fragment):
    assignments: tuple[tuple[Column, Expression], ...]

    def __init__(self, *items: object, assignments: object | None = None) -> None:
        if assignments is not None:
            if items:
                raise TypeError("Set accepts assignments either positionally or by keyword, not both")
            source: object = assignments
        else:
            source = items
        normalized = normalize_assignments(
            source,
            dialect="PostgreSQL",
            name="Set",
            column_type=Column,
            require_expression=_require_expression,
        )
        object.__setattr__(self, "assignments", normalized)

    def _render_assignments(self, context: _RenderContext) -> str:
        return ", ".join(f"{column._render(context)} = {value._render(context)}" for column, value in self.assignments)

    @override
    def _render(self, context: _RenderContext) -> str:
        return "SET " + self._render_assignments(context)


@dataclass(frozen=True, init=False)
class Returning(Fragment):
    expressions: tuple[Fragment, ...]

    def __init__(self, *expressions: object) -> None:
        normalized = normalize_arguments(
            expressions,
            name="Returning",
            dialect="PostgreSQL",
            fragment_type=Fragment,
            require=_require_expression,
        )
        if not normalized:
            raise ValueError("Returning requires at least one expression")
        object.__setattr__(self, "expressions", normalized)

    @override
    def _render(self, context: _RenderContext) -> str:
        rendered = ", ".join(expression._render(context) for expression in self.expressions)
        return f"RETURNING {rendered}"


@dataclass(frozen=True)
class NotNull(Fragment):
    @override
    def _render(self, context: _RenderContext) -> str:
        return "NOT NULL"


@dataclass(frozen=True)
class PrimaryKey(Fragment):
    @override
    def _render(self, context: _RenderContext) -> str:
        return "PRIMARY KEY"


@dataclass(frozen=True)
class Unique(Fragment):
    @override
    def _render(self, context: _RenderContext) -> str:
        return "UNIQUE"


@dataclass(frozen=True)
class Default(Fragment):
    expression: Raw

    def __post_init__(self) -> None:
        if not isinstance(self.expression, Raw):
            raise TypeError("Default expression must be a Raw fragment for PostgreSQL")

    @override
    def _render(self, context: _RenderContext) -> str:
        return f"DEFAULT {self.expression._render(context)}"


@dataclass(frozen=True, init=False)
class TableColumn(Fragment):
    column: Column
    type: str
    constraints: tuple[Fragment, ...]

    def __init__(
        self,
        name: str,
        sql_type: DataType | TypeSpec,
        *constraints: Fragment,
    ) -> None:
        if not isinstance(name, str):
            raise TypeError("TableColumn name must be a string")
        if not name:
            raise ValueError("TableColumn name must not be empty")
        if "." in name:
            raise ValueError(f"TableColumn name must be unqualified: {name}")
        column = Column(name)
        if isinstance(sql_type, DataType):
            normalized_type = TypeSpec(sql_type).render()
        elif isinstance(sql_type, TypeSpec):
            normalized_type = sql_type.render()
        else:
            raise TypeError("TableColumn type must be a PostgreSQL DataType or TypeSpec")
        normalized_constraints = normalize_column_constraints(
            constraints,
            dialect="PostgreSQL",
            allowed=(NotNull, PrimaryKey, Unique, Default),
            allowed_names="NotNull, PrimaryKey, Unique, or Default",
        )
        object.__setattr__(self, "column", column)
        object.__setattr__(self, "type", normalized_type)
        object.__setattr__(self, "constraints", cast("tuple[Fragment, ...]", normalized_constraints))

    @override
    def _render(self, context: _RenderContext) -> str:
        rendered = f"{self.column._render(context)} {self.type}"
        if self.constraints:
            rendered += " " + " ".join(constraint._render(context) for constraint in self.constraints)
        return rendered


@dataclass(frozen=True)
class IfNotExists(Fragment):
    @override
    def _render(self, context: _RenderContext) -> str:
        return "IF NOT EXISTS"


@dataclass(frozen=True)
class IfExists(Fragment):
    @override
    def _render(self, context: _RenderContext) -> str:
        return "IF EXISTS"


@dataclass(frozen=True)
class Cascade(Fragment):
    @override
    def _render(self, context: _RenderContext) -> str:
        return "CASCADE"


@dataclass(frozen=True)
class Restrict(Fragment):
    @override
    def _render(self, context: _RenderContext) -> str:
        return "RESTRICT"


@dataclass(frozen=True)
class As(Fragment):
    expression: Fragment
    alias: str

    def __post_init__(self) -> None:
        _require_fragment(self.expression, "As expression")
        if isinstance(self.expression, As):
            raise ValueError("As cannot wrap another As fragment")
        if isinstance(
            self.expression,
            (
                Into,
                Values,
                DefaultValues,
                Set,
                Returning,
                Distinct,
                Select,
                From,
                Where,
                GroupBy,
                Having,
                Asc,
                Desc,
                OrderBy,
                Limit,
                Offset,
                Join,
                With,
                _SetOperation,
                Using,
                On,
                TableColumn,
                IfNotExists,
                IfExists,
                Cascade,
                Restrict,
                NotNull,
                PrimaryKey,
                Unique,
                Default,
            ),
        ):
            raise ValueError("As expression must be an aliasable expression")
        _require_alias(self.alias, "As alias")

    @override
    def _render(self, context: _RenderContext) -> str:
        return f"{self.expression._render(context)} AS {_quote_alias(self.alias)}"


@dataclass(frozen=True)
class On(Fragment):
    condition: Fragment

    def __post_init__(self) -> None:
        _require_fragment(self.condition, "On condition")
        if isinstance(self.condition, (On, Using)):
            raise ValueError("On condition must not be an On or Using fragment")

    @override
    def _render(self, context: _RenderContext) -> str:
        return "ON " + self.condition._render(context)


def _resolve_join_condition(
    *,
    on: object | None,
    kind: object,
    using: object | None,
) -> tuple[str, object | None, tuple[object, ...]]:
    if not isinstance(kind, str):
        raise TypeError("Join kind must be a string")
    normalized = " ".join(kind.strip().upper().split())
    if normalized not in _JOIN_PREFIXES:
        raise ValueError(f"Unsupported Join kind: {kind} (PostgreSQL does not support this join form)")

    while isinstance(on, On):
        on = on.condition

    if isinstance(on, Using):
        if using is not None:
            raise ValueError("Join cannot specify both ON and USING conditions")
        using = on
        on = None
    if using is not None:
        if isinstance(using, Using):
            if using.sources:
                raise ValueError("Join using requires columns")
            using_columns = cast("tuple[object, ...]", using.columns)
        else:
            using_columns = normalize_join_columns(
                using,
                name="Join using",
                dialect="PostgreSQL",
                fragment_type=Fragment,
                require=_require_using_column,
            )
    else:
        using_columns = ()

    prefix = _JOIN_PREFIXES[normalized]
    if prefix == "CROSS JOIN":
        if on is not None:
            raise ValueError("Cross Join does not accept an ON condition")
        if using_columns:
            raise ValueError("Cross Join does not accept a USING condition")
    elif prefix.startswith("NATURAL "):
        if on is not None:
            raise ValueError("Natural Join does not accept an ON condition")
        if using_columns:
            raise ValueError("Natural Join does not accept a USING condition")
    else:
        if on is not None and using_columns:
            raise ValueError("Join cannot specify both ON and USING conditions")
        if on is not None:
            _require_fragment(on, "Join condition")
        elif not using_columns:
            raise ValueError("Join requires an ON condition or a USING condition")

    return normalized, on, using_columns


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
    sources: tuple[Fragment, ...]

    def __init__(self, *items: object, columns: object | None = None) -> None:
        raw_columns, raw_sources = normalize_using(
            items,
            columns,
            dialect="PostgreSQL",
            column_type=Column,
            is_source=_is_using_source,
            require_source=_require_using_source,
        )
        object.__setattr__(self, "columns", cast("tuple[Column, ...]", raw_columns))
        object.__setattr__(self, "sources", raw_sources)

    @override
    def _render(self, context: _RenderContext) -> str:
        if self.columns:
            rendered = ", ".join(column._render(context) for column in self.columns)
            return f"USING ({rendered})"
        parts: list[str] = []
        for source in self.sources:
            if isinstance(source, Join):
                if not parts:
                    raise ValueError("Using source must start with a table or alias expression")
                parts[-1] += " " + source._render(context)
            else:
                parts.append(source._render(context))
        return "USING " + ", ".join(parts)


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
        normalized, resolved_on, using_columns = _resolve_join_condition(
            on=on,
            kind=kind,
            using=using,
        )
        object.__setattr__(self, "source", source)
        object.__setattr__(self, "on", resolved_on)
        object.__setattr__(self, "using", using_columns)
        object.__setattr__(self, "kind", normalized)

    @override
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
        raise TypeError(f"{location} must be a PostgreSQL Column fragment")
    if "." in column.name:
        raise ValueError(f"{location} must be unqualified: {column.name}")


def _is_using_source(fragment: object) -> bool:
    return isinstance(fragment, (Table, As, Join))


def _require_using_source(fragment: object, location: str) -> None:
    _require_fragment(fragment, location)
    if isinstance(fragment, Table):
        return
    if isinstance(fragment, Join):
        _require_using_source(fragment.source, location)
        return
    if isinstance(fragment, As):
        if isinstance(fragment.expression, Table):
            return
        from vw.postgres.query import Query

        if isinstance(fragment.expression, Query):
            return
    raise ValueError(f"{location} must be a table, alias, or join source")


def _require_source(fragment: object, location: str) -> None:
    if isinstance(
        fragment,
        (
            Distinct,
            Select,
            From,
            Where,
            Asc,
            Desc,
            OrderBy,
            Limit,
            Offset,
            Join,
            On,
            Using,
            Into,
            Values,
            DefaultValues,
            Set,
            Returning,
            TableColumn,
            IfNotExists,
            IfExists,
            Cascade,
            Restrict,
            NotNull,
            PrimaryKey,
            Unique,
            Default,
        ),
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
                raise TypeError("From join must be a PostgreSQL Join fragment")
        object.__setattr__(self, "source", source)
        object.__setattr__(self, "joins", joins)

    @override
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

    @override
    def _render(self, context: _RenderContext) -> str:
        return "WHERE " + self.condition._render(context)


@dataclass(frozen=True, init=False)
class GroupBy(Fragment):
    expressions: tuple[Fragment, ...]

    def __init__(self, *expressions: Fragment) -> None:
        if not expressions:
            raise ValueError("GroupBy requires at least one expression")
        for expression in expressions:
            _require_fragment(expression, "GroupBy expression")
        object.__setattr__(self, "expressions", expressions)

    @override
    def _render(self, context: _RenderContext) -> str:
        return "GROUP BY " + ", ".join(expression._render(context) for expression in self.expressions)


@dataclass(frozen=True)
class Having(Fragment):
    condition: Fragment

    def __post_init__(self) -> None:
        _require_fragment(self.condition, "Having condition")

    @override
    def _render(self, context: _RenderContext) -> str:
        return "HAVING " + self.condition._render(context)


def _require_query(query: object, location: str) -> None:
    from vw.postgres.query import Query

    if not isinstance(query, Query):
        raise TypeError(f"{location} must be a PostgreSQL Query")


@dataclass(frozen=True)
class _SetOperation(Fragment):
    __operator__: ClassVar[str]
    query: Query

    def __post_init__(self) -> None:
        _require_query(self.query, f"{type(self).__name__} query")

    @override
    def _render(self, context: _RenderContext) -> str:
        rendered = self.query._render_in_context(context)
        if self.query._needs_parentheses_in_set_operation():
            rendered = f"({rendered})"
        return f"{self.__operator__} {rendered}"


class Union(_SetOperation):
    __operator__: ClassVar[str] = "UNION"


class UnionAll(_SetOperation):
    __operator__: ClassVar[str] = "UNION ALL"


class Intersect(_SetOperation):
    __operator__: ClassVar[str] = "INTERSECT"


class Except(_SetOperation):
    __operator__: ClassVar[str] = "EXCEPT"


@dataclass(frozen=True, init=False)
class With(Fragment):
    ctes: tuple[tuple[str, Query, tuple[str, ...]], ...]
    recursive: bool

    def __init__(self, *ctes: object, recursive: bool = False) -> None:
        if not isinstance(recursive, bool):
            raise TypeError("With recursive must be a bool")
        raw_ctes = (ctes,) if len(ctes) in (2, 3) and isinstance(ctes[0], str) else ctes
        if not raw_ctes:
            raise ValueError("With requires at least one CTE")
        normalized: list[tuple[str, Query, tuple[str, ...]]] = []
        names: set[str] = set()
        for cte in raw_ctes:
            item = _normalize_cte(cte)
            key = _cte_name_key(item[0])
            if key in names:
                raise ValueError(f"Duplicate With name: {item[0]}")
            names.add(key)
            normalized.append(item)
        object.__setattr__(self, "ctes", tuple(normalized))
        object.__setattr__(self, "recursive", recursive)

    @override
    def _render(self, context: _RenderContext) -> str:
        rendered = []
        for name, query, columns in self.ctes:
            prefix = _quote_alias(name)
            if columns:
                prefix += " (" + ", ".join(_quote_alias(column) for column in columns) + ")"
            rendered.append(f"{prefix} AS ({query._render_in_context(context)})")
        keyword = "WITH RECURSIVE" if self.recursive else "WITH"
        return keyword + " " + ", ".join(rendered)


def _cte_name_key(name: str) -> str:
    return name


def _normalize_cte(cte: object) -> tuple[str, Query, tuple[str, ...]]:
    if not isinstance(cte, tuple):
        raise TypeError("With CTE must be a (name, query) tuple")
    if len(cte) not in (2, 3):
        raise ValueError("With CTE must contain a name, query, and optional columns")
    name, query = cte[0], cte[1]
    _require_alias(name, "With name")
    _require_query(query, "With query")
    columns: tuple[str, ...] = ()
    if len(cte) == 3:
        raw_columns = cte[2]
        if isinstance(raw_columns, (str, bytes)) or not isinstance(raw_columns, Iterable):
            raise TypeError("With columns must be an ordered iterable of strings")
        columns = tuple(cast("str", column) for column in raw_columns)
        for column in columns:
            _require_alias(column, "With column")
    return (cast("str", name), cast("Query", query), columns)


@dataclass(frozen=True)
class Asc(Fragment):
    expression: Fragment

    def __post_init__(self) -> None:
        _require_fragment(self.expression, "Asc expression")

    @override
    def _render(self, context: _RenderContext) -> str:
        return f"{self.expression._render(context)} ASC"


@dataclass(frozen=True)
class Desc(Fragment):
    expression: Fragment

    def __post_init__(self) -> None:
        _require_fragment(self.expression, "Desc expression")

    @override
    def _render(self, context: _RenderContext) -> str:
        return f"{self.expression._render(context)} DESC"


@dataclass(frozen=True, init=False)
class OrderBy(Fragment):
    terms: tuple[Fragment, ...]

    def __init__(self, *terms: Fragment) -> None:
        if not terms:
            raise ValueError("OrderBy requires at least one expression")
        for term in terms:
            _require_fragment(term, "OrderBy term")
        object.__setattr__(self, "terms", terms)

    @override
    def _render(self, context: _RenderContext) -> str:
        return "ORDER BY " + ", ".join(term._render(context) for term in self.terms)


@dataclass(frozen=True)
class Limit(Fragment):
    """LIMIT clause using a non-negative integer literal or a bound Param."""

    count: int | Param

    def __post_init__(self) -> None:
        validate_count(self.count, name="Limit", param_type=Param)

    @override
    def _render(self, context: _RenderContext) -> str:
        return f"LIMIT {render_count(self.count, context)}"


@dataclass(frozen=True)
class Offset(Fragment):
    """OFFSET clause using a non-negative integer literal or a bound Param."""

    count: int | Param

    def __post_init__(self) -> None:
        validate_count(self.count, name="Offset", param_type=Param)

    @override
    def _render(self, context: _RenderContext) -> str:
        return f"OFFSET {render_count(self.count, context)}"


def _require_alias(alias: object, location: str) -> None:
    if not isinstance(alias, str):
        raise TypeError(f"{location} must be a string")
    if not alias:
        raise ValueError(f"{location} must not be empty")


def _quote_alias(alias: str) -> str:
    quote = '"'
    return quote + alias.replace(quote, quote * 2) + quote
