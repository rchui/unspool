"""SQL Server query composition."""

from __future__ import annotations

from dataclasses import dataclass

from vw.sqlserver.clauses import From, Join, Limit, Offset, On, OrderBy, Select, Where
from vw.sqlserver.core import SQL, Fragment, _RenderContext, _require_fragment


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
        context = _RenderContext(params=[])
        order = {Select: 0, From: 1, Where: 2, OrderBy: 3}
        indexed = sorted(enumerate(self.clauses), key=lambda item: (order.get(type(item[1]), 99), item[0]))
        rendered = [clause._render(context) for _, clause in indexed if not isinstance(clause, (Limit, Offset))]
        if offset_clause is not None:
            rendered.append(offset_clause._render(context))
        elif limit_clause is not None:
            rendered.append("OFFSET 0 ROWS")
        if limit_clause is not None:
            rendered.append(limit_clause._render(context))
        return SQL(query=" ".join(rendered), params=tuple(context.params))
