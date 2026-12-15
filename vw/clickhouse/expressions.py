"""ClickHouse expression fragments."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import ClassVar, cast

from vw._args import (
    AND_PRECEDENCE,
    NOT_PRECEDENCE,
    OR_PRECEDENCE,
    normalize_conditions,
    normalize_in_values,
    render_boolean_operand,
    render_not,
)
from vw.clickhouse.core import Fragment, _RenderContext, _require_fragment


@dataclass(frozen=True)
class Eq(Fragment):
    left: Fragment
    right: Fragment

    def __post_init__(self) -> None:
        _require_fragment(self.left, "Eq.left")
        _require_fragment(self.right, "Eq.right")

    def _render(self, context: _RenderContext) -> str:
        return f"{self.left._render(context)} = {self.right._render(context)}"


@dataclass(frozen=True)
class Ne(Fragment):
    left: Fragment
    right: Fragment

    def __post_init__(self) -> None:
        _require_fragment(self.left, "Ne.left")
        _require_fragment(self.right, "Ne.right")

    def _render(self, context: _RenderContext) -> str:
        return f"{self.left._render(context)} <> {self.right._render(context)}"


@dataclass(frozen=True)
class Lt(Fragment):
    left: Fragment
    right: Fragment

    def __post_init__(self) -> None:
        _require_fragment(self.left, "Lt.left")
        _require_fragment(self.right, "Lt.right")

    def _render(self, context: _RenderContext) -> str:
        return f"{self.left._render(context)} < {self.right._render(context)}"


@dataclass(frozen=True)
class Lte(Fragment):
    left: Fragment
    right: Fragment

    def __post_init__(self) -> None:
        _require_fragment(self.left, "Lte.left")
        _require_fragment(self.right, "Lte.right")

    def _render(self, context: _RenderContext) -> str:
        return f"{self.left._render(context)} <= {self.right._render(context)}"


@dataclass(frozen=True)
class Gt(Fragment):
    left: Fragment
    right: Fragment

    def __post_init__(self) -> None:
        _require_fragment(self.left, "Gt.left")
        _require_fragment(self.right, "Gt.right")

    def _render(self, context: _RenderContext) -> str:
        return f"{self.left._render(context)} > {self.right._render(context)}"


@dataclass(frozen=True)
class Gte(Fragment):
    left: Fragment
    right: Fragment

    def __post_init__(self) -> None:
        _require_fragment(self.left, "Gte.left")
        _require_fragment(self.right, "Gte.right")

    def _render(self, context: _RenderContext) -> str:
        return f"{self.left._render(context)} >= {self.right._render(context)}"


@dataclass(frozen=True, init=False)
class In(Fragment):
    left: Fragment
    values: tuple[Fragment, ...]

    def __init__(
        self,
        left: Fragment,
        *items: Fragment | Iterable[Fragment],
        values: Fragment | Iterable[Fragment] | None = None,
    ) -> None:
        raw = normalize_in_values(
            left,
            items,
            values,
            dialect="ClickHouse",
            fragment_type=Fragment,
            require=_require_fragment,
        )
        object.__setattr__(self, "left", left)
        object.__setattr__(self, "values", cast(tuple[Fragment, ...], raw))

    def _render(self, context: _RenderContext) -> str:
        values = ", ".join(value._render(context) for value in self.values)
        return f"{self.left._render(context)} IN ({values})"


@dataclass(frozen=True)
class IsNull(Fragment):
    expression: Fragment

    def __post_init__(self) -> None:
        _require_fragment(self.expression, "IsNull expression")

    def _render(self, context: _RenderContext) -> str:
        return f"{self.expression._render(context)} IS NULL"


@dataclass(frozen=True, init=False)
class And(Fragment):
    __precedence__: ClassVar[int | None] = AND_PRECEDENCE
    conditions: tuple[Fragment, ...]

    def __init__(self, *conditions: Fragment | Iterable[Fragment]) -> None:
        raw = normalize_conditions(
            conditions,
            name="And",
            dialect="ClickHouse",
            fragment_type=Fragment,
            require=_require_fragment,
        )
        object.__setattr__(self, "conditions", cast(tuple[Fragment, ...], raw))

    def _render(self, context: _RenderContext) -> str:
        return " AND ".join(render_boolean_operand(context, condition, AND_PRECEDENCE) for condition in self.conditions)


@dataclass(frozen=True, init=False)
class Or(Fragment):
    __precedence__: ClassVar[int | None] = OR_PRECEDENCE
    conditions: tuple[Fragment, ...]

    def __init__(self, *conditions: Fragment | Iterable[Fragment]) -> None:
        raw = normalize_conditions(
            conditions,
            name="Or",
            dialect="ClickHouse",
            fragment_type=Fragment,
            require=_require_fragment,
        )
        object.__setattr__(self, "conditions", cast(tuple[Fragment, ...], raw))

    def _render(self, context: _RenderContext) -> str:
        return " OR ".join(render_boolean_operand(context, condition, OR_PRECEDENCE) for condition in self.conditions)


@dataclass(frozen=True)
class Not(Fragment):
    __precedence__: ClassVar[int | None] = NOT_PRECEDENCE
    condition: Fragment

    def __post_init__(self) -> None:
        _require_fragment(self.condition, "Not condition")

    def _render(self, context: _RenderContext) -> str:
        return render_not(context, self.condition)
