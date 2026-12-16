"""BDD coverage for the oracle SQL fragment API."""

from typing import cast

import pytest

import vw.oracle as vw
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
                ),
            ),
        )

        result = query.render()
        assert result.query == (
            'SELECT "ID" FROM "USERS" WHERE "STATUS" <> :status AND "AGE" > :min_age AND "AGE" <= :max_age'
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
                ),
            ),
        )

        result = query.render()
        assert result.query == (
            'SELECT "ID" FROM "USERS" WHERE "ACTIVE" = :active AND ("SCORE" < :low OR ("SCORE" >= :min_score AND "SCORE" <= :max_score))'
        )
        assert result.params == {"active": True, "low": 10, "min_score": 20, "max_score": 30}

    def it_renders_not_conditions() -> None:
        simple = vw.Query(
            vw.Select(vw.Column("id")),
            vw.Where(vw.Not(vw.Eq(vw.Column("active"), vw.Param("active", True)))),
        ).render()
        assert simple.query == 'SELECT "ID" WHERE NOT "ACTIVE" = :active'
        assert simple.params == {"active": True}

        grouped = vw.Query(
            vw.Select(vw.Column("id")),
            vw.Where(
                vw.Not(
                    vw.Or(
                        vw.IsNull(vw.Column("email")),
                        vw.Eq(vw.Column("active"), vw.Param("active", False)),
                    ),
                ),
            ),
        ).render()
        assert grouped.query == ('SELECT "ID" WHERE NOT ("EMAIL" IS NULL OR "ACTIVE" = :active)')
        assert grouped.params == {"active": False}

    def it_renders_in_predicates() -> None:
        variadic = vw.Query(
            vw.Select(vw.Column("id")),
            vw.Where(
                vw.In(
                    vw.Column("id"),
                    vw.Param("id1", 1),
                    vw.Param("id2", 2),
                ),
            ),
        ).render()
        assert variadic.query == 'SELECT "ID" WHERE "ID" IN (:id1, :id2)'
        assert variadic.params == {"id1": 1, "id2": 2}

        sequence = vw.Query(
            vw.Select(vw.Column("id")),
            vw.Where(vw.In(vw.Column("id"), [vw.Param("id1", 1), vw.Param("id2", 2)])),
        ).render()
        assert sequence.query == 'SELECT "ID" WHERE "ID" IN (:id1, :id2)'

        keyword = vw.Query(
            vw.Select(vw.Column("id")),
            vw.Where(vw.In(vw.Column("id"), values=(vw.Param("id1", 1),))),
        ).render()
        assert keyword.query == 'SELECT "ID" WHERE "ID" IN (:id1)'

    def it_renders_is_null_predicates() -> None:
        result = vw.Query(
            vw.Select(vw.Column("id")),
            vw.From(vw.Table("users")),
            vw.Where(vw.IsNull(vw.Column("deleted_at"))),
        ).render()

        assert result.query == 'SELECT "ID" FROM "USERS" WHERE "DELETED_AT" IS NULL'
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
            vw.In(vw.Column("id"), cast("vw.Expression", {vw.Param("id", 1)}))
        with pytest.raises(TypeError, match="ordered"):
            vw.And(cast("vw.Expression", {vw.IsNull(vw.Column("deleted_at"))}))
        with pytest.raises(TypeError, match="In values must be"):
            vw.In(vw.Column("id"), values=cast("vw.Expression", "ab"))  # ty: ignore[disjoint-cast]
        with pytest.raises(TypeError, match="In values must be"):
            vw.In(vw.Column("id"), values=cast("vw.Expression", 5))  # ty: ignore[disjoint-cast]
        with pytest.raises(TypeError, match="And conditions must be"):
            vw.And(cast("vw.Expression", "ab"))  # ty: ignore[disjoint-cast]

    def it_rejects_foreign_fragments_in_expressions() -> None:
        with pytest.raises(TypeError):
            vw.Ne(vw.Column("id"), cast("vw.Expression", other.Param("id", 1)))
        with pytest.raises(TypeError):
            vw.Lt(vw.Column("id"), cast("vw.Expression", other.Param("id", 1)))
        with pytest.raises(TypeError):
            vw.Lte(vw.Column("id"), cast("vw.Expression", other.Param("id", 1)))
        with pytest.raises(TypeError):
            vw.Gt(vw.Column("id"), cast("vw.Expression", other.Param("id", 1)))
        with pytest.raises(TypeError):
            vw.Gte(vw.Column("id"), cast("vw.Expression", other.Param("id", 1)))
        with pytest.raises(TypeError):
            vw.And(cast("vw.Expression", other.Column("id")))
        with pytest.raises(TypeError):
            vw.Or(cast("vw.Expression", other.Column("id")))
        with pytest.raises(TypeError):
            vw.Not(cast("vw.Expression", other.Column("id")))
        with pytest.raises(TypeError):
            vw.In(cast("vw.Expression", other.Column("id")), vw.Param("id", 1))
        with pytest.raises(TypeError):
            vw.In(vw.Column("id"), cast("vw.Expression", other.Param("id", 1)))
        with pytest.raises(TypeError):
            vw.IsNull(cast("vw.Expression", other.Column("id")))

    def it_renders_like_and_is_not_null_predicates() -> None:
        result = vw.Query(
            vw.Select(vw.Column("id")),
            vw.From(vw.Table("users")),
            vw.Where(
                vw.And(
                    vw.Like(vw.Column("email"), vw.Param("pattern", "%@example.com")),
                    vw.IsNotNull(vw.Column("email")),
                ),
            ),
        ).render()

        assert result.query == 'SELECT "ID" FROM "USERS" WHERE "EMAIL" LIKE :pattern AND "EMAIL" IS NOT NULL'
        assert result.params == {"pattern": "%@example.com"}

        escaped = vw.Query(
            vw.Select(vw.Column("id")),
            vw.Where(
                vw.Like(
                    vw.Column("name"),
                    vw.Param("pattern", "a!_%"),
                    escape=vw.Param("escape", "!"),
                ),
            ),
        ).render()
        assert escaped.query == 'SELECT "ID" WHERE "NAME" LIKE :pattern ESCAPE :escape'
        assert escaped.params == {"pattern": "a!_%", "escape": "!"}

    def it_renders_between_predicates() -> None:
        result = vw.Query(
            vw.Select(vw.Column("id")),
            vw.From(vw.Table("users")),
            vw.Where(
                vw.Between(
                    vw.Column("age"),
                    vw.Param("min_age", 18),
                    vw.Param("max_age", 65),
                ),
            ),
        ).render()

        assert result.query == 'SELECT "ID" FROM "USERS" WHERE "AGE" BETWEEN :min_age AND :max_age'
        assert result.params == {"min_age": 18, "max_age": 65}

    def it_renders_arithmetic_with_precedence() -> None:
        result = vw.Query(
            vw.Select(
                vw.As(vw.Add(vw.Column("price"), vw.Multiply(vw.Column("qty"), vw.Param("discount", 2))), "total"),
                vw.As(vw.Multiply(vw.Add(vw.Column("a"), vw.Param("b", 1)), vw.Param("c_group", 2)), "grouped"),
                vw.As(vw.Subtract(vw.Column("a"), vw.Add(vw.Column("b"), vw.Param("c_diff", 1))), "difference"),
                vw.As(vw.Divide(vw.Column("a"), vw.Multiply(vw.Column("b"), vw.Param("c_quot", 2))), "quotient"),
                vw.As(vw.Modulo(vw.Column("a"), vw.Param("c_mod", 3)), "remainder"),
            ),
            vw.From(vw.Table("orders")),
            vw.Where(
                vw.Eq(
                    vw.Add(vw.Column("price"), vw.Column("tax")),
                    vw.Param("total", 10),
                ),
            ),
        ).render()

        assert (
            result.query
            == 'SELECT "PRICE" + "QTY" * :discount AS "TOTAL", ("A" + :b) * :c_group AS "GROUPED", "A" - ("B" + :c_diff) AS "DIFFERENCE", "A" / ("B" * :c_quot) AS "QUOTIENT", MOD("A", :c_mod) AS "REMAINDER" FROM "ORDERS" WHERE "PRICE" + "TAX" = :total'
        )
        assert result.params == {"discount": 2, "b": 1, "c_group": 2, "c_diff": 1, "c_quot": 2, "c_mod": 3, "total": 10}

        chained = vw.Query(
            vw.Select(vw.Subtract(vw.Subtract(vw.Column("a"), vw.Column("b")), vw.Column("c"))),
        ).render()
        assert chained.query == 'SELECT "A" - "B" - "C"'

        aliased = vw.Query(
            vw.Select(vw.Divide(vw.Multiply(vw.Column("a"), vw.Column("b")), vw.Column("c"))),
        ).render()
        assert aliased.query == 'SELECT "A" * "B" / "C"'

        grouped_right = vw.Query(
            vw.Select(
                vw.Add(vw.Column("a"), vw.Add(vw.Column("b"), vw.Column("c"))),
                vw.Multiply(vw.Column("a"), vw.Multiply(vw.Column("b"), vw.Column("c"))),
            ),
        ).render()
        assert grouped_right.query == 'SELECT "A" + ("B" + "C"), "A" * ("B" * "C")'

    def it_wraps_equal_precedence_predicates() -> None:
        result = vw.Query(
            vw.Select(vw.Column("id")),
            vw.Where(
                vw.And(
                    vw.IsNull(vw.Eq(vw.Column("a"), vw.Param("b", 1))),
                    vw.Eq(
                        vw.Between(
                            vw.Column("c"),
                            vw.Param("low", 2),
                            vw.Param("high", 3),
                        ),
                        vw.Param("z", 4),
                    ),
                ),
            ),
        ).render()

        assert result.query == 'SELECT "ID" WHERE ("A" = :b) IS NULL AND ("C" BETWEEN :low AND :high) = :z'
        assert result.params == {"b": 1, "low": 2, "high": 3, "z": 4}

    def it_renders_raw_sql_and_function_calls() -> None:
        result = vw.Query(
            vw.Select(
                vw.Raw("CURRENT_TIMESTAMP"),
                vw.As(
                    vw.Function("coalesce", vw.Column("nickname"), vw.Param("fallback", "anon")),
                    "name",
                ),
                vw.As(vw.Function("lower", vw.Column("email")), "email"),
                vw.As(vw.Function("now"), "called_at"),
            ),
        ).render()

        assert (
            result.query
            == 'SELECT CURRENT_TIMESTAMP, coalesce("NICKNAME", :fallback) AS "NAME", lower("EMAIL") AS "EMAIL", now() AS "CALLED_AT"'
        )
        assert result.params == {"fallback": "anon"}

        raw_arithmetic = vw.Query(
            vw.Select(vw.Multiply(vw.Raw("1 + 2"), vw.Param("x", 3))),
        ).render()
        assert raw_arithmetic.query == "SELECT (1 + 2) * :x"
        assert raw_arithmetic.params == {"x": 3}

    def it_validates_raw_and_function_fragments() -> None:
        with pytest.raises(ValueError, match="Raw sql must not be empty"):
            vw.Raw(" ")
        with pytest.raises(TypeError, match="Raw sql must be a string"):
            vw.Raw(cast("str", 1))  # ty: ignore[disjoint-cast]
        with pytest.raises(ValueError, match="valid SQL function identifier"):
            vw.Function("bad name")
        with pytest.raises(ValueError, match="valid SQL function identifier"):
            vw.Function("lower; DROP TABLE users")
        with pytest.raises(TypeError, match="Function name must be a string"):
            vw.Function(cast("str", 1))  # ty: ignore[disjoint-cast]

    def it_rejects_foreign_fragments_in_new_expressions() -> None:
        with pytest.raises(TypeError):
            vw.Like(vw.Column("email"), cast("vw.Expression", other.Param("pattern", "%")))
        with pytest.raises(TypeError):
            vw.Like(vw.Column("email"), vw.Param("pattern", "%"), escape=cast("vw.Expression", other.Raw("'!'")))
        with pytest.raises(TypeError):
            vw.Between(vw.Column("age"), vw.Param("low", 1), cast("vw.Expression", other.Param("high", 2)))
        with pytest.raises(TypeError):
            vw.IsNotNull(cast("vw.Expression", other.Column("email")))
        with pytest.raises(TypeError):
            vw.Add(vw.Column("a"), cast("vw.Expression", other.Param("b", 1)))
        with pytest.raises(TypeError):
            vw.Subtract(vw.Column("a"), cast("vw.Expression", other.Param("b", 1)))
        with pytest.raises(TypeError):
            vw.Multiply(vw.Column("a"), cast("vw.Expression", other.Param("b", 1)))
        with pytest.raises(TypeError):
            vw.Divide(vw.Column("a"), cast("vw.Expression", other.Param("b", 1)))
        with pytest.raises(TypeError):
            vw.Function("lower", cast("vw.Expression", other.Column("email")))

    def it_covers_additional_precedence_and_composition_cases() -> None:
        not_query = vw.Query(
            vw.Select(vw.Column("id")),
            vw.Where(
                vw.And(
                    vw.Not(vw.Like(vw.Column("name"), vw.Param("pattern", "a%"))),
                    vw.Not(
                        vw.Between(
                            vw.Column("age"),
                            vw.Param("lo", 1),
                            vw.Param("hi", 9),
                        ),
                    ),
                    vw.Not(
                        vw.In(
                            vw.Column("id"),
                            vw.Param("id1", 1),
                            vw.Param("id2", 2),
                        ),
                    ),
                    vw.Not(vw.IsNotNull(vw.Column("email"))),
                ),
            ),
        ).render()
        assert (
            not_query.query
            == 'SELECT "ID" WHERE NOT "NAME" LIKE :pattern AND NOT "AGE" BETWEEN :lo AND :hi AND NOT "ID" IN (:id1, :id2) AND NOT "EMAIL" IS NOT NULL'
        )
        assert not_query.params == {"pattern": "a%", "lo": 1, "hi": 9, "id1": 1, "id2": 2}

        raw_bool = vw.Query(
            vw.Select(vw.Column("id")),
            vw.Where(
                vw.And(
                    vw.Raw("x > 1"),
                    vw.Or(
                        vw.Raw("y < 2"),
                        vw.Eq(vw.Column("z"), vw.Param("z", 3)),
                    ),
                ),
            ),
        ).render()
        assert raw_bool.query == 'SELECT "ID" WHERE (x > 1) AND ((y < 2) OR "Z" = :z)'
        assert raw_bool.params == {"z": 3}

        arithmetic_bool = vw.Query(
            vw.Select(vw.Column("id")),
            vw.Where(
                vw.And(
                    vw.Gt(
                        vw.Add(vw.Column("price"), vw.Column("tax")),
                        vw.Param("total", 10),
                    ),
                    vw.Or(
                        vw.Lt(
                            vw.Multiply(vw.Column("qty"), vw.Param("rate", 2)),
                            vw.Param("threshold", 5),
                        ),
                        vw.IsNull(vw.Column("discount")),
                    ),
                ),
            ),
        ).render()
        assert (
            arithmetic_bool.query
            == 'SELECT "ID" WHERE "PRICE" + "TAX" > :total AND ("QTY" * :rate < :threshold OR "DISCOUNT" IS NULL)'
        )
        assert arithmetic_bool.params == {"total": 10, "rate": 2, "threshold": 5}

        function_iter = vw.Query(
            vw.Select(
                vw.As(
                    vw.Function(
                        "coalesce",
                        [vw.Column("nickname"), vw.Param("fallback", "anon")],
                    ),
                    "name",
                ),
            ),
        ).render()
        assert function_iter.query == 'SELECT coalesce("NICKNAME", :fallback) AS "NAME"'
        assert function_iter.params == {"fallback": "anon"}

        function_name = vw.Query(vw.Select(vw.Function("my$func#1", vw.Column("x")))).render()
        assert function_name.query == 'SELECT my$func#1("X")'

    def it_rejects_clause_fragments_in_expressions() -> None:
        with pytest.raises(TypeError):
            vw.Add(cast("vw.Expression", vw.As(vw.Column("a"), "x")), vw.Column("b"))
        with pytest.raises(TypeError):
            vw.Function("lower", cast("vw.Expression", vw.Select(vw.Column("a"))))
        with pytest.raises(TypeError):
            vw.Like(vw.Column("email"), cast("vw.Expression", vw.From(vw.Table("users"))))
        with pytest.raises(TypeError):
            vw.And(cast("vw.Expression", vw.Where(vw.Eq(vw.Column("a"), vw.Param("x", 1)))))

    def it_renders_nested_modulo_function() -> None:
        result = vw.Query(
            vw.Select(
                vw.Add(
                    vw.Modulo(vw.Column("a"), vw.Param("m", 3)),
                    vw.Column("b"),
                ),
                vw.Multiply(
                    vw.Modulo(vw.Column("a"), vw.Param("m2", 4)),
                    vw.Column("b"),
                ),
            ),
        ).render()
        assert result.query == 'SELECT MOD("A", :m) + "B", MOD("A", :m2) * "B"'
        assert result.params == {"m": 3, "m2": 4}
