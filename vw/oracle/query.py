"""Oracle query composition."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, overload

from typing_extensions import override

from vw.oracle.clauses import (
    As,
    Cascade,
    Default,
    FetchFirst,
    From,
    GroupBy,
    Having,
    IfExists,
    IfNotExists,
    Into,
    Join,
    NotNull,
    Offset,
    On,
    OrderBy,
    PrimaryKey,
    Restrict,
    Select,
    Set,
    TableColumn,
    Unique,
    Using,
    Values,
    Where,
    With,
    _SetOperation,
)
from vw.oracle.core import (
    DEFAULT_PARAMSTYLE,
    SQL,
    Expression,
    Fragment,
    Table,
    _RenderContext,
    _require_fragment,
)

if TYPE_CHECKING:
    from vw.paramstyle import NamedParamStyle, ParamStyle, PositionalParamStyle


_CLAUSE_ORDER = (
    With,
    Select,
    From,
    Where,
    GroupBy,
    Having,
    _SetOperation,
    OrderBy,
    Offset,
    FetchFirst,
)


@dataclass(frozen=True, init=False)
class Query(Expression):
    clauses: tuple[Fragment, ...]

    def __init__(self, *clauses: Fragment) -> None:
        for clause in clauses:
            _require_fragment(clause, "Query clause")
        object.__setattr__(self, "clauses", clauses)

    @override
    def _render(self, context: _RenderContext) -> str:
        return f"({self._render_in_context(context)})"

    @overload
    def render(self) -> SQL[dict[str, Any]]: ...

    @overload
    def render(self, *, paramstyle: NamedParamStyle) -> SQL[dict[str, Any]]: ...

    @overload
    def render(self, *, paramstyle: PositionalParamStyle) -> SQL[tuple[Any, ...]]: ...

    @overload
    def render(self, *, paramstyle: ParamStyle) -> SQL[dict[str, Any] | tuple[Any, ...]]: ...

    def render(self, *, paramstyle: ParamStyle = DEFAULT_PARAMSTYLE) -> SQL[Any]:
        context = _RenderContext(paramstyle)
        return SQL(query=self._render_in_context(context), params=context.finish())

    def _render_in_context(self, context: _RenderContext) -> str:
        if any(isinstance(clause, (Into, Values)) for clause in self.clauses):
            raise ValueError("Into and Values must be used with an Insert statement")
        if any(isinstance(clause, Set) for clause in self.clauses):
            raise ValueError("Set must be used with an Update statement")
        if any(
            isinstance(clause, (TableColumn, IfNotExists, NotNull, PrimaryKey, Unique, Default))
            for clause in self.clauses
        ):
            raise ValueError("Create clauses must be used with a Create statement")
        if any(isinstance(clause, (IfExists, Cascade, Restrict)) for clause in self.clauses):
            raise ValueError("Drop clauses must be used with a Drop statement")
        selects = sum(isinstance(clause, Select) for clause in self.clauses)
        if selects != 1:
            raise ValueError("Query requires exactly one Select clause")
        for clause_type in _CLAUSE_ORDER:
            if clause_type is _SetOperation:
                continue
            if sum(isinstance(clause, clause_type) for clause in self.clauses) > 1:
                raise ValueError(f"Query allows at most one {clause_type.__name__} clause")
        if sum(isinstance(clause, _SetOperation) for clause in self.clauses) > 1:
            raise ValueError("Query allows at most one set operation clause")
        if any(isinstance(clause, Join) for clause in self.clauses):
            raise ValueError("Join must be used inside a From clause")
        if any(isinstance(clause, On) for clause in self.clauses):
            raise ValueError("On must be used inside a Join clause")
        if any(isinstance(clause, Using) for clause in self.clauses):
            raise ValueError("Using must be used inside a Join clause")
        indexed = sorted(enumerate(self.clauses), key=lambda item: (_clause_order(item[1]), item[0]))
        return " ".join(clause._render(context) for _, clause in indexed)

    def _needs_parentheses_in_set_operation(self) -> bool:
        return any(isinstance(clause, (With, _SetOperation, OrderBy, FetchFirst, Offset)) for clause in self.clauses)


@dataclass(frozen=True)
class _InsertPlan:
    into: Into
    with_clause: With | None
    body: tuple[Fragment, ...]
    source_kind: str
    with_before_insert: bool


def _plan_insert(clauses: tuple[Fragment, ...]) -> _InsertPlan:
    intos = [clause for clause in clauses if isinstance(clause, Into)]
    if not intos:
        raise ValueError("Insert requires exactly one Into clause")
    if len(intos) > 1:
        raise ValueError("Insert allows at most one Into clause")
    into = intos[0]

    body_all = tuple(clause for clause in clauses if not isinstance(clause, Into))
    withs = [clause for clause in body_all if isinstance(clause, With)]
    if len(withs) > 1:
        raise ValueError("Insert allows at most one With clause")
    with_clause = withs[0] if withs else None
    rest = tuple(clause for clause in body_all if not isinstance(clause, With))

    selects = sum(isinstance(clause, Select) for clause in rest)
    values_clauses = tuple(clause for clause in rest if isinstance(clause, Values))
    if len(values_clauses) > 1:
        raise ValueError("Insert allows at most one Values clause")

    if selects:
        if values_clauses:
            raise ValueError("Insert cannot combine Select with Values or DefaultValues")
        return _InsertPlan(into, with_clause, rest, "select", with_before_insert=False)

    if not values_clauses:
        raise ValueError("Insert requires Values, DefaultValues, or Select")
    if len(rest) != 1:
        raise ValueError("Insert with Values or DefaultValues cannot include other clauses")
    if with_clause is not None:
        raise ValueError("Insert With requires Select for this dialect")
    values_clause = values_clauses[0]
    if into.columns:
        rows = values_clause.rows
        if len(rows[0]) != len(into.columns):
            raise ValueError("Values row width must match Into column count")
    return _InsertPlan(into, with_clause, rest, "values", with_before_insert=False)


@dataclass(frozen=True, init=False)
class Insert:
    clauses: tuple[Fragment, ...]

    def __init__(self, *clauses: Fragment) -> None:
        for clause in clauses:
            _require_fragment(clause, "Insert clause")
        object.__setattr__(self, "clauses", clauses)

    @overload
    def render(self) -> SQL[dict[str, Any]]: ...

    @overload
    def render(self, *, paramstyle: NamedParamStyle) -> SQL[dict[str, Any]]: ...

    @overload
    def render(self, *, paramstyle: PositionalParamStyle) -> SQL[tuple[Any, ...]]: ...

    @overload
    def render(self, *, paramstyle: ParamStyle) -> SQL[dict[str, Any] | tuple[Any, ...]]: ...

    def render(self, *, paramstyle: ParamStyle = DEFAULT_PARAMSTYLE) -> SQL[Any]:
        context = _RenderContext(paramstyle)
        return SQL(query=self._render_in_context(context), params=context.finish())

    def _render_in_context(self, context: _RenderContext) -> str:
        plan = _plan_insert(self.clauses)
        into_sql = plan.into._render(context)
        if plan.source_kind == "select":
            if plan.with_clause is not None and not plan.with_before_insert:
                body_clauses = (plan.with_clause, *plan.body)
                body_sql = Query(*body_clauses)._render_in_context(context)
                return f"INSERT {into_sql} {body_sql}"
            body_sql = Query(*plan.body)._render_in_context(context)
            statement = f"INSERT {into_sql} {body_sql}"
            if plan.with_clause is not None:
                return f"{plan.with_clause._render(context)} {statement}"
            return statement
        body_sql = plan.body[0]._render(context)
        statement = f"INSERT {into_sql} {body_sql}"
        if plan.with_clause is not None:
            return f"{plan.with_clause._render(context)} {statement}"
        return statement


@dataclass(frozen=True, init=False)
class Update:
    clauses: tuple[Fragment, ...]

    def __init__(self, *clauses: Fragment) -> None:
        for clause in clauses:
            _require_fragment(clause, "Update clause")
        object.__setattr__(self, "clauses", clauses)

    @overload
    def render(self) -> SQL[dict[str, Any]]: ...

    @overload
    def render(self, *, paramstyle: NamedParamStyle) -> SQL[dict[str, Any]]: ...

    @overload
    def render(self, *, paramstyle: PositionalParamStyle) -> SQL[tuple[Any, ...]]: ...

    @overload
    def render(self, *, paramstyle: ParamStyle) -> SQL[dict[str, Any] | tuple[Any, ...]]: ...

    def render(self, *, paramstyle: ParamStyle = DEFAULT_PARAMSTYLE) -> SQL[Any]:
        context = _RenderContext(paramstyle)
        return SQL(query=self._render_in_context(context), params=context.finish())

    def _render_in_context(self, context: _RenderContext) -> str:
        targets: list[Fragment] = []
        sets: list[Set] = []
        withs: list[With] = []
        froms: list[From] = []
        wheres: list[Where] = []
        for clause in self.clauses:
            if isinstance(clause, Table) or (isinstance(clause, As) and isinstance(clause.expression, Table)):
                targets.append(clause)
            elif isinstance(clause, Set):
                sets.append(clause)
            elif isinstance(clause, With):
                withs.append(clause)
            elif isinstance(clause, From):
                froms.append(clause)
            elif isinstance(clause, Where):
                wheres.append(clause)
            else:
                raise ValueError(
                    f"Update does not support {type(clause).__name__} clauses; Update requires exactly one Table target",
                )
        if not targets:
            raise ValueError("Update requires exactly one Table target")
        if len(targets) > 1:
            raise ValueError("Update allows at most one Table target")
        if not sets:
            raise ValueError("Update requires exactly one Set clause")
        if len(sets) > 1:
            raise ValueError("Update allows at most one Set clause")
        if len(withs) > 1:
            raise ValueError("Update allows at most one With clause")
        if len(froms) > 1:
            raise ValueError("Update allows at most one From clause")
        if len(wheres) > 1:
            raise ValueError("Update allows at most one Where clause")
        if froms:
            raise ValueError("Oracle does not support From clauses in Update statements")
        with_sql = withs[0]._render(context) if withs else None
        target = targets[0]
        target_sql = target._render_table(context) if isinstance(target, As) else target._render(context)
        statement = f"UPDATE {target_sql} {sets[0]._render(context)}"
        if wheres:
            statement += " " + wheres[0]._render(context)
        if with_sql is not None:
            return f"{with_sql} {statement}"
        return statement


@dataclass(frozen=True, init=False)
class Delete:
    clauses: tuple[Fragment, ...]

    def __init__(self, *clauses: Fragment) -> None:
        for clause in clauses:
            _require_fragment(clause, "Delete clause")
        object.__setattr__(self, "clauses", clauses)

    @overload
    def render(self) -> SQL[dict[str, Any]]: ...

    @overload
    def render(self, *, paramstyle: NamedParamStyle) -> SQL[dict[str, Any]]: ...

    @overload
    def render(self, *, paramstyle: PositionalParamStyle) -> SQL[tuple[Any, ...]]: ...

    @overload
    def render(self, *, paramstyle: ParamStyle) -> SQL[dict[str, Any] | tuple[Any, ...]]: ...

    def render(self, *, paramstyle: ParamStyle = DEFAULT_PARAMSTYLE) -> SQL[Any]:
        context = _RenderContext(paramstyle)
        return SQL(query=self._render_in_context(context), params=context.finish())

    def _render_in_context(self, context: _RenderContext) -> str:
        targets: list[Fragment] = []
        withs: list[With] = []
        wheres: list[Where] = []
        for clause in self.clauses:
            if isinstance(clause, Table) or (isinstance(clause, As) and isinstance(clause.expression, Table)):
                targets.append(clause)
            elif isinstance(clause, With):
                withs.append(clause)
            elif isinstance(clause, Where):
                wheres.append(clause)
            elif isinstance(clause, From):
                raise ValueError("Oracle does not support From clauses in Delete statements")
            elif isinstance(clause, Using):
                raise ValueError("Oracle does not support Using clauses in Delete statements")
            else:
                raise ValueError(
                    f"Delete does not support {type(clause).__name__} clauses; Delete requires exactly one Table target",
                )
        if not targets:
            raise ValueError("Delete requires exactly one Table target")
        if len(targets) > 1:
            raise ValueError("Delete allows at most one Table target")
        if len(withs) > 1:
            raise ValueError("Delete allows at most one With clause")
        if len(wheres) > 1:
            raise ValueError("Delete allows at most one Where clause")
        with_sql = withs[0]._render(context) if withs else None
        target = targets[0]
        target_sql = target._render_table(context) if isinstance(target, As) else target._render(context)
        statement = f"DELETE FROM {target_sql}"
        if wheres:
            statement += " " + wheres[0]._render(context)
        if with_sql is not None:
            return f"{with_sql} {statement}"
        return statement


@dataclass(frozen=True, init=False)
class Create:
    clauses: tuple[Fragment, ...]

    def __init__(self, *clauses: Fragment) -> None:
        for clause in clauses:
            _require_fragment(clause, "Create clause")
        object.__setattr__(self, "clauses", clauses)

    @overload
    def render(self) -> SQL[dict[str, Any]]: ...

    @overload
    def render(self, *, paramstyle: NamedParamStyle) -> SQL[dict[str, Any]]: ...

    @overload
    def render(self, *, paramstyle: PositionalParamStyle) -> SQL[tuple[Any, ...]]: ...

    @overload
    def render(self, *, paramstyle: ParamStyle) -> SQL[dict[str, Any] | tuple[Any, ...]]: ...

    def render(self, *, paramstyle: ParamStyle = DEFAULT_PARAMSTYLE) -> SQL[Any]:
        context = _RenderContext(paramstyle)
        return SQL(query=self._render_in_context(context), params=context.finish())

    def _render_in_context(self, context: _RenderContext) -> str:
        tables: list[Table] = []
        columns: list[TableColumn] = []
        for clause in self.clauses:
            if isinstance(clause, Table):
                tables.append(clause)
            elif isinstance(clause, TableColumn):
                columns.append(clause)
            elif isinstance(clause, IfNotExists):
                raise ValueError("Oracle does not support IfNotExists clauses in Create statements")
            else:
                raise ValueError(
                    f"Create does not support {type(clause).__name__} clauses; Create requires exactly one Table target",
                )
        if not tables:
            raise ValueError("Create requires exactly one Table target")
        if len(tables) > 1:
            raise ValueError("Create allows at most one Table target")
        if not columns:
            raise ValueError("Create requires at least one TableColumn")
        seen: set[str] = set()
        for column in columns:
            key = column.column.name.upper() if not column.column.preserve_case else column.column.name
            if key in seen:
                raise ValueError(f"Duplicate Create column: {column.column.name}")
            seen.add(key)
        if sum(isinstance(constraint, PrimaryKey) for column in columns for constraint in column.constraints) > 1:
            raise ValueError("Create allows at most one PrimaryKey constraint")
        rendered_columns = ", ".join(column._render(context) for column in columns)
        return f"CREATE TABLE {tables[0]._render(context)} ({rendered_columns})"


@dataclass(frozen=True, init=False)
class Drop:
    clauses: tuple[Fragment, ...]

    def __init__(self, *clauses: Fragment) -> None:
        for clause in clauses:
            _require_fragment(clause, "Drop clause")
        object.__setattr__(self, "clauses", clauses)

    @overload
    def render(self) -> SQL[dict[str, Any]]: ...

    @overload
    def render(self, *, paramstyle: NamedParamStyle) -> SQL[dict[str, Any]]: ...

    @overload
    def render(self, *, paramstyle: PositionalParamStyle) -> SQL[tuple[Any, ...]]: ...

    @overload
    def render(self, *, paramstyle: ParamStyle) -> SQL[dict[str, Any] | tuple[Any, ...]]: ...

    def render(self, *, paramstyle: ParamStyle = DEFAULT_PARAMSTYLE) -> SQL[Any]:
        context = _RenderContext(paramstyle)
        return SQL(query=self._render_in_context(context), params=context.finish())

    def _render_in_context(self, context: _RenderContext) -> str:
        tables: list[Table] = []
        for clause in self.clauses:
            if isinstance(clause, Table):
                tables.append(clause)
            elif isinstance(clause, IfExists):
                raise ValueError("Oracle does not support IfExists clauses in Drop statements")
            elif isinstance(clause, Cascade):
                raise ValueError("Oracle does not support Cascade clauses in Drop statements")
            elif isinstance(clause, Restrict):
                raise ValueError("Oracle does not support Restrict clauses in Drop statements")
            else:
                raise ValueError(
                    f"Drop does not support {type(clause).__name__} clauses; Drop requires exactly one Table target",
                )
        if not tables:
            raise ValueError("Drop requires exactly one Table target")
        if len(tables) > 1:
            raise ValueError("Drop allows at most one Table target")
        prefix = "DROP TABLE"
        return f"{prefix} {tables[0]._render(context)}"


@dataclass(frozen=True, init=False)
class Truncate:
    clauses: tuple[Fragment, ...]

    def __init__(self, *clauses: Fragment) -> None:
        for clause in clauses:
            _require_fragment(clause, "Truncate clause")
        object.__setattr__(self, "clauses", clauses)

    @overload
    def render(self) -> SQL[dict[str, Any]]: ...

    @overload
    def render(self, *, paramstyle: NamedParamStyle) -> SQL[dict[str, Any]]: ...

    @overload
    def render(self, *, paramstyle: PositionalParamStyle) -> SQL[tuple[Any, ...]]: ...

    @overload
    def render(self, *, paramstyle: ParamStyle) -> SQL[dict[str, Any] | tuple[Any, ...]]: ...

    def render(self, *, paramstyle: ParamStyle = DEFAULT_PARAMSTYLE) -> SQL[Any]:
        context = _RenderContext(paramstyle)
        return SQL(query=self._render_in_context(context), params=context.finish())

    def _render_in_context(self, context: _RenderContext) -> str:
        tables: list[Table] = []
        for clause in self.clauses:
            if isinstance(clause, Table):
                tables.append(clause)
            else:
                raise ValueError(
                    f"Truncate does not support {type(clause).__name__} clauses; Truncate requires exactly one Table target",
                )
        if not tables:
            raise ValueError("Truncate requires exactly one Table target")
        if len(tables) > 1:
            raise ValueError("Truncate allows at most one Table target")
        return f"TRUNCATE TABLE {tables[0]._render(context)}"


def _clause_order(clause: Fragment) -> int:
    for index, clause_type in enumerate(_CLAUSE_ORDER):
        if isinstance(clause, clause_type):
            return index
    return len(_CLAUSE_ORDER)


@overload
def render(statement: Query | Insert | Update | Delete | Create | Drop | Truncate) -> SQL[dict[str, Any]]: ...


@overload
def render(
    statement: Query | Insert | Update | Delete | Create | Drop | Truncate, *, paramstyle: NamedParamStyle
) -> SQL[dict[str, Any]]: ...


@overload
def render(
    statement: Query | Insert | Update | Delete | Create | Drop | Truncate, *, paramstyle: PositionalParamStyle
) -> SQL[tuple[Any, ...]]: ...


@overload
def render(
    statement: Query | Insert | Update | Delete | Create | Drop | Truncate,
    *,
    paramstyle: ParamStyle,
) -> SQL[dict[str, Any] | tuple[Any, ...]]: ...


def render(
    statement: Query | Insert | Update | Delete | Create | Drop | Truncate,
    *,
    paramstyle: ParamStyle = DEFAULT_PARAMSTYLE,
) -> SQL[Any]:
    """Render a complete statement with the requested parameter style."""
    if not isinstance(statement, (Query, Insert, Update, Delete, Create, Drop, Truncate)):
        raise TypeError("render requires an Oracle Query, Insert, Update, Delete, Create, Drop, or Truncate")
    return statement.render(paramstyle=paramstyle)
