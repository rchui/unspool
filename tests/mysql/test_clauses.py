"""BDD coverage for the mysql SQL fragment API."""

from typing import cast

import pytest

import vw.mysql as vw
import vw.postgres as other


def describe_distinct() -> None:
    def it_renders_select_distinct() -> None:
        result = vw.Query(vw.Select(vw.Distinct(), vw.Column("id"))).render()

        assert result.query == "SELECT DISTINCT `id`"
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
        assert result.query == "SELECT `id`, `created_at` FROM `users` ORDER BY `created_at` DESC, `id` ASC"
        assert result.params == {}

    def it_renders_unwrapped_terms() -> None:
        result = vw.Query(vw.Select(vw.Column("id")), vw.OrderBy(vw.Column("id"))).render()

        assert result.query == "SELECT `id` ORDER BY `id`"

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
        with pytest.raises(TypeError, match="MySQL fragment"):
            vw.OrderBy(cast("vw.Expression", other.Column("id")))
        with pytest.raises(TypeError):
            vw.Asc(cast("vw.Expression", other.Column("id")))
        with pytest.raises(TypeError):
            vw.Desc(cast("vw.Expression", other.Column("id")))


def describe_limit() -> None:
    def it_renders_literal_and_bound_limits() -> None:
        literal = vw.Query(vw.Select(vw.Column("id")), vw.Limit(10)).render()
        assert literal.query == "SELECT `id` LIMIT 10"
        assert literal.params == {}

        bound = vw.Query(vw.Select(vw.Column("id")), vw.Limit(vw.Param("limit", 10))).render()
        assert bound.query == "SELECT `id` LIMIT %(limit)s"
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
                vw.Limit(cast("vw.Param", value))

    def it_rejects_foreign_parameters() -> None:
        with pytest.raises(TypeError):
            vw.Limit(cast("vw.Param", other.Param("limit", 1)))


