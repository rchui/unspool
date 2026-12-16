"""BDD coverage for the mysql DELETE statement."""

from typing import cast

import pytest

import vw.mysql as vw
import vw.postgres as other


def describe_delete() -> None:
    def it_deletes_rows_with_where_and_clause_order_independence() -> None:
        result = vw.Delete(
            vw.Where(vw.Eq(vw.Column("id"), vw.Param("id", 1))),
            vw.Table("users"),
        ).render()
        assert result.query == "DELETE FROM `users` WHERE `id` = %(id)s"
        assert result.params == {"id": 1}

        unfiltered = vw.Delete(vw.Table("users")).render()
        assert unfiltered.query == "DELETE FROM `users`"
        assert unfiltered.params == {}

    def it_supports_aliased_targets() -> None:
        result = vw.Delete(
            vw.As(vw.Table("users"), "u"),
            vw.Where(vw.Eq(vw.Column("u.id"), vw.Param("id", 1))),
        ).render()
        assert result.query == "DELETE FROM `users` AS `u` WHERE `u`.`id` = %(id)s"
        assert result.params == {"id": 1}

    def it_places_with_before_delete() -> None:
        cte = vw.Query(
            vw.Select(vw.Column("id")),
            vw.From(vw.Table("src")),
            vw.Where(vw.Eq(vw.Column("grp"), vw.Param("g", 7))),
        )
        result = vw.Delete(
            vw.Table("users"),
            vw.With(("ids", cte)),
            vw.Where(vw.Eq(vw.Column("id"), vw.Param("id", 1))),
        ).render()
        assert (
            result.query
            == "WITH `ids` AS (SELECT `id` FROM `src` WHERE `grp` = %(g)s) DELETE FROM `users` WHERE `id` = %(id)s"
        )
        assert result.params == {"g": 7, "id": 1}
        assert list(result.params) == ["g", "id"]

    def it_supports_using_table_sources_with_the_target_included() -> None:
        result = vw.Delete(
            vw.Table("users"),
            vw.Using(
                vw.Table("users"),
                vw.Join(vw.Table("archive"), vw.Eq(vw.Column("users.id"), vw.Column("archive.id"))),
            ),
            vw.Where(vw.Eq(vw.Column("users.active"), vw.Param("active", True))),
        ).render()
        assert (
            result.query
            == "DELETE FROM `users` USING `users` JOIN `archive` ON `users`.`id` = `archive`.`id` WHERE `users`.`active` = %(active)s"
        )
        assert result.params == {"active": True}

        aliased = vw.Delete(
            vw.As(vw.Table("users"), "u"),
            vw.Using(
                vw.As(vw.Table("users"), "u"),
                vw.Join(vw.As(vw.Table("archive"), "a"), vw.Eq(vw.Column("u.id"), vw.Column("a.id"))),
            ),
            vw.Where(vw.Eq(vw.Column("u.active"), vw.Param("active", True))),
        ).render()
        assert (
            aliased.query
            == "DELETE FROM `u` USING `users` AS `u` JOIN `archive` AS `a` ON `u`.`id` = `a`.`id` WHERE `u`.`active` = %(active)s"
        )
        assert aliased.params == {"active": True}

    def it_requires_using_to_include_the_target_table() -> None:
        with pytest.raises(ValueError, match="must include the target table"):
            vw.Delete(
                vw.Table("users"),
                vw.Using(vw.Table("archive")),
                vw.Where(vw.Eq(vw.Column("users.id"), vw.Column("archive.id"))),
            ).render()
        with pytest.raises(ValueError, match="must include the target table"):
            vw.Delete(
                vw.As(vw.Table("users"), "u"),
                vw.Using(
                    vw.Table("users"),
                    vw.Table("archive"),
                ),
            ).render()

    def it_rejects_using_columns_and_from_clauses() -> None:
        with pytest.raises(ValueError, match="Using requires table sources"):
            vw.Delete(
                vw.Table("users"),
                vw.Using(vw.Column("id")),
            ).render()
        with pytest.raises(ValueError, match="From clauses"):
            vw.Delete(vw.Table("users"), vw.From(vw.Table("archive"))).render()

    def it_validates_using_source_shapes() -> None:
        with pytest.raises(TypeError, match="Column fragment"):
            vw.Using(vw.Eq(vw.Column("a"), vw.Column("b")))
        with pytest.raises(TypeError, match="Column fragment"):
            vw.Using(vw.Param("x", 1))
        with pytest.raises(TypeError, match="Column fragment"):
            vw.Using(vw.Query(vw.Select(vw.Column("id"))))
        with pytest.raises(TypeError, match="Column fragment"):
            vw.Using(["id"])
        with pytest.raises(TypeError, match="Column fragment"):
            vw.Using("a", "b")
        with pytest.raises(TypeError, match="not a mix"):
            vw.Using(vw.Table("users"), vw.Column("id"))
        with pytest.raises(ValueError, match="table, alias, or join source"):
            vw.Using(vw.As(vw.Column("id"), "x"))
        with pytest.raises(ValueError, match="table, alias, or join source"):
            vw.Using(
                vw.Join(
                    vw.Eq(vw.Column("a"), vw.Column("b")),
                    vw.Eq(vw.Column("a"), vw.Column("b")),
                ),
            )

    def it_validates_delete_inputs_and_clause_composition() -> None:
        with pytest.raises(ValueError, match="requires exactly one Table"):
            vw.Delete(
                vw.Where(vw.Eq(vw.Column("id"), vw.Param("id", 1))),
            ).render()
        with pytest.raises(ValueError, match="at most one Table"):
            vw.Delete(
                vw.Table("users"),
                vw.Table("users"),
            ).render()
        with pytest.raises(ValueError, match="at most one Where"):
            vw.Delete(
                vw.Table("users"),
                vw.Where(vw.Eq(vw.Column("id"), vw.Param("a", 1))),
                vw.Where(vw.Eq(vw.Column("id"), vw.Param("b", 2))),
            ).render()
        cte = vw.Query(vw.Select(vw.Column("id")))
        with pytest.raises(ValueError, match="at most one With"):
            vw.Delete(
                vw.Table("users"),
                vw.With(("a", cte)),
                vw.With(("b", cte)),
            ).render()
        with pytest.raises(ValueError, match="does not support Select"):
            vw.Delete(
                vw.Table("users"),
                vw.Select(vw.Column("id")),
            ).render()
        with pytest.raises(TypeError, match="Delete clause"):
            vw.Delete(cast("vw.Fragment", other.Table("users")))
        with pytest.raises(TypeError, match="fragment"):
            vw.Query(cast("vw.Fragment", vw.Delete(vw.Table("users"))))
