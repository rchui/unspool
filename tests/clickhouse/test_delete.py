"""BDD coverage for the ClickHouse ALTER TABLE DELETE mutation."""

from typing import cast

import pytest

import vw.clickhouse as vw
import vw.mysql as other


def describe_delete_mutation() -> None:
    def it_renders_delete_with_delete_clause_and_where() -> None:
        result = vw.Alter(
            vw.Table("users"),
            vw.Delete(),
            vw.Where(vw.Eq(vw.Column("id"), vw.Param("id", 1))),
        ).render()
        assert result.query == "ALTER TABLE `users` DELETE WHERE `id` = %(id)s"
        assert result.params == {"id": 1}

    def it_accepts_clause_order_independence() -> None:
        result = vw.Alter(
            vw.Where(vw.Eq(vw.Column("id"), vw.Param("id", 1))),
            vw.Delete(),
            vw.Table("users"),
        ).render()
        assert result.query == "ALTER TABLE `users` DELETE WHERE `id` = %(id)s"
        assert result.params == {"id": 1}

    def it_requires_where_and_rejects_other_clauses() -> None:
        cte = vw.Query(vw.Select(vw.Column("id")), vw.From(vw.Table("src")))
        with pytest.raises(ValueError, match="requires Where"):
            vw.Alter(vw.Table("users"), vw.Delete()).render()
        with pytest.raises(ValueError, match="From clauses"):
            vw.Alter(
                vw.Table("users"),
                vw.Delete(),
                vw.From(vw.Table("src")),
                vw.Where(vw.Eq(vw.Column("id"), vw.Param("id", 1))),
            ).render()
        with pytest.raises(ValueError, match="With clauses"):
            vw.Alter(
                vw.Table("users"),
                vw.Delete(),
                vw.With(("ids", cte)),
                vw.Where(vw.Eq(vw.Column("id"), vw.Param("id", 1))),
            ).render()
        with pytest.raises(ValueError, match="Using clauses"):
            vw.Alter(
                vw.Table("users"),
                vw.Delete(),
                vw.Using(vw.Column("id")),
                vw.Where(vw.Eq(vw.Column("id"), vw.Param("id", 1))),
            ).render()
        with pytest.raises(TypeError, match="Column fragment"):
            vw.Using(vw.Table("src"))
        with pytest.raises(ValueError, match="does not support Select"):
            vw.Alter(
                vw.Table("users"),
                vw.Delete(),
                vw.Select(vw.Column("id")),
            ).render()

    def it_validates_delete_mutation_composition() -> None:
        with pytest.raises(ValueError, match="requires exactly one Table"):
            vw.Alter(
                vw.Delete(),
                vw.Where(vw.Eq(vw.Column("id"), vw.Param("id", 1))),
            ).render()
        with pytest.raises(ValueError, match="at most one Table"):
            vw.Alter(
                vw.Table("users"),
                vw.Table("users"),
                vw.Delete(),
                vw.Where(vw.Eq(vw.Column("id"), vw.Param("id", 1))),
            ).render()
        with pytest.raises(ValueError, match="requires exactly one Update"):
            vw.Alter(
                vw.Table("users"),
                vw.Where(vw.Eq(vw.Column("id"), vw.Param("id", 1))),
            ).render()
        with pytest.raises(ValueError, match="at most one Delete"):
            vw.Alter(
                vw.Table("users"),
                vw.Delete(),
                vw.Delete(),
                vw.Where(vw.Eq(vw.Column("id"), vw.Param("id", 1))),
            ).render()
        with pytest.raises(ValueError, match="at most one mutation"):
            vw.Alter(
                vw.Table("users"),
                vw.Update(vw.Column("email"), vw.Param("email", "a@example.com")),
                vw.Delete(),
                vw.Where(vw.Eq(vw.Column("id"), vw.Param("id", 1))),
            ).render()
        with pytest.raises(ValueError, match="at most one Where"):
            vw.Alter(
                vw.Table("users"),
                vw.Delete(),
                vw.Where(vw.Eq(vw.Column("id"), vw.Param("a", 1))),
                vw.Where(vw.Eq(vw.Column("id"), vw.Param("b", 2))),
            ).render()
        with pytest.raises(TypeError, match="Alter clause"):
            vw.Alter(cast("vw.Fragment", other.Table("users")))
        with pytest.raises(TypeError, match="fragment"):
            vw.Query(cast("vw.Fragment", vw.Alter(vw.Table("users"))))
        with pytest.raises(ValueError, match="Alter statement"):
            vw.Query(
                vw.Select(vw.Column("id")),
                vw.Delete(),
            ).render()
        with pytest.raises(ValueError, match="aliasable"):
            vw.As(vw.Delete(), "x")
        with pytest.raises(ValueError, match="table or alias"):
            vw.From(vw.Delete())
        with pytest.raises(ValueError, match="aliased targets"):
            vw.Alter(
                vw.As(vw.Table("users"), "u"),
                vw.Delete(),
                vw.Where(vw.Eq(vw.Column("id"), vw.Param("id", 1))),
            ).render()

    def it_points_statement_callers_to_alter() -> None:
        with pytest.raises(TypeError, match="Alter"):
            vw.Delete(vw.Table("users"))
