"""Dialect-agnostic expression and count rendering mechanics."""

from __future__ import annotations

from typing import Any, ClassVar, Protocol

RAW_PRECEDENCE = 0
OR_PRECEDENCE = 1
AND_PRECEDENCE = 2
NOT_PRECEDENCE = 3
COMPARISON_PRECEDENCE = 4
ADDITIVE_PRECEDENCE = 5
MULTIPLICATIVE_PRECEDENCE = 6


class _Renderable(Protocol):
    def _render(self, context: Any) -> str: ...


class _PrecedenceRenderable(_Renderable, Protocol):
    __precedence__: ClassVar[int | None]


def render_count(count: int | _Renderable, context: Any) -> str:
    """Render a validated non-negative count or bound parameter."""
    if isinstance(count, bool):
        raise TypeError("count must be a non-negative integer or Param")
    if isinstance(count, int):
        return str(count)
    return count._render(context)


def render_boolean_operand(context: Any, condition: _PrecedenceRenderable, parent_precedence: int) -> str:
    rendered = condition._render(context)
    precedence = condition.__precedence__
    if precedence is None or precedence >= COMPARISON_PRECEDENCE or precedence == NOT_PRECEDENCE:
        return rendered
    if precedence != parent_precedence:
        return f"({rendered})"
    return rendered


def render_not(context: Any, condition: _PrecedenceRenderable) -> str:
    rendered = condition._render(context)
    precedence = condition.__precedence__
    if precedence is not None and precedence < NOT_PRECEDENCE:
        return f"NOT ({rendered})"
    return f"NOT {rendered}"


def render_operand(
    context: Any,
    expression: _PrecedenceRenderable,
    parent_precedence: int,
    *,
    wrap_equal: bool = False,
) -> str:
    rendered = expression._render(context)
    precedence = expression.__precedence__
    if precedence is None:
        return rendered
    if precedence < parent_precedence or (wrap_equal and precedence == parent_precedence):
        return f"({rendered})"
    return rendered


def render_binary(
    context: Any,
    left: _PrecedenceRenderable,
    right: _PrecedenceRenderable,
    operator: str,
    precedence: int,
) -> str:
    """Render a binary arithmetic operator, left-associative in every dialect.

    Same-precedence left children stay unwrapped to preserve natural chains,
    while same-precedence right children are wrapped to preserve explicit
    right-hand grouping.
    """
    left_sql = render_operand(context, left, precedence)
    right_sql = render_operand(context, right, precedence, wrap_equal=True)
    return f"{left_sql} {operator} {right_sql}"
