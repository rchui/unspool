"""BDD coverage for the postgres UPDATE statement."""

from typing import cast

import pytest

import vw.mysql as other
import vw.postgres as vw


def describe_update() -> None:
    def it_updates_a_table_with_set_and_where() -> None:
        result = vw.Update(
            vw.Table("users"),
            vw.Set(vw.Column("email"), vw.Param("email", "a@example.com")),
            vw.Where(vw.Eq(vw.Column("id"), vw.Param("id", 1))),
        ).render()
        assert result.query == 'UPDATE "users" SET "email" = %(email)s WHERE "id" = %(id)s'
        assert result.params == {"email": "a@example.com", "id": 1}

    def it_accepts_multiple_assignments_and_clause_order_independence() -> None:
        result = vw.Update(
            vw.Where(vw.Eq(vw.Column("id"), vw.Param("id", 1))),
            vw.Set(
                vw.Column("email"),
                vw.Param("email", "a@example.com"),
                vw.Column("active"),
                vw.Param("active", False),
            ),
            vw.Table("users"),
        ).render()
        assert result.query == 'UPDATE "users" SET "email" = %(email)s, "active" = %(active)s WHERE "id" = %(id)s'
        assert result.params == {"email": "a@example.com", "active": False, "id": 1}

        pairs = vw.Update(
            vw.Table("users"),
            vw.Set(
                [
                    (vw.Column("email"), vw.Param("email", "a@example.com")),
                    (vw.Column("active"), vw.Param("active", False)),
                ],
            ),
            vw.Where(vw.Eq(vw.Column("id"), vw.Param("id", 1))),
        ).render()
        assert pairs.query == 'UPDATE "users" SET "email" = %(email)s, "active" = %(active)s WHERE "id" = %(id)s'

        keyword = vw.Update(
            vw.Table("users"),
            vw.Set(assignments=[(vw.Column("email"), vw.Param("email", "a@example.com"))]),
            vw.Where(vw.Eq(vw.Column("id"), vw.Param("id", 1))),
        ).render()
        assert keyword.query == 'UPDATE "users" SET "email" = %(email)s WHERE "id" = %(id)s'

    def it_handles_from_clauses() -> None:
        result = vw.Update(
            vw.Table("users"),
            vw.Set(vw.Column("email"), vw.Column("email")),
            vw.From(vw.Table("src")),
            vw.Where(vw.Eq(vw.Column("id"), vw.Param("id", 1))),
        ).render()
        assert result.query == 'UPDATE "users" SET "email" = "email" FROM "src" WHERE "id" = %(id)s'

    def it_places_with_before_update() -> None:
        cte = vw.Query(vw.Select(vw.Column("id")), vw.From(vw.Table("src")))
        result = vw.Update(
            vw.Table("users"),
            vw.Set(vw.Column("email"), vw.Param("email", "a@example.com")),
            vw.With(("ids", cte)),
            vw.Where(vw.Eq(vw.Column("id"), vw.Param("id", 1))),
        ).render()
        assert (
            result.query
            == 'WITH "ids" AS (SELECT "id" FROM "src") UPDATE "users" SET "email" = %(email)s WHERE "id" = %(id)s'
        )

    def it_supports_returning() -> None:
        result = vw.Update(
            vw.Table("users"),
            vw.Set(vw.Column("email"), vw.Param("email", "a@example.com")),
            vw.Where(vw.Eq(vw.Column("id"), vw.Param("id", 1))),
            vw.Returning(vw.Column("id"), vw.Column("email")),
        ).render()
        assert result.query == 'UPDATE "users" SET "email" = %(email)s WHERE "id" = %(id)s RETURNING "id", "email"'
        with pytest.raises(ValueError, match="at least one expression"):
            vw.Returning()
        with pytest.raises(ValueError, match="aliasable"):
            vw.As(vw.Returning(vw.Column("id")), "x")
        with pytest.raises(ValueError, match="table or alias"):
            vw.From(vw.Returning(vw.Column("id")))

    def it_validates_update_inputs_and_clause_composition() -> None:
        with pytest.raises(ValueError, match="requires exactly one Table"):
            vw.Update(
                vw.Set(vw.Column("email"), vw.Param("email", "a@example.com")),
            ).render()
        with pytest.raises(ValueError, match="at most one Table"):
            vw.Update(
                vw.Table("users"),
                vw.Table("users"),
                vw.Set(vw.Column("email"), vw.Param("email", "a@example.com")),
            ).render()
        with pytest.raises(ValueError, match="requires exactly one Set"):
            vw.Update(vw.Table("users")).render()
        with pytest.raises(ValueError, match="at most one Set"):
            vw.Update(
                vw.Table("users"),
                vw.Set(vw.Column("email"), vw.Param("a", 1)),
                vw.Set(vw.Column("active"), vw.Param("b", 2)),
            ).render()
        with pytest.raises(ValueError, match="requires at least one assignment"):
            vw.Set()
        with pytest.raises(TypeError, match="Column fragment"):
            vw.Set(cast("vw.Fragment", vw.Param("a", 1)), vw.Param("b", 2))
        with pytest.raises(TypeError, match="expression"):
            vw.Set(vw.Column("email"), cast("vw.Expression", other.Column("active")))
        with pytest.raises(ValueError, match="unqualified"):
            vw.Set(vw.Column("users.email"), vw.Param("email", "a@example.com"))
        with pytest.raises(ValueError, match="Duplicate Set column"):
            vw.Set(vw.Column("email"), vw.Param("a", 1), vw.Column("email"), vw.Param("b", 2))
        with pytest.raises(TypeError, match="Update clause"):
            vw.Update(cast("vw.Fragment", other.Table("users")))
        with pytest.raises(TypeError, match="fragment"):
            vw.Query(cast("vw.Fragment", vw.Update(vw.Table("users"))))
        with pytest.raises(ValueError, match="Update statement"):
            vw.Query(
                vw.Select(vw.Column("id")),
                vw.Set(vw.Column("email"), vw.Param("email", "a@example.com")),
            ).render()
        with pytest.raises(ValueError, match="aliasable"):
            vw.As(vw.Set(vw.Column("email"), vw.Param("email", "a@example.com")), "x")
        with pytest.raises(ValueError, match="table or alias"):
            vw.From(vw.Set(vw.Column("email"), vw.Param("email", "a@example.com")))
        with pytest.raises(ValueError, match="does not support Select"):
            vw.Update(
                vw.Table("users"),
                vw.Set(vw.Column("email"), vw.Param("email", "a@example.com")),
                vw.Select(vw.Column("id")),
            ).render()
        with pytest.raises(ValueError, match="Update statement"):
            vw.Query(
                vw.Select(vw.Column("id")),
                vw.Returning(vw.Column("id")),
            ).render()

    def it_orders_cte_parameters_before_update_parameters() -> None:
        cte = vw.Query(
            vw.Select(vw.Column("id")),
            vw.From(vw.Table("src")),
            vw.Where(vw.Eq(vw.Column("grp"), vw.Param("g", 7))),
        )
        result = vw.Update(
            vw.Table("users"),
            vw.Set(vw.Column("email"), vw.Param("email", "a@example.com")),
            vw.With(("ids", cte)),
            vw.Where(vw.Eq(vw.Column("id"), vw.Param("id", 1))),
        ).render()
        assert (
            result.query
            == 'WITH "ids" AS (SELECT "id" FROM "src" WHERE "grp" = %(g)s) UPDATE "users" SET "email" = %(email)s WHERE "id" = %(id)s'
        )
        assert result.params == {"g": 7, "email": "a@example.com", "id": 1}
        assert list(result.params) == ["g", "email", "id"]

    def it_supports_aliased_targets() -> None:
        result = vw.Update(
            vw.As(vw.Table("users"), "u"),
            vw.Set(vw.Column("email"), vw.Param("email", "a@example.com")),
            vw.Where(vw.Eq(vw.Column("id"), vw.Param("id", 1))),
        ).render()
        assert result.query == 'UPDATE "users" AS "u" SET "email" = %(email)s WHERE "id" = %(id)s'
        assert result.params == {"email": "a@example.com", "id": 1}
