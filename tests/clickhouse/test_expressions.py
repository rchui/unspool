"""BDD coverage for the clickhouse SQL fragment API."""

from typing import cast

import pytest

import vw.clickhouse as vw
import vw.postgres as other


def describe_expressions() -> None:
    def it_renders_comparisons_with_bound_parameters() -> None:
        query = vw.Query(
            vw.Select(vw.Column("id")),
            vw.From(vw.Table("users")),
            vw.Where(
                vw.And(
                    vw.Ne(vw.Column("status"), vw.Param("status", "deleted")),
                    vw.Gt(vw.Column("age"), vw.Param("min_age", 17)),
                    vw.Lte(vw.Column("age"), vw.Param("max_age", 65)),
                )
            ),
        )

        result = query.render()
        assert result.query == (
            "SELECT `id` FROM `users` WHERE `status` <> %(status)s AND `age` > %(min_age)s AND `age` <= %(max_age)s"
        )
        assert result.params == {"status": "deleted", "min_age": 17, "max_age": 65}

    def it_renders_boolean_combinators_with_grouping() -> None:
        query = vw.Query(
            vw.Select(vw.Column("id")),
            vw.From(vw.Table("users")),
            vw.Where(
                vw.And(
                    vw.Eq(vw.Column("active"), vw.Param("active", True)),
                    vw.Or(
                        vw.Lt(vw.Column("score"), vw.Param("low", 10)),
                        vw.And(
                            vw.Gte(vw.Column("score"), vw.Param("min_score", 20)),
                            vw.Lte(vw.Column("score"), vw.Param("max_score", 30)),
                        ),
                    ),
                )
            ),
        )

        result = query.render()
        assert result.query == (
            "SELECT `id` FROM `users` WHERE `active` = %(active)s AND (`score` < %(low)s OR (`score` >= %(min_score)s AND `score` <= %(max_score)s))"
        )
        assert result.params == {"active": True, "low": 10, "min_score": 20, "max_score": 30}

    def it_renders_not_conditions() -> None:
        simple = vw.Query(
            vw.Select(vw.Column("id")),
            vw.Where(vw.Not(vw.Eq(vw.Column("active"), vw.Param("active", True)))),
        ).render()
        assert simple.query == "SELECT `id` WHERE NOT `active` = %(active)s"
        assert simple.params == {"active": True}

        grouped = vw.Query(
            vw.Select(vw.Column("id")),
            vw.Where(
                vw.Not(
                    vw.Or(
                        vw.IsNull(vw.Column("email")),
                        vw.Eq(vw.Column("active"), vw.Param("active", False)),
                    )
                )
            ),
        ).render()
        assert grouped.query == ("SELECT `id` WHERE NOT (`email` IS NULL OR `active` = %(active)s)")
        assert grouped.params == {"active": False}

    def it_renders_in_predicates() -> None:
        variadic = vw.Query(
            vw.Select(vw.Column("id")),
            vw.Where(
                vw.In(
                    vw.Column("id"),
                    vw.Param("id1", 1),
                    vw.Param("id2", 2),
                )
            ),
        ).render()
        assert variadic.query == "SELECT `id` WHERE `id` IN (%(id1)s, %(id2)s)"
        assert variadic.params == {"id1": 1, "id2": 2}

        sequence = vw.Query(
            vw.Select(vw.Column("id")),
            vw.Where(vw.In(vw.Column("id"), [vw.Param("id1", 1), vw.Param("id2", 2)])),
        ).render()
        assert sequence.query == "SELECT `id` WHERE `id` IN (%(id1)s, %(id2)s)"

        keyword = vw.Query(
            vw.Select(vw.Column("id")),
            vw.Where(vw.In(vw.Column("id"), values=(vw.Param("id1", 1),))),
        ).render()
        assert keyword.query == "SELECT `id` WHERE `id` IN (%(id1)s)"

    def it_renders_is_null_predicates() -> None:
        result = vw.Query(
            vw.Select(vw.Column("id")),
            vw.From(vw.Table("users")),
            vw.Where(vw.IsNull(vw.Column("deleted_at"))),
        ).render()

        assert result.query == "SELECT `id` FROM `users` WHERE `deleted_at` IS NULL"
        assert result.params == {}

    def it_validates_empty_combinators_and_in_values() -> None:
        with pytest.raises(ValueError, match="at least one condition"):
            vw.And()
        with pytest.raises(ValueError, match="at least one condition"):
            vw.Or()
        with pytest.raises(ValueError, match="at least one value"):
            vw.In(vw.Column("id"))
        with pytest.raises(ValueError, match="at least one value"):
            vw.In(vw.Column("id"), [])

    def it_rejects_unordered_or_invalid_in_and_combinator_inputs() -> None:
        with pytest.raises(TypeError, match="ordered"):
            vw.In(vw.Column("id"), cast(vw.Fragment, {vw.Param("id", 1)}))
        with pytest.raises(TypeError, match="ordered"):
            vw.And(cast(vw.Fragment, {vw.IsNull(vw.Column("deleted_at"))}))
        with pytest.raises(TypeError, match="In values must be"):
            vw.In(vw.Column("id"), values=cast(vw.Fragment, "ab"))
        with pytest.raises(TypeError, match="In values must be"):
            vw.In(vw.Column("id"), values=cast(vw.Fragment, 5))
        with pytest.raises(TypeError, match="And conditions must be"):
            vw.And(cast(vw.Fragment, "ab"))

    def it_rejects_foreign_fragments_in_expressions() -> None:
        with pytest.raises(TypeError):
            vw.Ne(vw.Column("id"), cast(vw.Fragment, other.Param("id", 1)))
        with pytest.raises(TypeError):
            vw.Lt(vw.Column("id"), cast(vw.Fragment, other.Param("id", 1)))
        with pytest.raises(TypeError):
            vw.Lte(vw.Column("id"), cast(vw.Fragment, other.Param("id", 1)))
        with pytest.raises(TypeError):
            vw.Gt(vw.Column("id"), cast(vw.Fragment, other.Param("id", 1)))
        with pytest.raises(TypeError):
            vw.Gte(vw.Column("id"), cast(vw.Fragment, other.Param("id", 1)))
        with pytest.raises(TypeError):
            vw.And(cast(vw.Fragment, other.Column("id")))
        with pytest.raises(TypeError):
            vw.Or(cast(vw.Fragment, other.Column("id")))
        with pytest.raises(TypeError):
            vw.Not(cast(vw.Fragment, other.Column("id")))
        with pytest.raises(TypeError):
            vw.In(cast(vw.Fragment, other.Column("id")), vw.Param("id", 1))
        with pytest.raises(TypeError):
            vw.In(vw.Column("id"), cast(vw.Fragment, other.Param("id", 1)))
        with pytest.raises(TypeError):
            vw.IsNull(cast(vw.Fragment, other.Column("id")))
