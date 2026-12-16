"""BDD coverage for the ClickHouse ALTER TABLE mutation syntax."""

from typing import cast

import pytest

import vw.clickhouse as vw
import vw.mysql as other


def describe_alter_table() -> None:
    def it_updates_a_table_with_update_assignments_and_where() -> None:
        result = vw.AlterTable(
            vw.Table("users"),
            vw.Update(vw.Column("email"), vw.Param("email", "a@example.com")),
            vw.Where(vw.Eq(vw.Column("id"), vw.Param("id", 1))),
        ).render()
        assert result.query == "ALTER TABLE `users` UPDATE `email` = %(email)s WHERE `id` = %(id)s"
        assert result.params == {"email": "a@example.com", "id": 1}

    def it_accepts_multiple_assignments_and_clause_order_independence() -> None:
        result = vw.AlterTable(
            vw.Where(vw.Eq(vw.Column("id"), vw.Param("id", 1))),
            vw.Update(
                vw.Column("email"),
                vw.Param("email", "a@example.com"),
                vw.Column("active"),
                vw.Param("active", False),
            ),
            vw.Table("users"),
        ).render()
        assert (
            result.query == "ALTER TABLE `users` UPDATE `email` = %(email)s, `active` = %(active)s WHERE `id` = %(id)s"
        )
        assert result.params == {"email": "a@example.com", "active": False, "id": 1}

        pairs = vw.AlterTable(
            vw.Table("users"),
            vw.Update(
                [
                    (vw.Column("email"), vw.Param("email", "a@example.com")),
                    (vw.Column("active"), vw.Param("active", False)),
                ],
            ),
            vw.Where(vw.Eq(vw.Column("id"), vw.Param("id", 1))),
        ).render()
        assert (
            pairs.query == "ALTER TABLE `users` UPDATE `email` = %(email)s, `active` = %(active)s WHERE `id` = %(id)s"
        )

        keyword = vw.AlterTable(
            vw.Table("users"),
            vw.Update(assignments=[(vw.Column("email"), vw.Param("email", "a@example.com"))]),
            vw.Where(vw.Eq(vw.Column("id"), vw.Param("id", 1))),
        ).render()
        assert keyword.query == "ALTER TABLE `users` UPDATE `email` = %(email)s WHERE `id` = %(id)s"

    def it_handles_from_clauses() -> None:
        with pytest.raises(ValueError, match="From clauses"):
            vw.AlterTable(
                vw.Table("users"),
                vw.Update(vw.Column("email"), vw.Param("email", "a@example.com")),
                vw.From(vw.Table("src")),
            ).render()

    def it_requires_where_and_rejects_with() -> None:
        cte = vw.Query(vw.Select(vw.Column("id")), vw.From(vw.Table("src")))
        with pytest.raises(ValueError, match="requires Where"):
            vw.AlterTable(
                vw.Table("users"),
                vw.Update(vw.Column("email"), vw.Param("email", "a@example.com")),
            ).render()
        with pytest.raises(ValueError, match="With clauses"):
            vw.AlterTable(
                vw.Table("users"),
                vw.Update(vw.Column("email"), vw.Param("email", "a@example.com")),
                vw.With(("ids", cte)),
                vw.Where(vw.Eq(vw.Column("id"), vw.Param("id", 1))),
            ).render()

    def it_validates_alter_table_inputs_and_clause_composition() -> None:
        with pytest.raises(ValueError, match="requires exactly one Table"):
            vw.AlterTable(
                vw.Update(vw.Column("email"), vw.Param("email", "a@example.com")),
                vw.Where(vw.Eq(vw.Column("id"), vw.Param("id", 1))),
            ).render()
        with pytest.raises(ValueError, match="at most one Table"):
            vw.AlterTable(
                vw.Table("users"),
                vw.Table("users"),
                vw.Update(vw.Column("email"), vw.Param("email", "a@example.com")),
                vw.Where(vw.Eq(vw.Column("id"), vw.Param("id", 1))),
            ).render()
        with pytest.raises(ValueError, match="requires exactly one Update"):
            vw.AlterTable(
                vw.Table("users"),
                vw.Where(vw.Eq(vw.Column("id"), vw.Param("id", 1))),
            ).render()
        with pytest.raises(ValueError, match="at most one Update"):
            vw.AlterTable(
                vw.Table("users"),
                vw.Update(vw.Column("email"), vw.Param("a", 1)),
                vw.Update(vw.Column("active"), vw.Param("b", 2)),
                vw.Where(vw.Eq(vw.Column("id"), vw.Param("id", 1))),
            ).render()
        with pytest.raises(ValueError, match="requires at least one assignment"):
            vw.Update()
        with pytest.raises(TypeError, match="Update column"):
            vw.Update(cast("vw.Fragment", vw.Param("a", 1)), vw.Param("b", 2))
        with pytest.raises(TypeError, match="expression"):
            vw.Update(vw.Column("email"), cast("vw.Expression", other.Column("active")))
        with pytest.raises(ValueError, match="unqualified"):
            vw.Update(vw.Column("users.email"), vw.Param("email", "a@example.com"))
        with pytest.raises(ValueError, match="Duplicate Update column"):
            vw.Update(vw.Column("email"), vw.Param("a", 1), vw.Column("email"), vw.Param("b", 2))
        with pytest.raises(TypeError, match="AlterTable clause"):
            vw.AlterTable(cast("vw.Fragment", other.Table("users")))
        with pytest.raises(TypeError, match="fragment"):
            vw.Query(cast("vw.Fragment", vw.AlterTable(vw.Table("users"))))
        with pytest.raises(ValueError, match="AlterTable statement"):
            vw.Query(
                vw.Select(vw.Column("id")),
                vw.Update(vw.Column("email"), vw.Param("email", "a@example.com")),
            ).render()
        with pytest.raises(ValueError, match="aliasable"):
            vw.As(vw.Update(vw.Column("email"), vw.Param("email", "a@example.com")), "x")
        with pytest.raises(ValueError, match="table or alias"):
            vw.From(vw.Update(vw.Column("email"), vw.Param("email", "a@example.com")))
        with pytest.raises(ValueError, match="does not support Select"):
            vw.AlterTable(
                vw.Table("users"),
                vw.Update(vw.Column("email"), vw.Param("email", "a@example.com")),
                vw.Select(vw.Column("id")),
            ).render()

    def it_points_legacy_update_statement_callers_to_alter_table() -> None:
        with pytest.raises(TypeError, match="AlterTable"):
            vw.Update(vw.Table("users"))

    def it_rejects_aliased_targets() -> None:
        with pytest.raises(ValueError, match="aliased targets"):
            vw.AlterTable(
                vw.As(vw.Table("users"), "u"),
                vw.Update(vw.Column("email"), vw.Param("email", "a@example.com")),
                vw.Where(vw.Eq(vw.Column("id"), vw.Param("id", 1))),
            ).render()