def describe_offset() -> None:
    def it_renders_literal_and_bound_offsets() -> None:
        literal = vw.Query(vw.Select(vw.Column("id")), vw.Limit(10), vw.Offset(20)).render()
        assert literal.query == "SELECT `id` LIMIT 10 OFFSET 20"

        bound = vw.Query(
            vw.Select(vw.Column("id")),
            vw.Limit(vw.Param("limit", 10)),
            vw.Offset(vw.Param("offset", 20)),
        ).render()
        assert bound.query == "SELECT `id` LIMIT %(limit)s OFFSET %(offset)s"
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
        assert result.query == "SELECT `id` AS `user_id`, `email` AS `login` FROM `users`"
        assert result.params == {}

    def it_escapes_alias_quotes() -> None:
        result = vw.Query(vw.Select(vw.As(vw.Column("id"), "a`b"))).render()

        assert result.query == "SELECT `id` AS `a``b`"

    def it_aliases_tables_with_as() -> None:
        result = vw.Query(
            vw.Select(vw.Column("u.id")),
            vw.From(vw.As(vw.Table("app.users"), "u")),
        ).render()
        assert result.query == "SELECT `u`.`id` FROM `app`.`users` AS `u`"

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
            == "SELECT `u`.`id`, `o`.`total` FROM `users` AS `u` JOIN `orders` AS `o` ON `u`.`id` = `o`.`user_id` LEFT JOIN `payments` AS `p` ON `p`.`order_id` = `o`.`id` JOIN `accounts` AS `a` ON `a`.`id` = %(account_id)s WHERE `u`.`active` = %(active)s"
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
                vw.CrossJoin(vw.As(vw.Table("tags"), "t")),
            ),
        )

        result = query.render()
        assert (
            result.query
            == "SELECT `u`.`id` FROM `users` AS `u` RIGHT JOIN `orders` AS `o` ON `u`.`id` = `o`.`user_id` CROSS JOIN `tags` AS `t`"
        )

    def it_validates_join_conditions_and_kinds() -> None:
        with pytest.raises(ValueError, match="requires an ON condition"):
            vw.Join(vw.Table("orders"))
        with pytest.raises(ValueError, match="Unsupported Join kind"):
            vw.Join(vw.Table("orders"), vw.Eq(vw.Column("a"), vw.Column("b")), kind="sideways")
        with pytest.raises(ValueError, match="Unsupported Join kind"):
            vw.Join(vw.Table("orders"), vw.Eq(vw.Column("a"), vw.Column("b")), kind="full")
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
        assert result.query == (
            "SELECT `region`, `status` FROM `orders` "
            "WHERE `active` = %(active)s "
            "GROUP BY `region`, `status` "
            "HAVING `total` > %(minimum)s"
        )
        assert result.params == {"active": True, "minimum": 10}

    def it_validates_group_by_and_having_fragments() -> None:
        with pytest.raises(ValueError, match="at least one expression"):
            vw.GroupBy()
        with pytest.raises(TypeError, match="MySQL fragment"):
            vw.GroupBy(cast("vw.Fragment", other.Column("id")))
        with pytest.raises(TypeError, match="MySQL fragment"):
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
            (vw.Except, "EXCEPT"),
        ):
            result = vw.Query(
                vw.OrderBy(vw.Column("id")),
                operation(right),
                vw.From(vw.Table("active")),
                vw.Select(vw.Column("id")),
                vw.Limit(5),
            ).render()
            assert result.query == (
                f"SELECT `id` FROM `active` {keyword} SELECT `id` FROM `archived` ORDER BY `id` LIMIT 5"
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

        assert result.query == ("SELECT `id` FROM `a` UNION (SELECT `id` FROM `b` INTERSECT SELECT `id` FROM `c`)")

    def it_binds_parameters_and_parenthesizes_grouped_right_operands() -> None:
        right = vw.Query(
            vw.Select(vw.Column("id")),
            vw.Where(vw.Eq(vw.Column("active"), vw.Param("active", True))),
            vw.OrderBy(vw.Column("id")),
            vw.Limit(2),
        )
        result = vw.Query(
            vw.Select(vw.Column("id")),
            vw.Where(vw.Gt(vw.Column("id"), vw.Param("minimum", 5))),
            vw.Union(right),
        ).render()

        assert result.query == (
            "SELECT `id` WHERE `id` > %(minimum)s UNION (SELECT `id` WHERE `active` = %(active)s ORDER BY `id` LIMIT 2)"
        )
        assert result.params == {"minimum": 5, "active": True}

    def it_rejects_foreign_queries() -> None:
        foreign = cast("vw.Query", other.Query(other.Select(other.Column("id"))))
        for operation in (vw.Union, vw.UnionAll, vw.Intersect, vw.Except):
            with pytest.raises(TypeError, match="MySQL Query"):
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
            "WITH `active_users` (`user_id`) AS "
            "(SELECT `id` FROM `users` WHERE `active` = %(active)s), "
            "`orders` AS (SELECT `user_id` FROM `orders`) "
            "SELECT `user_id` FROM `active_users`"
        )
        assert result.params == {"active": True}

    def it_supports_cte_shorthand_and_recursive() -> None:
        base = vw.Query(vw.Select(vw.Column("id")))
        result = vw.Query(
            vw.With("tree", base, recursive=True),
            vw.Select(vw.Column("id")),
            vw.From(vw.Table("tree")),
        ).render()

        assert result.query == ("WITH RECURSIVE `tree` AS (SELECT `id`) SELECT `id` FROM `tree`")

        column_result = vw.Query(
            vw.With("tagged", base, ("node_id",)),
            vw.Select(vw.Column("node_id")),
            vw.From(vw.Table("tagged")),
        ).render()
        assert column_result.query == ("WITH `tagged` (`node_id`) AS (SELECT `id`) SELECT `node_id` FROM `tagged`")

    def it_quotes_cte_columns_without_splitting_dots() -> None:
        base = vw.Query(vw.Select(vw.Column("id")))
        result = vw.Query(
            vw.With(("c", base, ("a.b",))),
            vw.Select(vw.Column("id")),
            vw.From(vw.Table("c")),
        ).render()

        assert result.query == ("WITH `c` (`a.b`) AS (SELECT `id`) SELECT `id` FROM `c`")

    def it_validates_ctes() -> None:
        base = vw.Query(vw.Select(vw.Column("id")))
        foreign = cast("vw.Query", other.Query(other.Select(other.Column("id"))))
        with pytest.raises(ValueError, match="at least one CTE"):
            vw.With()
        with pytest.raises(TypeError, match="tuple"):
            vw.With(cast("object", "single"))
        with pytest.raises(TypeError, match="MySQL Query"):
            vw.With(("x", foreign))
        with pytest.raises(TypeError, match="MySQL Query"):
            vw.With("a", "b")
        with pytest.raises(ValueError, match="Duplicate With name"):
            vw.With(("x", base), ("x", base))
        with pytest.raises(ValueError, match="must not be empty"):
            vw.With(("", base))
        with pytest.raises(TypeError, match="recursive"):
            vw.With(("x", base), recursive=cast("bool", 1))  # ty: ignore[disjoint-cast]


