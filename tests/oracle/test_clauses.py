"""BDD coverage for the oracle SQL fragment API."""

from typing import cast

import pytest

import vw.oracle as vw
import vw.postgres as other


def describe_distinct() -> None:
    def it_renders_select_distinct() -> None:
        result = vw.Query(vw.Select(vw.Distinct(), vw.Column("id"))).render()

        assert result.query == 'SELECT DISTINCT "ID"'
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
        assert result.query == 'SELECT "ID", "CREATED_AT" FROM "USERS" ORDER BY "CREATED_AT" DESC, "ID" ASC'
        assert result.params == {}

    def it_renders_unwrapped_terms() -> None:
        result = vw.Query(vw.Select(vw.Column("id")), vw.OrderBy(vw.Column("id"))).render()

        assert result.query == 'SELECT "ID" ORDER BY "ID"'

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
        with pytest.raises(TypeError, match="Oracle fragment"):
            vw.OrderBy(cast("vw.Expression", other.Column("id")))
        with pytest.raises(TypeError):
            vw.Asc(cast("vw.Expression", other.Column("id")))
        with pytest.raises(TypeError):
            vw.Desc(cast("vw.Expression", other.Column("id")))


def describe_fetch_first() -> None:
    def it_renders_literal_and_bound_fetch_first() -> None:
        literal = vw.Query(vw.Select(vw.Column("id")), vw.FetchFirst(10)).render()
        assert literal.query == 'SELECT "ID" FETCH FIRST 10 ROWS ONLY'
        assert literal.params == {}

        bound = vw.Query(vw.Select(vw.Column("id")), vw.FetchFirst(vw.Param("limit", 10))).render()
        assert bound.query == 'SELECT "ID" FETCH FIRST :limit ROWS ONLY'
        assert bound.params == {"limit": 10}

    def it_rejects_duplicate_fetch_first_clauses() -> None:
        query = vw.Query(vw.Select(vw.Column("id")), vw.FetchFirst(1), vw.FetchFirst(2))

        with pytest.raises(ValueError, match="at most one FetchFirst"):
            query.render()

    def it_validates_fetch_first_counts() -> None:
        with pytest.raises(ValueError, match="non-negative"):
            vw.FetchFirst(-1)
        for value in (True, 1.5, "10", None, vw.Column("n")):
            with pytest.raises(TypeError, match="non-negative integer or Param"):
                vw.FetchFirst(cast("vw.Param", value))

    def it_rejects_foreign_parameters() -> None:
        with pytest.raises(TypeError):
            vw.FetchFirst(cast("vw.Param", other.Param("limit", 1)))


