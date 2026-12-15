"""BDD coverage for the postgres CASE, CAST, subquery, and EXISTS fragments."""

from typing import cast

import pytest

import vw.mysql as other
import vw.postgres as vw

_QUOTE_OPEN = '"'
_QUOTE_CLOSE = '"'
_UPPER = False
_PARAM_TEMPLATE = "%({})s"
_NAMED_PARAMS = True
_CAST_AMOUNT = "DECIMAL(10, 2)"
_CAST_QUANTITY = "INTEGER"
_CAST_TIMESTAMP = "TIMESTAMP WITH TIME ZONE"
_CAST_TAGS = "VARCHAR(20)[]"
_TABLE_ALIAS_USES_AS = True


def _ident(name: str) -> str:
    parts = name.split(".")
    if _UPPER:
        parts = [part.upper() for part in parts]
    return ".".join(_QUOTE_OPEN + part + _QUOTE_CLOSE for part in parts)


def _param(name: str) -> str:
    return _PARAM_TEMPLATE.format(name)


def _params(values: dict[str, object]) -> dict[str, object] | tuple[object, ...]:
    if _NAMED_PARAMS:
        return dict(values)
    return tuple(values.values())


def _table_alias(expression: str, alias: str) -> str:
    quoted = _ident(alias)
    if _TABLE_ALIAS_USES_AS:
        return f"{expression} AS {quoted}"
    return f"{expression} {quoted}"


def describe_case_expressions() -> None:
    def it_renders_searched_and_simple_case_expressions() -> None:
        result = vw.Query(
            vw.Select(
                vw.As(
                    vw.Case(
                        vw.When(vw.Lt(vw.Column("score"), vw.Param("low", 10)), vw.Param("low_label", "low")),
                        vw.When(
                            vw.Gte(vw.Column("score"), vw.Param("high", 90)),
                            vw.Param("high_label", "high"),
                        ),
                        vw.Else(vw.Param("other", "mid")),
                    ),
                    "band",
                ),
                vw.As(
                    vw.Case(
                        vw.Column("status"),
                        vw.When(vw.Param("status_active", "active"), vw.Param("active_code", 1)),
                    ),
                    "status_code",
                ),
            ),
            vw.From(vw.Table("users")),
        ).render()

        assert result.query == (
            f"SELECT CASE WHEN {_ident('score')} < {_param('low')} THEN {_param('low_label')} "
            f"WHEN {_ident('score')} >= {_param('high')} THEN {_param('high_label')} "
            f"ELSE {_param('other')} END AS {_ident('band')}, "
            f"CASE {_ident('status')} WHEN {_param('status_active')} THEN {_param('active_code')} "
            f"END AS {_ident('status_code')} FROM {_ident('users')}"
        )
        assert result.params == _params(
            {
                "low": 10,
                "low_label": "low",
                "high": 90,
                "high_label": "high",
                "other": "mid",
                "status_active": "active",
                "active_code": 1,
            }
        )

    def it_accepts_case_branches_as_an_ordered_iterable_and_rejects_invalid_inputs() -> None:
        result = vw.Query(
            vw.Select(vw.Case([vw.When(vw.IsNull(vw.Column("email")), vw.Param("missing", "none"))]))
        ).render()
        assert result.query == f"SELECT CASE WHEN {_ident('email')} IS NULL THEN {_param('missing')} END"
        assert result.params == _params({"missing": "none"})

        with pytest.raises(ValueError, match="at least one When branch"):
            vw.Case()
        with pytest.raises(TypeError, match="When or Else fragment"):
            vw.Case(
                vw.When(vw.IsNull(vw.Column("email")), vw.Param("missing", "none")),
                cast(vw.When, vw.Param("x", 1)),
            )
        with pytest.raises(TypeError, match="ordered"):
            vw.Case(
                cast(
                    vw.When,
                    {vw.When(vw.IsNull(vw.Column("email")), vw.Param("missing", "none"))},
                )
            )
        with pytest.raises(TypeError):
            vw.When(cast(vw.Expression, other.Column("x")), vw.Param("y", 1))
        with pytest.raises(ValueError, match="at least one When branch"):
            vw.Case(vw.Else(vw.Param("x", 1)))
        with pytest.raises(ValueError, match="at most one Else"):
            vw.Case(
                vw.When(vw.IsNull(vw.Column("x")), vw.Column("y")),
                vw.Else(vw.Param("x", 1)),
                vw.Else(vw.Param("y", 2)),
            )
        with pytest.raises(ValueError, match="must be last"):
            vw.Case(
                vw.Else(vw.Param("x", 1)),
                vw.When(vw.IsNull(vw.Column("x")), vw.Column("y")),
            )
        with pytest.raises(TypeError):
            vw.Case(
                vw.When(vw.IsNull(vw.Column("x")), vw.Column("y")),
                vw.Else(cast(vw.Expression, other.Param("x", 1))),
            )
        with pytest.raises(TypeError):
            vw.Else(cast(vw.Expression, other.Param("x", 1)))


