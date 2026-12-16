"""PostgreSQL query composition."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, overload

from typing_extensions import override

from vw.postgres.clauses import (
    As,
    Cascade,
    Default,
    DefaultValues,
    From,
    GroupBy,
    Having,
    IfExists,
    IfNotExists,
    Into,
    Join,
    Limit,
    NotNull,
    Offset,
    On,
    OrderBy,
    PrimaryKey,
    Restrict,
    Returning,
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
from vw.postgres.core import (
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
    Limit,
    Offset,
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
        if any(isinstance(clause, (Into, Values, DefaultValues)) for clause in self.clauses):
            raise ValueError("Into, Values, and DefaultValues must be used with an Insert statement")
        if any(isinstance(clause, Set) for clause in self.clauses):
            raise ValueError("Set must be used with an Update statement")
        if any(isinstance(clause, Returning) for clause in self.clauses):
            raise ValueError("Returning must be used with an Update statement or Delete statement")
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
        return any(isinstance(clause, (With, _SetOperation, OrderBy, Limit, Offset)) for clause in self.clauses)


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
    defaults_clauses = tuple(clause for clause in rest if isinstance(clause, DefaultValues))
    if len(values_clauses) > 1:
        raise ValueError("Insert allows at most one Values clause")
    if len(defaults_clauses) > 1:
        raise ValueError("Insert allows at most one DefaultValues clause")

    if selects:
        if values_clauses or defaults_clauses:
            raise ValueError("Insert cannot combine Select with Values or DefaultValues")
        return _InsertPlan(into, with_clause, rest, "select", with_before_insert=True)

    if values_clauses and defaults_clauses:
        raise ValueError("Insert accepts only one of Values or DefaultValues")
    if not values_clauses and not defaults_clauses:
        raise ValueError("Insert requires Values, DefaultValues, or Select")
    if len(rest) != 1:
        raise ValueError("Insert with Values or DefaultValues cannot include other clauses")
    if with_clause is not None and not True:
        raise ValueError("Insert With requires Select for this dialect")

    if defaults_clauses:
        if into.columns:
            raise ValueError("DefaultValues cannot be combined with Into columns")
        return _InsertPlan(into, with_clause, rest, "default", with_before_insert=True)

    values_clause = values_clauses[0]
    if into.columns:
        rows = values_clause.rows
        if len(rows[0]) != len(into.columns):
            raise ValueError("Values row width must match Into column count")
    return _InsertPlan(into, with_clause, rest, "values", with_before_insert=True)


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
        returnings: list[Returning] = []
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
            elif isinstance(clause, Returning):
                returnings.append(clause)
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
        if len(returnings) > 1:
            raise ValueError("Update allows at most one Returning clause")
        with_sql = withs[0]._render(context) if withs else None
        target = targets[0]
        target_sql = target._render(context)
        statement = f"UPDATE {target_sql} {sets[0]._render(context)}"
        if froms:
            statement += " " + froms[0]._render(context)
        if wheres:
            statement += " " + wheres[0]._render(context)
        if returnings:
            statement += " " + returnings[0]._render(context)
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
        usings: list[Using] = []
        wheres: list[Where] = []
        returnings: list[Returning] = []
        for clause in self.clauses:
            if isinstance(clause, Table) or (isinstance(clause, As) and isinstance(clause.expression, Table)):
                targets.append(clause)
            elif isinstance(clause, With):
                withs.append(clause)
            elif isinstance(clause, Using):
                usings.append(clause)
            elif isinstance(clause, Where):
                wheres.append(clause)
            elif isinstance(clause, Returning):
                returnings.append(clause)
            elif isinstance(clause, From):
                raise ValueError("PostgreSQL does not support From clauses in Delete statements")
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
        if len(usings) > 1:
            raise ValueError("Delete allows at most one Using clause")
        if len(wheres) > 1:
            raise ValueError("Delete allows at most one Where clause")
        if len(returnings) > 1:
            raise ValueError("Delete allows at most one Returning clause")
        if usings and usings[0].columns:
            raise ValueError("PostgreSQL Delete Using requires table sources")
        with_sql = withs[0]._render(context) if withs else None
        target_sql = targets[0]._render(context)
        statement = f"DELETE FROM {target_sql}"
        if usings:
            statement += " " + usings[0]._render(context)
        if wheres:
            statement += " " + wheres[0]._render(context)
        if returnings:
            statement += " " + returnings[0]._render(context)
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
        if_not_exists: IfNotExists | None = None
        for clause in self.clauses:
            if isinstance(clause, Table):
                tables.append(clause)
            elif isinstance(clause, TableColumn):
                columns.append(clause)
            elif isinstance(clause, IfNotExists):
                if if_not_exists is not None:
                    raise ValueError("Create allows at most one IfNotExists clause")
                if_not_exists = clause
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
            key = column.column.name
            if key in seen:
                raise ValueError(f"Duplicate Create column: {column.column.name}")
            seen.add(key)
        if sum(isinstance(constraint, PrimaryKey) for column in columns for constraint in column.constraints) > 1:
            raise ValueError("Create allows at most one PrimaryKey constraint")
        prefix = "CREATE TABLE"
        if if_not_exists is not None:
            prefix += " " + if_not_exists._render(context)
        rendered_columns = ", ".join(column._render(context) for column in columns)
        return f"{prefix} {tables[0]._render(context)} ({rendered_columns})"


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
        if_exists: IfExists | None = None
        cascade: Cascade | None = None
        restrict: Restrict | None = None
        for clause in self.clauses:
            if isinstance(clause, Table):
                tables.append(clause)
            elif isinstance(clause, IfExists):
                if if_exists is not None:
                    raise ValueError("Drop allows at most one IfExists clause")
                if_exists = clause
            elif isinstance(clause, Cascade):
                if cascade is not None:
                    raise ValueError("Drop allows at most one Cascade clause")
                cascade = clause
            elif isinstance(clause, Restrict):
                if restrict is not None:
                    raise ValueError("Drop allows at most one Restrict clause")
                restrict = clause
            else:
                raise ValueError(
                    f"Drop does not support {type(clause).__name__} clauses; Drop requires exactly one Table target",
                )
        if not tables:
            raise ValueError("Drop requires exactly one Table target")
        if len(tables) > 1:
            raise ValueError("Drop allows at most one Table target")
        if cascade is not None and restrict is not None:
            raise ValueError("Drop cannot combine Cascade and Restrict clauses")
        prefix = "DROP TABLE"
        if if_exists is not None:
            prefix += " " + if_exists._render(context)
        rendered = f"{prefix} {tables[0]._render(context)}"
        if cascade is not None:
            rendered += " " + cascade._render(context)
        elif restrict is not None:
            rendered += " " + restrict._render(context)
        return rendered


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
        raise TypeError("render requires a PostgreSQL Query, Insert, Update, Delete, Create, Drop, or Truncate")
    return statement.render(paramstyle=paramstyle)