def describe_offset() -> None:
    def it_renders_literal_and_bound_offsets() -> None:
        literal = vw.Query(vw.Select(vw.Column("id")), vw.FetchFirst(10), vw.Offset(20)).render()
        assert literal.query == 'SELECT "ID" OFFSET 20 ROWS FETCH FIRST 10 ROWS ONLY'

        bound = vw.Query(
            vw.Select(vw.Column("id")),
            vw.FetchFirst(vw.Param("limit", 10)),
            vw.Offset(vw.Param("offset", 20)),
        ).render()
        assert bound.query == 'SELECT "ID" OFFSET :offset ROWS FETCH FIRST :limit ROWS ONLY'
        assert bound.params == {"limit": 10, "offset": 20}

    def it_allows_offset_without_fetch_first() -> None:
        result = vw.Query(vw.Select(vw.Column("id")), vw.Offset(5)).render()

        assert result.query == 'SELECT "ID" OFFSET 5 ROWS'

    def it_rejects_duplicate_offset_clauses() -> None:
        query = vw.Query(vw.Select(vw.Column("id")), vw.FetchFirst(1), vw.Offset(1), vw.Offset(2))

        with pytest.raises(ValueError, match="at most one Offset"):
            query.render()

    def it_validates_offset_counts() -> None:
        with pytest.raises(ValueError, match="non-negative"):
            vw.Offset(-1)
        for value in (True, 1.5, "10", None, vw.Column("n")):
            with pytest.raises(TypeError, match="non-negative integer or Param"):
                vw.Offset(cast("vw.Param", value))

    def it_rejects_foreign_parameters() -> None:
        with pytest.raises(TypeError):
            vw.Offset(cast("vw.Param", other.Param("offset", 1)))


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
        assert result.query == 'SELECT "ID" AS "USER_ID", "EMAIL" AS "LOGIN" FROM "USERS"'
        assert result.params == {}

    def it_escapes_alias_quotes() -> None:
        result = vw.Query(vw.Select(vw.As(vw.Column("id"), 'a"b'))).render()

        assert result.query == 'SELECT "ID" AS "A""B"'

    def it_aliases_tables_with_as() -> None:
        result = vw.Query(
            vw.Select(vw.Column("u.id")),
            vw.From(vw.As(vw.Table("app.users"), "u")),
        ).render()
        assert result.query == 'SELECT "U"."ID" FROM "APP"."USERS" "U"'

    def it_preserves_alias_case_when_requested() -> None:
        result = vw.Query(
            vw.Select(vw.As(vw.Column("id", preserve_case=True), "user_id", preserve_case=True)),
        ).render()

        assert result.query == 'SELECT "id" AS "user_id"'

    def it_validates_preserve_case_flags_on_aliases() -> None:
        with pytest.raises(TypeError, match="preserve_case must be a bool"):
            vw.As(vw.Column("id"), "user_id", preserve_case=cast("bool", "yes"))  # ty: ignore[disjoint-cast]

    def it_rejects_invalid_aliases_and_foreign_aliased_fragments() -> None:
        with pytest.raises(ValueError, match="must not be empty"):
            vw.As(vw.Column("id"), "")
        with pytest.raises(TypeError, match="must be a string"):
            vw.As(vw.Column("id"), cast("str", 1))  # ty: ignore[disjoint-cast]
        with pytest.raises(TypeError, match="fragment"):
            vw.As(cast("vw.Expression", other.Column("id")), "user_id")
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
            == 'SELECT "U"."ID", "O"."TOTAL" FROM "USERS" "U" JOIN "ORDERS" "O" ON "U"."ID" = "O"."USER_ID" LEFT JOIN "PAYMENTS" "P" ON "P"."ORDER_ID" = "O"."ID" JOIN "ACCOUNTS" "A" ON "A"."ID" = :account_id WHERE "U"."ACTIVE" = :active'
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
            == 'SELECT "U"."ID" FROM "USERS" "U" RIGHT JOIN "ORDERS" "O" ON "U"."ID" = "O"."USER_ID" FULL JOIN "ITEMS" "I" ON "U"."ID" = "I"."USER_ID" CROSS JOIN "TAGS" "T"'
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
            vw.Join(vw.Table("orders"), cast("vw.Expression", other.Column("id")))
        with pytest.raises(TypeError, match="Join source"):
            vw.Join(cast("vw.Expression", other.Table("orders")), vw.Eq(vw.Column("a"), vw.Column("b")))

    def it_rejects_non_join_extra_from_sources() -> None:
        with pytest.raises(TypeError, match="From join"):
            vw.From(vw.Table("users"), cast("vw.Join", vw.Table("orders")))


def describe_group_by_and_having() -> None:
    def it_renders_grouping_and_having_clauses_in_query_order() -> None:
        query = vw.Query(
            vw.Having(vw.Gt(vw.Column("total"), vw.Param("minimum", 10))),
            vw.GroupBy(vw.Column("region"), vw.Column("status")),
            vw.From(vw.Table("orders")),
            vw.Select(vw.Column("region"), vw.Column("status")),
            vw.Where(vw.Eq(vw.Column("active"), vw.Param("active", True))),
        )

        result = query.render()
        assert (
            result.query
            == 'SELECT "REGION", "STATUS" FROM "ORDERS" WHERE "ACTIVE" = :active GROUP BY "REGION", "STATUS" HAVING "TOTAL" > :minimum'
        )
        assert result.params == {"active": True, "minimum": 10}

    def it_validates_group_by_and_having_fragments() -> None:
        with pytest.raises(ValueError, match="at least one expression"):
            vw.GroupBy()
        with pytest.raises(TypeError, match="Oracle fragment"):
            vw.GroupBy(cast("vw.Fragment", other.Column("id")))
        with pytest.raises(TypeError, match="Oracle fragment"):
            vw.Having(cast("vw.Fragment", other.Column("id")))
        with pytest.raises(ValueError, match="at most one GroupBy"):
            vw.Query(
                vw.Select(vw.Column("id")),
                vw.GroupBy(vw.Column("a")),
                vw.GroupBy(vw.Column("b")),
            ).render()
        with pytest.raises(ValueError, match="at most one Having"):
            vw.Query(
                vw.Select(vw.Column("id")),
                vw.Having(vw.Eq(vw.Column("a"), vw.Param("a", 1))),
                vw.Having(vw.Eq(vw.Column("b"), vw.Param("b", 2))),
            ).render()