def describe_join_using() -> None:
    def it_renders_using_columns_for_join_kinds() -> None:
        query = vw.Query(
            vw.Select(vw.Column("id")),
            vw.From(
                vw.As(vw.Table("users"), "u"),
                vw.Join(
                    vw.As(vw.Table("orders"), "o"),
                    vw.Using(vw.Column("user_id"), vw.Column("tenant_id")),
                ),
                vw.LeftJoin(
                    vw.As(vw.Table("payments"), "p"),
                    vw.Using(vw.Column("payment_id")),
                ),
            ),
        )

        result = query.render()
        assert (
            result.query
            == "SELECT `id` FROM `users` AS `u` JOIN `orders` AS `o` USING (`user_id`, `tenant_id`) LEFT JOIN `payments` AS `p` USING (`payment_id`)"
        )

    def it_accepts_a_single_using_column_and_rejects_bad_conditions() -> None:
        result = vw.Query(
            vw.Select(vw.Column("id")),
            vw.From(vw.Table("users"), vw.Join(vw.Table("orders"), vw.Using(vw.Column("user_id")))),
        ).render()
        assert result.query == "SELECT `id` FROM `users` JOIN `orders` USING (`user_id`)"

        with pytest.raises(ValueError, match="both ON and USING"):
            vw.Join(
                vw.Table("orders"),
                vw.On(vw.Eq(vw.Column("a"), vw.Column("b"))),
                using=vw.Using(vw.Column("id")),
            )
        with pytest.raises(ValueError, match="at least one column"):
            vw.Using()
        with pytest.raises(ValueError, match="at least one column"):
            vw.Join(vw.Table("orders"), using=[])
        with pytest.raises(ValueError, match="does not accept a USING condition"):
            vw.Join(vw.Table("orders"), vw.Using(vw.Column("id")), kind="cross")
        with pytest.raises(TypeError, match="Column fragment"):
            vw.Using(cast("vw.Fragment", other.Column("id")))
        with pytest.raises(TypeError, match="Column fragment"):
            vw.Join(vw.Table("orders"), using=[cast("vw.Fragment", vw.Eq(vw.Column("a"), vw.Column("b")))])
        with pytest.raises(TypeError, match="Using"):
            vw.Using(cast("vw.Fragment", "id"))  # ty: ignore[disjoint-cast]

    def it_rejects_using_clauses_outside_joins() -> None:
        query = vw.Query(vw.Select(vw.Column("id")), vw.Using(vw.Column("id")))

        with pytest.raises(ValueError, match="inside a Join clause"):
            query.render()


def describe_natural_joins() -> None:
    def it_renders_natural_join_variants() -> None:
        query = vw.Query(
            vw.Select(vw.Column("id")),
            vw.From(
                vw.Table("users"),
                vw.NaturalJoin(vw.Table("orders")),
                vw.NaturalLeftJoin(vw.Table("payments")),
                vw.NaturalRightJoin(vw.Table("refunds")),
            ),
        )

        result = query.render()
        assert (
            result.query
            == "SELECT `id` FROM `users` NATURAL JOIN `orders` NATURAL LEFT JOIN `payments` NATURAL RIGHT JOIN `refunds`"
        )

    def it_supports_natural_join_through_generic_join_kind() -> None:
        result = vw.Query(
            vw.Select(vw.Column("id")),
            vw.From(vw.Table("users"), vw.Join(vw.Table("orders"), kind="natural left")),
        ).render()

        assert result.query == "SELECT `id` FROM `users` NATURAL LEFT JOIN `orders`"

    def it_rejects_conditions_and_unsupported_kinds_on_natural_joins() -> None:
        with pytest.raises(ValueError, match="does not accept an ON condition"):
            vw.Join(vw.Table("orders"), vw.Eq(vw.Column("a"), vw.Column("b")), kind="natural")
        with pytest.raises(ValueError, match="does not accept a USING condition"):
            vw.Join(vw.Table("orders"), vw.Using(vw.Column("id")), kind="natural")

    def it_rejects_natural_full_join_as_unsupported() -> None:
        with pytest.raises(ValueError, match="Unsupported Join kind"):
            vw.Join(vw.Table("orders"), kind="natural full")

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
