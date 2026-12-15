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


def describe_distinct() -> None:
    def it_renders_select_distinct() -> None:
        result = vw.Query(vw.Select(vw.Distinct(), vw.Column("id"))).render()

        assert result.query == 'SELECT DISTINCT "id"'
        assert result.params == {}

    def it_rejects_misplaced_or_duplicate_distinct() -> None:
        with pytest.raises(ValueError, match="Distinct only as its first item"):
            vw.Select(vw.Column("id"), vw.Distinct())
        with pytest.raises(ValueError, match="Distinct only as its first item"):
            vw.Select(vw.Distinct(), vw.Distinct(), vw.Column("id"))


def describe_order_by() -> None:
    def it_renders_terms_with_explicit_asc_and_desc_directions() -> None:
        query = vw.Query(
            vw.OrderBy(vw.Desc(vw.Column("created_at")), vw.Asc(vw.Column("id"))),
            vw.Select(vw.Column("id"), vw.Column("created_at")),
            vw.From(vw.Table("users")),
        )

        result = query.render()
        assert result.query == 'SELECT "id", "created_at" FROM "users" ORDER BY "created_at" DESC, "id" ASC'
        assert result.params == {}

    def it_renders_unwrapped_terms() -> None:
        result = vw.Query(vw.Select(vw.Column("id")), vw.OrderBy(vw.Column("id"))).render()

        assert result.query == 'SELECT "id" ORDER BY "id"'

    def it_rejects_empty_order_by() -> None:
        with pytest.raises(ValueError, match="at least one expression"):
            vw.Query(vw.Select(vw.Column("id")), vw.OrderBy()).render()

    def it_rejects_duplicate_order_by_clauses() -> None:
        query = vw.Query(
            vw.Select(vw.Column("id")),
            vw.OrderBy(vw.Column("a")),
            vw.OrderBy(vw.Column("b")),
        )

        with pytest.raises(ValueError, match="at most one OrderBy"):
            query.render()

    def it_rejects_foreign_fragments() -> None:
        with pytest.raises(TypeError, match="Snowflake fragment"):
            vw.OrderBy(cast(vw.Fragment, other.Column("id")))
        with pytest.raises(TypeError):
            vw.Asc(cast(vw.Fragment, other.Column("id")))
        with pytest.raises(TypeError):
            vw.Desc(cast(vw.Fragment, other.Column("id")))


def describe_limit() -> None:
    def it_renders_literal_and_bound_limits() -> None:
        literal = vw.Query(vw.Select(vw.Column("id")), vw.Limit(10)).render()
        assert literal.query == 'SELECT "id" LIMIT 10'
        assert literal.params == {}

        bound = vw.Query(vw.Select(vw.Column("id")), vw.Limit(vw.Param("limit", 10))).render()
        assert bound.query == 'SELECT "id" LIMIT %(limit)s'
        assert bound.params == {"limit": 10}

    def it_rejects_duplicate_limit_clauses() -> None:
        query = vw.Query(vw.Select(vw.Column("id")), vw.Limit(1), vw.Limit(2))

        with pytest.raises(ValueError, match="at most one Limit"):
            query.render()

    def it_validates_limit_counts() -> None:
        with pytest.raises(ValueError, match="non-negative"):
            vw.Limit(-1)
        for value in (True, 1.5, "10", None, vw.Column("n")):
            with pytest.raises(TypeError, match="non-negative integer or Param"):
                vw.Limit(cast(vw.Param, value))

    def it_rejects_foreign_parameters() -> None:
        with pytest.raises(TypeError):
            vw.Limit(cast(vw.Param, other.Param("limit", 1)))


def describe_offset() -> None:
    def it_renders_literal_and_bound_offsets() -> None:
        literal = vw.Query(vw.Select(vw.Column("id")), vw.Limit(10), vw.Offset(20)).render()
        assert literal.query == 'SELECT "id" LIMIT 10 OFFSET 20'

        bound = vw.Query(
            vw.Select(vw.Column("id")),
            vw.Limit(vw.Param("limit", 10)),
            vw.Offset(vw.Param("offset", 20)),
        ).render()
        assert bound.query == 'SELECT "id" LIMIT %(limit)s OFFSET %(offset)s'
        assert bound.params == {"limit": 10, "offset": 20}

    def it_requires_limit_when_offset_is_present() -> None:
        with pytest.raises(ValueError, match="Offset requires Limit"):
            vw.Query(vw.Select(vw.Column("id")), vw.Offset(5)).render()

    def it_rejects_duplicate_offset_clauses() -> None:
        query = vw.Query(vw.Select(vw.Column("id")), vw.Limit(1), vw.Offset(1), vw.Offset(2))

        with pytest.raises(ValueError, match="at most one Offset"):
            query.render()

    def it_validates_offset_counts() -> None:
        with pytest.raises(ValueError, match="non-negative"):
            vw.Offset(-1)
        for value in (True, 1.5, "10", None, vw.Column("n")):
            with pytest.raises(TypeError, match="non-negative integer or Param"):
                vw.Offset(cast(vw.Param, value))

    def it_rejects_foreign_parameters() -> None:
        with pytest.raises(TypeError):
            vw.Offset(cast(vw.Param, other.Param("offset", 1)))


def describe_query() -> None:
    def it_orders_distinct_ordering_limit_and_offset_clauses() -> None:
        query = vw.Query(
            vw.Offset(20),
            vw.Limit(10),
            vw.OrderBy(vw.Desc(vw.Column("created_at"))),
            vw.Where(vw.Eq(vw.Column("active"), vw.Param("active", True))),
            vw.From(vw.Table("users")),
            vw.Select(vw.Distinct(), vw.Column("id"), vw.Column("created_at")),
        )

        result = query.render()
        assert result.query == (
            'SELECT DISTINCT "id", "created_at" FROM "users" WHERE "active" = %(active)s '
            'ORDER BY "created_at" DESC LIMIT 10 OFFSET 20'
        )
        assert result.params == {"active": True}


