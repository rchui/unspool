"""ClickHouse query composition."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, overload

from typing_extensions import override

from vw.clickhouse.clauses import (
    As,
    Delete,
    From,
    GroupBy,
    Having,
    Into,
    Join,
    Limit,
    Offset,
    On,
    OrderBy,
    Select,
    Update,
    Using,
    Values,
    Where,
    With,
    _SetOperation,
)
from vw.clickhouse.core import (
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
        if any(isinstance(clause, (Into, Values)) for clause in self.clauses):
            raise ValueError("Into and Values must be used with an Insert statement")
        if any(isinstance(clause, Update) for clause in self.clauses):
            raise ValueError("Update must be used with an Alter statement")
        if any(isinstance(clause, Delete) for clause in self.clauses):
            raise ValueError("Delete must be used with an Alter statement")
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
class Alter:
    """ClickHouse ``ALTER TABLE`` mutation statement for Update and Delete clauses."""

    clauses: tuple[Fragment, ...]

    def __init__(self, *clauses: Fragment) -> None:
        for clause in clauses:
            _require_fragment(clause, "Alter clause")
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
        updates: list[Update] = []
        deletes: list[Delete] = []
        wheres: list[Where] = []
        for clause in self.clauses:
            if isinstance(clause, Table) or (isinstance(clause, As) and isinstance(clause.expression, Table)):
                targets.append(clause)
            elif isinstance(clause, Update):
                updates.append(clause)
            elif isinstance(clause, Delete):
                deletes.append(clause)
            elif isinstance(clause, Where):
                wheres.append(clause)
            elif isinstance(clause, From):
                raise ValueError("ClickHouse does not support From clauses in Alter statements")
            elif isinstance(clause, With):
                raise ValueError("ClickHouse does not support With clauses in Alter statements")
            elif isinstance(clause, Using):
                raise ValueError("ClickHouse does not support Using clauses in Alter statements")
            else:
                raise ValueError(
                    f"Alter does not support {type(clause).__name__} clauses; Alter requires exactly one Table target",
                )
        if not targets:
            raise ValueError("Alter requires exactly one Table target")
        if len(targets) > 1:
            raise ValueError("Alter allows at most one Table target")
        if isinstance(targets[0], As):
            raise ValueError("ClickHouse Alter does not support As aliased targets")
        if not updates and not deletes:
            raise ValueError("Alter requires exactly one Update or Delete clause")
        if len(updates) > 1:
            raise ValueError("Alter allows at most one Update clause")
        if len(deletes) > 1:
            raise ValueError("Alter allows at most one Delete clause")
        if updates and deletes:
            raise ValueError("Alter allows at most one mutation clause; cannot combine Update and Delete")
        if len(wheres) > 1:
            raise ValueError("Alter allows at most one Where clause")
        if not wheres:
            raise ValueError("ClickHouse Alter requires Where")
        target_sql = targets[0]._render(context)
        mutation = updates[0] if updates else deletes[0]
        return f"ALTER TABLE {target_sql} {mutation._render(context)} {wheres[0]._render(context)}"


def _clause_order(clause: Fragment) -> int:
    for index, clause_type in enumerate(_CLAUSE_ORDER):
        if isinstance(clause, clause_type):
            return index
    return len(_CLAUSE_ORDER)


@overload
def render(statement: Query | Insert | Alter) -> SQL[dict[str, Any]]: ...


@overload
def render(statement: Query | Insert | Alter, *, paramstyle: NamedParamStyle) -> SQL[dict[str, Any]]: ...


@overload
def render(statement: Query | Insert | Alter, *, paramstyle: PositionalParamStyle) -> SQL[tuple[Any, ...]]: ...


@overload
def render(
    statement: Query | Insert | Alter,
    *,
    paramstyle: ParamStyle,
) -> SQL[dict[str, Any] | tuple[Any, ...]]: ...


def render(
    statement: Query | Insert | Alter,
    *,
    paramstyle: ParamStyle = DEFAULT_PARAMSTYLE,
) -> SQL[Any]:
    """Render a complete statement with the requested parameter style."""
    if not isinstance(statement, (Query, Insert, Alter)):
        raise TypeError("render requires a ClickHouse Query, Insert, or Alter")
    return statement.render(paramstyle=paramstyle)
