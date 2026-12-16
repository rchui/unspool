"""BDD coverage for the oracle SQL fragment API."""

from typing import cast

import pytest

import vw.oracle as vw
import vw.postgres as other


def describe_query_composition() -> None:
    def it_orders_clauses_and_binds_parameters() -> None:
        query = vw.Query(
            vw.Where(vw.Eq(vw.Column("active"), vw.Param("active", True))),
            vw.From(vw.Table("app.users")),
            vw.Select(vw.Column("id"), vw.Column("profile.name")),
        )

        result = query.render()
        assert result.query == 'SELECT "ID", "PROFILE"."NAME" FROM "APP"."USERS" WHERE "ACTIVE" = :active'
        assert result.params == {"active": True}

    def it_requires_exactly_one_select_clause() -> None:
        with pytest.raises(ValueError, match="exactly one Select"):
            vw.Query(vw.From(vw.Table("users"))).render()

    def it_rejects_duplicate_clauses() -> None:
        query = vw.Query(
            vw.Select(vw.Column("id")),
            vw.From(vw.Table("users")),
            vw.From(vw.Table("archived_users")),
        )

        with pytest.raises(ValueError, match="at most one From"):
            query.render()

    def it_rejects_fragments_from_another_dialect() -> None:
        with pytest.raises(TypeError, match="must be a"):
            vw.Query(cast("vw.Expression", other.Select(other.Column("id"))))

    def it_rejects_foreign_fragments_inside_composite_nodes() -> None:
        with pytest.raises(TypeError, match="Oracle fragment"):
            vw.Select(cast("vw.Expression", other.Column("id")))
        with pytest.raises(TypeError):
            vw.Eq(vw.Column("id"), cast("vw.Expression", other.Param("id", 1)))
        with pytest.raises(TypeError):
            vw.From(cast("vw.Expression", other.Table("users")))
        with pytest.raises(TypeError):
            vw.Where(cast("vw.Expression", other.Eq(other.Column("id"), other.Param("id", 1))))


def describe_query() -> None:
    def it_orders_distinct_ordering_limit_and_offset_clauses() -> None:
        query = vw.Query(
            vw.Offset(20),
            vw.FetchFirst(10),
            vw.OrderBy(vw.Desc(vw.Column("created_at"))),
            vw.Where(vw.Eq(vw.Column("active"), vw.Param("active", True))),
            vw.From(vw.Table("users")),
            vw.Select(vw.Distinct(), vw.Column("id"), vw.Column("created_at")),
        )

        result = query.render()
        assert result.query == (
            'SELECT DISTINCT "ID", "CREATED_AT" FROM "USERS" WHERE "ACTIVE" = :active '
            'ORDER BY "CREATED_AT" DESC OFFSET 20 ROWS FETCH FIRST 10 ROWS ONLY'
        )
        assert result.params == {"active": True}


def describe_join_clause_validation() -> None:
    def it_rejects_join_clauses_outside_from() -> None:
        query = vw.Query(
            vw.Select(vw.Column("a")),
            vw.Join(vw.Table("t"), vw.Eq(vw.Column("a"), vw.Column("b"))),
        )

        with pytest.raises(ValueError, match="inside a From clause"):
            query.render()