def describe_aliases() -> None:
    def it_aliases_select_expressions_with_as() -> None:
        query = vw.Query(
            vw.Select(
                vw.As(vw.Column("id"), "user_id"),
                vw.As(vw.Column("email"), "login"),
            ),
            vw.From(vw.Table("users")),
        )

        result = query.render()
        assert result.query == 'SELECT "id" AS "user_id", "email" AS "login" FROM "users"'
        assert result.params == {}

    def it_escapes_alias_quotes() -> None:
        result = vw.Query(vw.Select(vw.As(vw.Column("id"), 'a"b'))).render()

        assert result.query == 'SELECT "id" AS "a""b"'

    def it_aliases_tables_with_as() -> None:
        result = vw.Query(
            vw.Select(vw.Column("u.id")),
            vw.From(vw.As(vw.Table("app.users"), "u")),
        ).render()
        assert result.query == 'SELECT "u"."id" FROM "app"."users" AS "u"'

    def it_rejects_invalid_aliases_and_foreign_aliased_fragments() -> None:
        with pytest.raises(ValueError, match="must not be empty"):
            vw.As(vw.Column("id"), "")
        with pytest.raises(TypeError, match="must be a string"):
            vw.As(vw.Column("id"), cast(str, 1))
        with pytest.raises(TypeError, match="fragment"):
            vw.As(cast(vw.Fragment, other.Column("id")), "user_id")
        with pytest.raises(ValueError, match="cannot wrap"):
            vw.As(vw.As(vw.Column("id"), "a"), "b")
        with pytest.raises(ValueError, match="aliasable"):
            vw.As(vw.Distinct(), "d")


def describe_joins() -> None:
    def it_joins_tables_with_on_conditions_and_parameters() -> None:
        query = vw.Query(
            vw.Select(vw.Column("u.id"), vw.Column("o.total")),
            vw.From(
                vw.As(vw.Table("users"), "u"),
                vw.Join(
                    vw.As(vw.Table("orders"), "o"),
                    vw.Eq(vw.Column("u.id"), vw.Column("o.user_id")),
                ),
                vw.LeftJoin(
                    vw.As(vw.Table("payments"), "p"),
                    vw.Eq(vw.Column("p.order_id"), vw.Column("o.id")),
                ),
                vw.Join(
                    vw.As(vw.Table("accounts"), "a"),
                    vw.Eq(vw.Column("a.id"), vw.Param("account_id", 1)),
                ),
            ),
            vw.Where(vw.Eq(vw.Column("u.active"), vw.Param("active", True))),
        )

        result = query.render()
        assert (
            result.query
            == 'SELECT "u"."id", "o"."total" FROM "users" AS "u" JOIN "orders" AS "o" ON "u"."id" = "o"."user_id" LEFT JOIN "payments" AS "p" ON "p"."order_id" = "o"."id" JOIN "accounts" AS "a" ON "a"."id" = %(account_id)s WHERE "u"."active" = %(active)s'
        )
        assert result.params == {"account_id": 1, "active": True}

    def it_renders_join_variants() -> None:
        query = vw.Query(
            vw.Select(vw.Column("u.id")),
            vw.From(
                vw.As(vw.Table("users"), "u"),
                vw.Join(
                    vw.As(vw.Table("orders"), "o"),
                    vw.Eq(vw.Column("u.id"), vw.Column("o.user_id")),
                    kind="right",
                ),
                vw.FullJoin(
                    vw.As(vw.Table("items"), "i"),
                    vw.Eq(vw.Column("u.id"), vw.Column("i.user_id")),
                ),
                vw.CrossJoin(vw.As(vw.Table("tags"), "t")),
            ),
        )

        result = query.render()
        assert (
            result.query
            == 'SELECT "u"."id" FROM "users" AS "u" RIGHT JOIN "orders" AS "o" ON "u"."id" = "o"."user_id" FULL JOIN "items" AS "i" ON "u"."id" = "i"."user_id" CROSS JOIN "tags" AS "t"'
        )

    def it_validates_join_conditions_and_kinds() -> None:
        with pytest.raises(ValueError, match="requires an ON condition"):
            vw.Join(vw.Table("orders"))
        with pytest.raises(ValueError, match="Unsupported Join kind"):
            vw.Join(vw.Table("orders"), vw.Eq(vw.Column("a"), vw.Column("b")), kind="sideways")
        with pytest.raises(ValueError, match="does not accept an ON condition"):
            vw.Join(
                vw.Table("orders"),
                vw.Eq(vw.Column("a"), vw.Column("b")),
                kind="cross",
            )
        with pytest.raises(TypeError, match="Join condition"):
            vw.Join(vw.Table("orders"), cast(vw.Fragment, other.Column("id")))
        with pytest.raises(TypeError, match="Join source"):
            vw.Join(cast(vw.Fragment, other.Table("orders")), vw.Eq(vw.Column("a"), vw.Column("b")))

    def it_rejects_non_join_extra_from_sources() -> None:
        with pytest.raises(TypeError, match="From join"):
            vw.From(vw.Table("users"), cast(vw.Join, vw.Table("orders")))

    def it_rejects_join_clauses_outside_from() -> None:
        query = vw.Query(
            vw.Select(vw.Column("a")),
            vw.Join(vw.Table("t"), vw.Eq(vw.Column("a"), vw.Column("b"))),
        )

        with pytest.raises(ValueError, match="inside a From clause"):
            query.render()
