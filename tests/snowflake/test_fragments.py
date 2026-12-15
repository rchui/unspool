"""BDD coverage for the snowflake SQL fragment API."""

from typing import cast

import pytest

import vw.duckdb as other
import vw.snowflake as vw


def describe_fragments() -> None:
    def it_orders_clauses_and_binds_parameters() -> None:
        query = vw.Query(
            vw.Where(vw.Eq(vw.Column("active"), vw.Param("active", True))),
            vw.From(vw.Table("app.users")),
            vw.Select(vw.Column("id"), vw.Column("profile.name")),
        )

        result = query.render()
        assert result.query == 'SELECT "id", "profile"."name" FROM "app"."users" WHERE "active" = %(active)s'
        assert result.params == {"active": True}

    def it_escapes_identifier_quotes() -> None:
        result = vw.Query(vw.Select(vw.Column('a"b'))).render()

        assert result.query == 'SELECT "a""b"'
        assert result.params == {}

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
            vw.Query(cast(vw.Fragment, other.Select(other.Column("id"))))

    def it_rejects_foreign_fragments_inside_composite_nodes() -> None:
        with pytest.raises(TypeError, match="Snowflake fragment"):
            vw.Select(cast(vw.Fragment, other.Column("id")))
        with pytest.raises(TypeError):
            vw.Eq(vw.Column("id"), cast(vw.Fragment, other.Param("id", 1)))
        with pytest.raises(TypeError):
            vw.From(cast(vw.Fragment, other.Table("users")))
        with pytest.raises(TypeError):
            vw.Where(cast(vw.Fragment, other.Eq(other.Column("id"), other.Param("id", 1))))

    def it_rejects_invalid_parameter_names() -> None:
        query = vw.Query(vw.Select(vw.Param("bad name", 1)))

        with pytest.raises(ValueError, match="valid SQL parameter identifiers"):
            query.render()