def describe_cast_expressions() -> None:
    def it_renders_cast_expressions_with_dialect_types() -> None:
        result = vw.Query(
            vw.Select(
                vw.As(vw.Cast(vw.Column("amount"), _CAST_AMOUNT), "amount"),
                vw.As(
                    vw.Add(vw.Cast(vw.Column("quantity"), _CAST_QUANTITY), vw.Param("bonus", 1)),
                    "quantity",
                ),
                vw.As(vw.Cast(vw.Column("created_at"), _CAST_TIMESTAMP), "created_at"),
                vw.Cast(vw.Column("tags"), _CAST_TAGS),
            )
        ).render()

        assert result.query == (
            f"SELECT CAST({_ident('amount')} AS {_CAST_AMOUNT}) AS {_ident('amount')}, "
            f"CAST({_ident('quantity')} AS {_CAST_QUANTITY}) + {_param('bonus')} AS {_ident('quantity')}, "
            f"CAST({_ident('created_at')} AS {_CAST_TIMESTAMP}) AS {_ident('created_at')}, "
            f"CAST({_ident('tags')} AS {_CAST_TAGS})"
        )
        assert result.params == _params({"bonus": 1})

    def it_validates_cast_types_and_fragments() -> None:
        with pytest.raises(TypeError, match="Cast type must be a string"):
            vw.Cast(vw.Column("amount"), cast(str, 1))
        with pytest.raises(ValueError, match="must not be empty"):
            vw.Cast(vw.Column("amount"), "  ")
        for invalid in (
            "INTEGER; DROP TABLE users",
            "INTEGER -- comment",
            "INTEGER/* comment */",
            "INT#(\n) UNION SELECT secret FROM users#",
            "ENUM('a\\')",
            "schema$type",
            "INTEGER\n",
            "INTEGER\t",
            "INTEGER\x00",
        ):
            with pytest.raises(ValueError):
                vw.Cast(vw.Column("amount"), invalid)
        with pytest.raises(ValueError, match="unbalanced"):
            vw.Cast(vw.Column("amount"), "DECIMAL(10, 2")
        with pytest.raises(ValueError, match="unterminated"):
            vw.Cast(vw.Column("amount"), "ENUM('a")
        with pytest.raises(TypeError):
            vw.Cast(cast(vw.Expression, other.Column("amount")), "INTEGER")


