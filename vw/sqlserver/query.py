"""SQL Server query composition."""

from __future__ import annotations

from dataclasses import dataclass

from vw._args import plan_insert
from vw.sqlserver.clauses import (
    DefaultValues,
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
    Values,
    Where,
    With,
    _SetOperation,
)
from vw.sqlserver.core import SQL, Expression, Fragment, _RenderContext, _require_fragment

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

    def _render(self, context: _RenderContext) -> str:
        return f"({self._render_in_context(context)})"

    def render(self) -> SQL:
        context = _RenderContext(params=[])
        return SQL(query=self._render_in_context(context), params=tuple(context.params))

    def _render_in_context(self, context: _RenderContext) -> str:
        if any(isinstance(clause, (Into, Values, DefaultValues)) for clause in self.clauses):
            raise ValueError("Into, Values, and DefaultValues must be used with an Insert statement")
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
        offset_clause: Offset | None = None
        limit_clause: Limit | None = None
        has_order_by = False
        for clause in self.clauses:
            if isinstance(clause, Offset):
                offset_clause = clause
            elif isinstance(clause, Limit):
                limit_clause = clause
            elif isinstance(clause, OrderBy):
                has_order_by = True
        if (limit_clause is not None or offset_clause is not None) and not has_order_by:
            raise ValueError("SQL Server Limit/Offset requires OrderBy")
        indexed = sorted(enumerate(self.clauses), key=lambda item: (_clause_order(item[1]), item[0]))
        rendered = [clause._render(context) for _, clause in indexed if not isinstance(clause, (Limit, Offset))]
        if offset_clause is not None:
            rendered.append(offset_clause._render(context))
        elif limit_clause is not None:
            rendered.append("OFFSET 0 ROWS")
        if limit_clause is not None:
            rendered.append(limit_clause._render(context))
        return " ".join(rendered)

    def _needs_parentheses_in_set_operation(self) -> bool:
        return any(isinstance(clause, (With, _SetOperation, OrderBy, Limit, Offset)) for clause in self.clauses)


@dataclass(frozen=True, init=False)
class Insert:
    clauses: tuple[Fragment, ...]

    def __init__(self, *clauses: Fragment) -> None:
        for clause in clauses:
            _require_fragment(clause, "Insert clause")
        object.__setattr__(self, "clauses", clauses)

    def render(self) -> SQL:
        context = _RenderContext(params=[])
        return SQL(query=self._render_in_context(context), params=tuple(context.params))

    def _render_in_context(self, context: _RenderContext) -> str:
        plan = plan_insert(
            self.clauses,
            into_type=Into,
            values_type=Values,
            default_values_type=DefaultValues,
            select_type=Select,
            with_type=With,
            with_before_insert=True,
        )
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


def _clause_order(clause: Fragment) -> int:
    for index, clause_type in enumerate(_CLAUSE_ORDER):
        if isinstance(clause, clause_type):
            return index
    return len(_CLAUSE_ORDER)
