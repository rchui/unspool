"""ClickHouse expression fragments."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, ClassVar, cast

from typing_extensions import override

from vw.clickhouse.core import DataType, Expression, TypeSpec, _RenderContext, _require_expression
from vw.internal.normalize import (
    normalize_arguments,
    normalize_case_branches,
    normalize_conditions,
    normalize_in_values,
)
from vw.internal.render import (
    ADDITIVE_PRECEDENCE,
    AND_PRECEDENCE,
    COMPARISON_PRECEDENCE,
    MULTIPLICATIVE_PRECEDENCE,
    NOT_PRECEDENCE,
    OR_PRECEDENCE,
    RAW_PRECEDENCE,
    render_binary,
    render_boolean_operand,
    render_not,
    render_operand,
)
from vw.internal.validate import normalize_function_name

if TYPE_CHECKING:
    from collections.abc import Iterable

    from vw.clickhouse.query import Query


@dataclass(frozen=True)
class Eq(Expression):
    __precedence__: ClassVar[int | None] = COMPARISON_PRECEDENCE
    left: Expression
    right: Expression

    def __post_init__(self) -> None:
        _require_expression(self.left, "Eq.left")
        _require_expression(self.right, "Eq.right")

    @override
    def _render(self, context: _RenderContext) -> str:
        left = render_operand(context, self.left, COMPARISON_PRECEDENCE, wrap_equal=True)
        right = render_operand(context, self.right, COMPARISON_PRECEDENCE, wrap_equal=True)
        return f"{left} = {right}"


@dataclass(frozen=True)
class Ne(Expression):
    __precedence__: ClassVar[int | None] = COMPARISON_PRECEDENCE
    left: Expression
    right: Expression

    def __post_init__(self) -> None:
        _require_expression(self.left, "Ne.left")
        _require_expression(self.right, "Ne.right")

    @override
    def _render(self, context: _RenderContext) -> str:
        left = render_operand(context, self.left, COMPARISON_PRECEDENCE, wrap_equal=True)
        right = render_operand(context, self.right, COMPARISON_PRECEDENCE, wrap_equal=True)
        return f"{left} <> {right}"


@dataclass(frozen=True)
class Lt(Expression):
    __precedence__: ClassVar[int | None] = COMPARISON_PRECEDENCE
    left: Expression
    right: Expression

    def __post_init__(self) -> None:
        _require_expression(self.left, "Lt.left")
        _require_expression(self.right, "Lt.right")

    @override
    def _render(self, context: _RenderContext) -> str:
        left = render_operand(context, self.left, COMPARISON_PRECEDENCE, wrap_equal=True)
        right = render_operand(context, self.right, COMPARISON_PRECEDENCE, wrap_equal=True)
        return f"{left} < {right}"


@dataclass(frozen=True)
class Lte(Expression):
    __precedence__: ClassVar[int | None] = COMPARISON_PRECEDENCE
    left: Expression
    right: Expression

    def __post_init__(self) -> None:
        _require_expression(self.left, "Lte.left")
        _require_expression(self.right, "Lte.right")

    @override
    def _render(self, context: _RenderContext) -> str:
        left = render_operand(context, self.left, COMPARISON_PRECEDENCE, wrap_equal=True)
        right = render_operand(context, self.right, COMPARISON_PRECEDENCE, wrap_equal=True)
        return f"{left} <= {right}"


@dataclass(frozen=True)
class Gt(Expression):
    __precedence__: ClassVar[int | None] = COMPARISON_PRECEDENCE
    left: Expression
    right: Expression

    def __post_init__(self) -> None:
        _require_expression(self.left, "Gt.left")
        _require_expression(self.right, "Gt.right")

    @override
    def _render(self, context: _RenderContext) -> str:
        left = render_operand(context, self.left, COMPARISON_PRECEDENCE, wrap_equal=True)
        right = render_operand(context, self.right, COMPARISON_PRECEDENCE, wrap_equal=True)
        return f"{left} > {right}"


@dataclass(frozen=True)
class Gte(Expression):
    __precedence__: ClassVar[int | None] = COMPARISON_PRECEDENCE
    left: Expression
    right: Expression

    def __post_init__(self) -> None:
        _require_expression(self.left, "Gte.left")
        _require_expression(self.right, "Gte.right")

    @override
    def _render(self, context: _RenderContext) -> str:
        left = render_operand(context, self.left, COMPARISON_PRECEDENCE, wrap_equal=True)
        right = render_operand(context, self.right, COMPARISON_PRECEDENCE, wrap_equal=True)
        return f"{left} >= {right}"


@dataclass(frozen=True)
class Like(Expression):
    __precedence__: ClassVar[int | None] = COMPARISON_PRECEDENCE
    expression: Expression
    pattern: Expression
    escape: Expression | None = None

    def __post_init__(self) -> None:
        _require_expression(self.expression, "Like expression")
        _require_expression(self.pattern, "Like pattern")
        if self.escape is not None:
            _require_expression(self.escape, "Like escape")

    @override
    def _render(self, context: _RenderContext) -> str:
        expression = render_operand(context, self.expression, COMPARISON_PRECEDENCE, wrap_equal=True)
        pattern = render_operand(context, self.pattern, COMPARISON_PRECEDENCE, wrap_equal=True)
        rendered = f"{expression} LIKE {pattern}"
        if self.escape is not None:
            escape = render_operand(context, self.escape, COMPARISON_PRECEDENCE, wrap_equal=True)
            rendered += f" ESCAPE {escape}"
        return rendered


@dataclass(frozen=True)
class Between(Expression):
    __precedence__: ClassVar[int | None] = COMPARISON_PRECEDENCE
    expression: Expression
    low: Expression
    high: Expression

    def __post_init__(self) -> None:
        _require_expression(self.expression, "Between expression")
        _require_expression(self.low, "Between low")
        _require_expression(self.high, "Between high")

    @override
    def _render(self, context: _RenderContext) -> str:
        expression = render_operand(context, self.expression, COMPARISON_PRECEDENCE, wrap_equal=True)
        low = render_operand(context, self.low, COMPARISON_PRECEDENCE, wrap_equal=True)
        high = render_operand(context, self.high, COMPARISON_PRECEDENCE, wrap_equal=True)
        return f"{expression} BETWEEN {low} AND {high}"


@dataclass(frozen=True, init=False)
class In(Expression):
    __precedence__: ClassVar[int | None] = COMPARISON_PRECEDENCE
    left: Expression
    values: tuple[Expression, ...]

    def __init__(
        self,
        left: Expression,
        *items: Expression | Iterable[Expression],
        values: Expression | Iterable[Expression] | None = None,
    ) -> None:
        raw = normalize_in_values(
            left,
            items,
            values,
            dialect="ClickHouse",
            fragment_type=Expression,
            require=_require_expression,
        )
        if any(_is_query(value) for value in raw) and len(raw) != 1:
            raise ValueError("In subquery must be the only value")
        object.__setattr__(self, "left", left)
        object.__setattr__(self, "values", cast("tuple[Expression, ...]", raw))

    @override
    def _render(self, context: _RenderContext) -> str:
        left = render_operand(context, self.left, COMPARISON_PRECEDENCE, wrap_equal=True)
        if len(self.values) == 1 and _is_query(self.values[0]):
            return f"{left} IN {self.values[0]._render(context)}"
        values = ", ".join(value._render(context) for value in self.values)
        return f"{left} IN ({values})"


@dataclass(frozen=True)
class IsNull(Expression):
    __precedence__: ClassVar[int | None] = COMPARISON_PRECEDENCE
    expression: Expression

    def __post_init__(self) -> None:
        _require_expression(self.expression, "IsNull expression")

    @override
    def _render(self, context: _RenderContext) -> str:
        expression = render_operand(context, self.expression, COMPARISON_PRECEDENCE, wrap_equal=True)
        return f"{expression} IS NULL"


@dataclass(frozen=True)
class IsNotNull(Expression):
    __precedence__: ClassVar[int | None] = COMPARISON_PRECEDENCE
    expression: Expression

    def __post_init__(self) -> None:
        _require_expression(self.expression, "IsNotNull expression")

    @override
    def _render(self, context: _RenderContext) -> str:
        expression = render_operand(context, self.expression, COMPARISON_PRECEDENCE, wrap_equal=True)
        return f"{expression} IS NOT NULL"


@dataclass(frozen=True)
class Add(Expression):
    __precedence__: ClassVar[int | None] = ADDITIVE_PRECEDENCE
    left: Expression
    right: Expression

    def __post_init__(self) -> None:
        _require_expression(self.left, "Add.left")
        _require_expression(self.right, "Add.right")

    @override
    def _render(self, context: _RenderContext) -> str:
        return render_binary(
            context,
            self.left,
            self.right,
            "+",
            ADDITIVE_PRECEDENCE,
        )


@dataclass(frozen=True)
class Subtract(Expression):
    __precedence__: ClassVar[int | None] = ADDITIVE_PRECEDENCE
    left: Expression
    right: Expression

    def __post_init__(self) -> None:
        _require_expression(self.left, "Subtract.left")
        _require_expression(self.right, "Subtract.right")

    @override
    def _render(self, context: _RenderContext) -> str:
        return render_binary(
            context,
            self.left,
            self.right,
            "-",
            ADDITIVE_PRECEDENCE,
        )


@dataclass(frozen=True)
class Multiply(Expression):
    __precedence__: ClassVar[int | None] = MULTIPLICATIVE_PRECEDENCE
    left: Expression
    right: Expression

    def __post_init__(self) -> None:
        _require_expression(self.left, "Multiply.left")
        _require_expression(self.right, "Multiply.right")

    @override
    def _render(self, context: _RenderContext) -> str:
        return render_binary(
            context,
            self.left,
            self.right,
            "*",
            MULTIPLICATIVE_PRECEDENCE,
        )


@dataclass(frozen=True)
class Divide(Expression):
    __precedence__: ClassVar[int | None] = MULTIPLICATIVE_PRECEDENCE
    left: Expression
    right: Expression

    def __post_init__(self) -> None:
        _require_expression(self.left, "Divide.left")
        _require_expression(self.right, "Divide.right")

    @override
    def _render(self, context: _RenderContext) -> str:
        return render_binary(
            context,
            self.left,
            self.right,
            "/",
            MULTIPLICATIVE_PRECEDENCE,
        )


@dataclass(frozen=True)
class Modulo(Expression):
    __precedence__: ClassVar[int | None] = MULTIPLICATIVE_PRECEDENCE
    left: Expression
    right: Expression

    def __post_init__(self) -> None:
        _require_expression(self.left, "Modulo.left")
        _require_expression(self.right, "Modulo.right")

    @override
    def _render(self, context: _RenderContext) -> str:
        return render_binary(
            context,
            self.left,
            self.right,
            "%",
            MULTIPLICATIVE_PRECEDENCE,
        )


@dataclass(frozen=True)
class Raw(Expression):
    """Escape hatch for raw SQL text that cannot be expressed with fragments.

    Raw SQL is parenthesized when composed through precedence-aware operand
    slots so that its internal structure cannot silently change the surrounding
    expression's precedence. In direct list slots such as Function arguments
    or individual In values it is rendered verbatim, so callers must ensure a
    Raw value represents exactly one argument or value; use separate fragments
    rather than raw commas for multiple items.
    """

    __precedence__: ClassVar[int | None] = RAW_PRECEDENCE
    sql: str

    def __post_init__(self) -> None:
        if not isinstance(self.sql, str):
            raise TypeError("Raw sql must be a string")
        if not self.sql.strip():
            raise ValueError("Raw sql must not be empty")

    @override
    def _render(self, context: _RenderContext) -> str:
        return self.sql


@dataclass(frozen=True, init=False)
class Function(Expression):
    """A SQL function call with bound fragment arguments."""

    name: str
    arguments: tuple[Expression, ...]

    def __init__(self, name: str, *arguments: Expression | Iterable[Expression]) -> None:
        validated_name = normalize_function_name(name, dialect="ClickHouse")
        raw = normalize_arguments(
            arguments,
            name="Function",
            dialect="ClickHouse",
            fragment_type=Expression,
            require=_require_expression,
        )
        object.__setattr__(self, "name", validated_name)
        object.__setattr__(self, "arguments", cast("tuple[Expression, ...]", raw))

    @override
    def _render(self, context: _RenderContext) -> str:
        arguments = ", ".join(argument._render(context) for argument in self.arguments)
        return f"{self.name}({arguments})"


@dataclass(frozen=True, init=False)
class And(Expression):
    __precedence__: ClassVar[int | None] = AND_PRECEDENCE
    conditions: tuple[Expression, ...]

    def __init__(self, *conditions: Expression | Iterable[Expression]) -> None:
        raw = normalize_conditions(
            conditions,
            name="And",
            dialect="ClickHouse",
            fragment_type=Expression,
            require=_require_expression,
        )
        object.__setattr__(self, "conditions", cast("tuple[Expression, ...]", raw))

    @override
    def _render(self, context: _RenderContext) -> str:
        return " AND ".join(render_boolean_operand(context, condition, AND_PRECEDENCE) for condition in self.conditions)


@dataclass(frozen=True, init=False)
class Or(Expression):
    __precedence__: ClassVar[int | None] = OR_PRECEDENCE
    conditions: tuple[Expression, ...]

    def __init__(self, *conditions: Expression | Iterable[Expression]) -> None:
        raw = normalize_conditions(
            conditions,
            name="Or",
            dialect="ClickHouse",
            fragment_type=Expression,
            require=_require_expression,
        )
        object.__setattr__(self, "conditions", cast("tuple[Expression, ...]", raw))

    @override
    def _render(self, context: _RenderContext) -> str:
        return " OR ".join(render_boolean_operand(context, condition, OR_PRECEDENCE) for condition in self.conditions)


@dataclass(frozen=True)
class Not(Expression):
    __precedence__: ClassVar[int | None] = NOT_PRECEDENCE
    condition: Expression

    def __post_init__(self) -> None:
        _require_expression(self.condition, "Not condition")

    @override
    def _render(self, context: _RenderContext) -> str:
        return render_not(context, self.condition)


@dataclass(frozen=True)
class Exists(Expression):
    __precedence__: ClassVar[int | None] = COMPARISON_PRECEDENCE
    query: Query

    def __post_init__(self) -> None:
        _require_query(self.query, "Exists query")

    @override
    def _render(self, context: _RenderContext) -> str:
        return f"EXISTS {self.query._render(context)}"


@dataclass(frozen=True)
class When:
    condition: Expression
    result: Expression

    def __post_init__(self) -> None:
        _require_expression(self.condition, "When condition")
        _require_expression(self.result, "When result")

    def _render(self, context: _RenderContext) -> str:
        condition = self.condition._render(context)
        result = self.result._render(context)
        return f"WHEN {condition} THEN {result}"


@dataclass(frozen=True)
class Else:
    result: Expression

    def __post_init__(self) -> None:
        _require_expression(self.result, "Else result")

    def _render(self, context: _RenderContext) -> str:
        return f"ELSE {self.result._render(context)}"


@dataclass(frozen=True, init=False)
class Case(Expression):
    operand: Expression | None
    branches: tuple[When | Else, ...]

    def __init__(
        self,
        *items: Expression | When | Else | Iterable[When | Else],
    ) -> None:
        operand: Expression | None = None
        branch_items = items
        if items and isinstance(items[0], Expression):
            operand = items[0]
            branch_items = items[1:]
        raw = normalize_case_branches(
            branch_items,
            name="Case",
            dialect="ClickHouse",
            when_type=When,
            else_type=Else,
            require=_require_case_branch,
        )
        typed_branches = cast("tuple[When | Else, ...]", raw)
        if not any(isinstance(branch, When) for branch in typed_branches):
            raise ValueError("Case requires at least one When branch")
        else_positions = [index for index, branch in enumerate(typed_branches) if isinstance(branch, Else)]
        if len(else_positions) > 1:
            raise ValueError("Case allows at most one Else branch")
        if else_positions and else_positions[0] != len(typed_branches) - 1:
            raise ValueError("Case Else branch must be last")
        object.__setattr__(self, "operand", operand)
        object.__setattr__(self, "branches", typed_branches)

    @override
    def _render(self, context: _RenderContext) -> str:
        parts = ["CASE"]
        if self.operand is not None:
            parts.append(self.operand._render(context))
        parts.extend(branch._render(context) for branch in self.branches)
        parts.append("END")
        return " ".join(parts)


@dataclass(frozen=True)
class Cast(Expression):
    expression: Expression
    type: DataType | TypeSpec

    def __post_init__(self) -> None:
        _require_expression(self.expression, "Cast expression")
        if not isinstance(self.type, (DataType, TypeSpec)):
            raise TypeError("Cast type must be a ClickHouse DataType or TypeSpec")

    @override
    def _render(self, context: _RenderContext) -> str:
        expression = self.expression._render(context)
        return f"CAST({expression} AS {self.type.render()})"


def _require_case_branch(branch: object, location: str) -> None:
    if not isinstance(branch, (When, Else)):
        raise TypeError(f"{location} must be a ClickHouse When or Else fragment")


def _is_query(fragment: object) -> bool:
    from vw.clickhouse.query import Query

    return isinstance(fragment, Query)


def _require_query(query: object, location: str) -> None:
    if not _is_query(query):
        raise TypeError(f"{location} must be a ClickHouse Query")