def describe_set_operations() -> None:
    def it_renders_each_set_operation_before_ordering_and_pagination() -> None:
        right = vw.Query(vw.Select(vw.Column("id")), vw.From(vw.Table("archived")))
        for operation, keyword in (
            (vw.Union, "UNION"),
            (vw.UnionAll, "UNION ALL"),
            (vw.Intersect, "INTERSECT"),
            (vw.Minus, "MINUS"),
        ):
            result = vw.Query(
                vw.OrderBy(vw.Column("id")),
                operation(right),
                vw.From(vw.Table("active")),
                vw.Select(vw.Column("id")),
                vw.FetchFirst(5),
            ).render()
            assert result.query == (
                f'SELECT "ID" FROM "ACTIVE" {keyword} SELECT "ID" FROM "ARCHIVED" ORDER BY "ID" FETCH FIRST 5 ROWS ONLY'
            )
            assert result.params == {}

    def it_rejects_multiple_set_operation_clauses_in_one_query() -> None:
        right = vw.Query(vw.Select(vw.Column("id")), vw.From(vw.Table("archived")))
        with pytest.raises(ValueError, match="at most one set operation"):
            vw.Query(
                vw.Select(vw.Column("id")),
                vw.From(vw.Table("active")),
                vw.Union(right),
                vw.Intersect(right),
            ).render()

    def it_parenthesizes_nested_set_operands() -> None:
        inner = vw.Query(vw.Select(vw.Column("id")), vw.From(vw.Table("c")))
        right = vw.Query(
            vw.Select(vw.Column("id")),
            vw.From(vw.Table("b")),
            vw.Intersect(inner),
        )
        result = vw.Query(
            vw.Select(vw.Column("id")),
            vw.From(vw.Table("a")),
            vw.Union(right),
        ).render()

        assert result.query == ('SELECT "ID" FROM "A" UNION (SELECT "ID" FROM "B" INTERSECT SELECT "ID" FROM "C")')

    def it_binds_parameters_and_parenthesizes_grouped_right_operands() -> None:
        right = vw.Query(
            vw.Select(vw.Column("id")),
            vw.Where(vw.Eq(vw.Column("active"), vw.Param("active", True))),
            vw.OrderBy(vw.Column("id")),
            vw.FetchFirst(2),
        )
        result = vw.Query(
            vw.Select(vw.Column("id")),
            vw.Where(vw.Gt(vw.Column("id"), vw.Param("minimum", 5))),
            vw.Union(right),
        ).render()

        assert result.query == (
            'SELECT "ID" WHERE "ID" > :minimum '
            'UNION (SELECT "ID" WHERE "ACTIVE" = :active '
            'ORDER BY "ID" FETCH FIRST 2 ROWS ONLY)'
        )
        assert result.params == {"minimum": 5, "active": True}

    def it_rejects_foreign_queries() -> None:
        foreign = cast("vw.Query", other.Query(other.Select(other.Column("id"))))
        for operation in (vw.Union, vw.UnionAll, vw.Intersect, vw.Minus):
            with pytest.raises(TypeError, match="Oracle Query"):
                operation(foreign)


