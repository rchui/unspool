"""Snowflake query composition."""

from __future__ import annotations

from dataclasses import dataclass

from vw.snowflake.clauses import From, Join, Limit, Offset, On, OrderBy, Select, Using, Where
from vw.snowflake.core import SQL, Fragment, _RenderContext, _require_fragment


@dataclass(frozen=True, init=False)
class Query:
    clauses: tuple[Fragment, ...]

    def __init__(self, *clauses: Fragment) -> None:
        for clause in clauses:
            _require_fragment(clause, "Query clause")
        object.__setattr__(self, "clauses", clauses)

    def render(self) -> SQL:
        selects = sum(isinstance(clause, Select) for clause in self.clauses)
        if selects != 1:
            raise ValueError("Query requires exactly one Select clause")
        for clause_type in (From, Where, OrderBy, Limit, Offset):
            if sum(isinstance(clause, clause_type) for clause in self.clauses) > 1:
                raise ValueError(f"Query allows at most one {clause_type.__name__} clause")
        has_limit = any(isinstance(clause, Limit) for clause in self.clauses)
        if not has_limit and any(isinstance(clause, Offset) for clause in self.clauses):
            raise ValueError("Snowflake Offset requires Limit")
        if any(isinstance(clause, Join) for clause in self.clauses):
            raise ValueError("Join must be used inside a From clause")
        if any(isinstance(clause, On) for clause in self.clauses):
            raise ValueError("On must be used inside a Join clause")
        if any(isinstance(clause, Using) for clause in self.clauses):
            raise ValueError("Using must be used inside a Join clause")
        context = _RenderContext(params={})
        order = {Select: 0, From: 1, Where: 2, OrderBy: 3, Limit: 4, Offset: 5}
        indexed = sorted(enumerate(self.clauses), key=lambda item: (order.get(type(item[1]), 99), item[0]))
        rendered = [clause._render(context) for _, clause in indexed]
        return SQL(query=" ".join(rendered), params=context.params)