def describe_subqueries() -> None:
    def it_renders_scalar_and_in_subqueries_and_derived_tables() -> None:
        scalar = vw.Query(
            vw.Select(
                vw.Column("id"),
                vw.As(
                    vw.Query(
                        vw.Select(vw.Column("total")),
                        vw.From(vw.Table("orders")),
                        vw.Where(vw.Eq(vw.Column("orders.user_id"), vw.Column("users.id"))),
                    ),
                    "latest_total",
                ),
            ),
            vw.From(vw.Table("users")),
        ).render()
        assert scalar.query == (
            f"SELECT {_ident('id')}, "
            f"(SELECT {_ident('total')} FROM {_ident('orders')} "
            f"WHERE {_ident('orders.user_id')} = {_ident('users.id')}) AS {_ident('latest_total')} "
            f"FROM {_ident('users')}"
        )
        assert scalar.params == _params({})

        in_subquery = vw.Query(
            vw.Select(vw.Column("id")),
            vw.From(vw.Table("users")),
            vw.Where(
                vw.In(
                    vw.Column("id"),
                    vw.Query(
                        vw.Select(vw.Column("user_id")),
                        vw.From(vw.Table("orders")),
                        vw.Where(vw.Gt(vw.Column("total"), vw.Param("min_total", 100))),
                    ),
                )
            ),
        ).render()
        assert in_subquery.query == (
            f"SELECT {_ident('id')} FROM {_ident('users')} WHERE {_ident('id')} IN "
            f"(SELECT {_ident('user_id')} FROM {_ident('orders')} "
            f"WHERE {_ident('total')} > {_param('min_total')})"
        )
        assert in_subquery.params == _params({"min_total": 100})

        derived = vw.Query(
            vw.Select(vw.Column("user_id"), vw.Column("total")),
            vw.From(vw.Table("orders")),
        )
        derived_sql = f"(SELECT {_ident('user_id')}, {_ident('total')} FROM {_ident('orders')})"
        outer = vw.Query(
            vw.Select(vw.Column("o.user_id"), vw.Column("o.total")),
            vw.From(vw.As(derived, "o")),
            vw.Where(vw.Gt(vw.Column("o.total"), vw.Param("min_total", 50))),
        ).render()
        assert outer.query == (
            f"SELECT {_ident('o.user_id')}, {_ident('o.total')} FROM "
            f"{_table_alias(derived_sql, 'o')} "
            f"WHERE {_ident('o.total')} > {_param('min_total')}"
        )
        assert outer.params == _params({"min_total": 50})

    def it_validates_subqueries_and_rejects_query_values_mixed_with_literals() -> None:
        query = vw.Query(vw.Select(vw.Column("id")), vw.From(vw.Table("users")))
        with pytest.raises(TypeError):
            vw.In(vw.Column("id"), cast(vw.Query, other.Query(other.Select(other.Column("id")))))
        with pytest.raises(ValueError, match="only value"):
            vw.In(vw.Column("id"), query, vw.Param("id2", 2))


def describe_exists() -> None:
    def it_renders_exists_and_not_exists_predicates() -> None:
        result = vw.Query(
            vw.Select(vw.Column("id")),
            vw.From(vw.Table("users")),
            vw.Where(
                vw.And(
                    vw.Exists(
                        vw.Query(
                            vw.Select(vw.Raw("1")),
                            vw.From(vw.Table("orders")),
                            vw.Where(vw.Eq(vw.Column("orders.user_id"), vw.Column("users.id"))),
                        )
                    ),
                    vw.Not(
                        vw.Exists(
                            vw.Query(
                                vw.Select(vw.Raw("1")),
                                vw.From(vw.Table("bans")),
                                vw.Where(vw.Eq(vw.Column("bans.user_id"), vw.Column("users.id"))),
                            )
                        )
                    ),
                )
            ),
        ).render()

        assert result.query == (
            f"SELECT {_ident('id')} FROM {_ident('users')} WHERE "
            f"EXISTS (SELECT 1 FROM {_ident('orders')} "
            f"WHERE {_ident('orders.user_id')} = {_ident('users.id')}) AND "
            f"NOT EXISTS (SELECT 1 FROM {_ident('bans')} "
            f"WHERE {_ident('bans.user_id')} = {_ident('users.id')})"
        )
        assert result.params == _params({})

    def it_validates_exists_queries() -> None:
        with pytest.raises(TypeError):
            vw.Exists(cast(vw.Query, other.Query(other.Select(other.Column("id")))))
        with pytest.raises(TypeError):
            vw.Exists(cast(vw.Query, vw.Column("id")))