def describe_ctes() -> None:
    def it_renders_ctes_with_columns_and_parameters() -> None:
        first = vw.Query(
            vw.Select(vw.Column("id")),
            vw.From(vw.Table("users")),
            vw.Where(vw.Eq(vw.Column("active"), vw.Param("active", True))),
        )
        second = vw.Query(vw.Select(vw.Column("user_id")), vw.From(vw.Table("orders")))
        result = vw.Query(
            vw.With(("active_users", first, ("user_id",)), ("orders", second)),
            vw.Select(vw.Column("user_id")),
            vw.From(vw.Table("active_users")),
        ).render()

        assert result.query == (
            'WITH "ACTIVE_USERS" ("USER_ID") AS '
            '(SELECT "ID" FROM "USERS" WHERE "ACTIVE" = :active), '
            '"ORDERS" AS (SELECT "USER_ID" FROM "ORDERS") '
            'SELECT "USER_ID" FROM "ACTIVE_USERS"'
        )
        assert result.params == {"active": True}

    def it_supports_cte_shorthand_and_recursive() -> None:
        base = vw.Query(vw.Select(vw.Column("id")))
        result = vw.Query(
            vw.With("tree", base, recursive=True),
            vw.Select(vw.Column("id")),
            vw.From(vw.Table("tree")),
        ).render()

        assert result.query == ('WITH RECURSIVE "TREE" AS (SELECT "ID") SELECT "ID" FROM "TREE"')

        column_result = vw.Query(
            vw.With("tagged", base, ("node_id",)),
            vw.Select(vw.Column("node_id")),
            vw.From(vw.Table("tagged")),
        ).render()
        assert column_result.query == ('WITH "TAGGED" ("NODE_ID") AS (SELECT "ID") SELECT "NODE_ID" FROM "TAGGED"')

    def it_quotes_cte_columns_without_splitting_dots() -> None:
        base = vw.Query(vw.Select(vw.Column("id")))
        result = vw.Query(
            vw.With(("c", base, ("a.b",))),
            vw.Select(vw.Column("id")),
            vw.From(vw.Table("c")),
        ).render()

        assert result.query == ('WITH "C" ("A.B") AS (SELECT "ID") SELECT "ID" FROM "C"')

    def it_validates_ctes() -> None:
        base = vw.Query(vw.Select(vw.Column("id")))
        foreign = cast("vw.Query", other.Query(other.Select(other.Column("id"))))
        with pytest.raises(ValueError, match="at least one CTE"):
            vw.With()
        with pytest.raises(TypeError, match="tuple"):
            vw.With(cast("object", "single"))
        with pytest.raises(TypeError, match="Oracle Query"):
            vw.With(("x", foreign))
        with pytest.raises(TypeError, match="Oracle Query"):
            vw.With("a", "b")
        with pytest.raises(ValueError, match="Duplicate With name"):
            vw.With(("x", base), ("x", base))
        with pytest.raises(ValueError, match="Duplicate With name"):
            vw.With(("t", base), ("T", base))
        with pytest.raises(ValueError, match="must not be empty"):
            vw.With(("", base))
        with pytest.raises(TypeError, match="recursive"):
            vw.With(("x", base), recursive=cast("bool", 1))  # ty: ignore[disjoint-cast]


def describe_join_using_and_natural() -> None:
    def it_renders_using_and_natural_joins() -> None:
        result = vw.Query(
            vw.Select(vw.Column("id")),
            vw.From(
                vw.Table("users"),
                vw.Join(vw.Table("orders"), vw.Using(vw.Column("user_id"))),
                vw.NaturalLeftJoin(vw.Table("payments")),
            ),
        ).render()

        assert result.query == 'SELECT "ID" FROM "USERS" JOIN "ORDERS" USING ("USER_ID") NATURAL LEFT JOIN "PAYMENTS"'

    def it_validates_using_and_natural_conditions() -> None:
        with pytest.raises(ValueError, match="both ON and USING"):
            vw.Join(
                vw.Table("orders"),
                vw.On(vw.Eq(vw.Column("a"), vw.Column("b"))),
                using=vw.Using(vw.Column("id")),
            )
        with pytest.raises(ValueError, match="does not accept an ON condition"):
            vw.Join(
                vw.Table("orders"),
                vw.On(vw.Eq(vw.Column("a"), vw.Column("b"))),
                kind="natural",
            )
        with pytest.raises(ValueError, match="inside a Join clause"):
            vw.Query(vw.Select(vw.Column("id")), vw.Using(vw.Column("id"))).render()

    def it_rejects_qualified_using_columns_and_invalid_sources() -> None:
        with pytest.raises(ValueError, match="unqualified"):
            vw.Using(vw.Column("o.user_id"))
        with pytest.raises(ValueError, match="On condition"):
            vw.On(vw.On(vw.Eq(vw.Column("a"), vw.Column("b"))))
        with pytest.raises(ValueError, match="On condition"):
            vw.On(vw.Using(vw.Column("id")))
        with pytest.raises(ValueError, match="From source"):
            vw.From(vw.Using(vw.Column("id")))
        with pytest.raises(ValueError, match="Join source"):
            vw.Join(vw.Using(vw.Column("id")), vw.Eq(vw.Column("a"), vw.Column("b")))
        with pytest.raises(TypeError, match="Join kind must be a string"):
            vw.NaturalJoin(vw.Table("orders"), kind=cast("str", 5))  # ty: ignore[disjoint-cast]
        with pytest.raises(ValueError, match="Join using"):
            vw.Join(vw.Table("orders"), using=[])
