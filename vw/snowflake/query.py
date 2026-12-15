"""Snowflake query composition."""

from __future__ import annotations

from dataclasses import dataclass

from vw.snowflake.clauses import (
    From,
    GroupBy,
    Having,
    Join,
    Limit,
    Offset,
    On,
    OrderBy,
    Select,
    Using,
    Where,
    With,
    _SetOperation,
)
from vw.snowflake.core import SQL, Expression, Fragment, _RenderContext, _require_fragment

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
        context = _RenderContext(params={})
        return SQL(query=self._render_in_context(context), params=context.params)

    def _render_in_context(self, context: _RenderContext) -> str:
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
        has_limit = any(isinstance(clause, Limit) for clause in self.clauses)
        if not has_limit and any(isinstance(clause, Offset) for clause in self.clauses):
            raise ValueError("Snowflake Offset requires Limit")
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


def _clause_order(clause: Fragment) -> int:
    for index, clause_type in enumerate(_CLAUSE_ORDER):
        if isinstance(clause, clause_type):
            return index
    return len(_CLAUSE_ORDER)
