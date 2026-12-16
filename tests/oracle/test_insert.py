"""BDD coverage for the oracle INSERT statement."""

from typing import cast

import pytest

import vw.mysql as other
import vw.oracle as vw


def describe_insert() -> None:
    def it_composes_into_and_values_clauses() -> None:
        result = vw.Insert(
            vw.Into(
                vw.Table("users"),
                vw.Column("id"),
                vw.Column("email"),
            ),
            vw.Values((vw.Param("id", 1), vw.Param("email", "a@example.com"))),
        ).render()

        assert result.query == 'INSERT INTO "USERS" ("ID", "EMAIL") VALUES (:id, :email)'
        assert result.params == {"id": 1, "email": "a@example.com"}

    def it_accepts_into_column_keywords_and_no_column_list() -> None:
        collection = vw.Insert(
            vw.Into(vw.Table("users"), columns=[vw.Column("id"), vw.Column("email")]),
            vw.Values(vw.Param("id", 1), vw.Param("email", "a@example.com")),
        ).render()
        assert collection.query == 'INSERT INTO "USERS" ("ID", "EMAIL") VALUES (:id, :email)'

        no_columns = vw.Insert(
            vw.Into(vw.Table("users")),
            vw.Values(vw.Param("id", 1)),
        ).render()
        assert no_columns.query == 'INSERT INTO "USERS" VALUES (:id)'
        assert no_columns.params == {"id": 1}

        keyword_rows = vw.Insert(
            vw.Into(vw.Table("users")),
            vw.Values(rows=[(vw.Param("id", 1),)]),
        ).render()
        assert keyword_rows.query == 'INSERT INTO "USERS" VALUES (:id)'

    def it_renders_insert_select_from_select_clauses() -> None:
        result = vw.Insert(
            vw.Into(vw.Table("users"), vw.Column("id")),
            vw.Select(vw.Column("id")),
            vw.From(vw.Table("archive")),
        ).render()
        assert result.query == 'INSERT INTO "USERS" ("ID") SELECT "ID" FROM "ARCHIVE"'

        filtered = vw.Insert(
            vw.Into(vw.Table("users"), vw.Column("id")),
            vw.Select(vw.Column("id")),
            vw.From(vw.Table("archive")),
            vw.Where(vw.Eq(vw.Column("active"), vw.Param("active", True))),
        ).render()
        assert filtered.query == 'INSERT INTO "USERS" ("ID") SELECT "ID" FROM "ARCHIVE" WHERE "ACTIVE" = :active'
        assert filtered.params == {"active": True}

    def it_rejects_multiple_value_rows() -> None:
        with pytest.raises(ValueError, match="at most one row"):
            vw.Values((vw.Param("a", 1),), (vw.Param("b", 2),))

    def it_places_with_clauses_for_insert_select() -> None:
        cte_query = vw.Query(vw.Select(vw.Column("id")), vw.From(vw.Table("archive")))
        result = vw.Insert(
            vw.Into(vw.Table("users"), vw.Column("id")),
            vw.With(("ids", cte_query)),
            vw.Select(vw.Column("id")),
            vw.From(vw.Table("ids")),
        ).render()
        assert (
            result.query
            == 'INSERT INTO "USERS" ("ID") WITH "IDS" AS (SELECT "ID" FROM "ARCHIVE") SELECT "ID" FROM "IDS"'
        )

    def it_rejects_with_for_insert_values() -> None:
        cte_query = vw.Query(vw.Select(vw.Column("id")), vw.From(vw.Table("archive")))
        with pytest.raises(ValueError, match="With requires Select"):
            vw.Insert(
                vw.Into(vw.Table("users")),
                vw.With(("ids", cte_query)),
                vw.Values(vw.Param("id", 1)),
            ).render()

    def it_rejects_values_width_and_unknown_clause_combinations() -> None:
        with pytest.raises(ValueError, match="row width"):
            vw.Insert(
                vw.Into(vw.Table("users"), vw.Column("id"), vw.Column("email")),
                vw.Values(vw.Param("id", 1)),
            ).render()
        with pytest.raises(ValueError, match="cannot include other clauses"):
            vw.Insert(
                vw.Into(vw.Table("users")),
                vw.Values(vw.Param("id", 1)),
                vw.Distinct(),
            ).render()
        with pytest.raises(ValueError, match="cannot include other clauses"):
            vw.Insert(
                vw.Into(vw.Table("users")),
                vw.Values(vw.Param("id", 1)),
                vw.Table("x"),
            ).render()

    def it_validates_into_inputs() -> None:
        with pytest.raises(TypeError, match="Table fragment"):
            vw.Into(cast("vw.Fragment", vw.Column("id")))
        with pytest.raises(TypeError, match="Into column"):
            vw.Into(vw.Table("users"), cast("vw.Fragment", other.Column("id")))
        with pytest.raises(ValueError, match="unqualified"):
            vw.Into(vw.Table("users"), vw.Column("users.id"))
        with pytest.raises(TypeError, match="either positionally or by keyword"):
            vw.Into(vw.Table("users"), vw.Column("id"), columns=[vw.Column("email")])
        with pytest.raises(ValueError, match="aliasable"):
            vw.As(vw.Into(vw.Table("users")), "x")
        with pytest.raises(ValueError, match="table or alias"):
            vw.From(vw.Into(vw.Table("users")))

    def it_validates_insert_clause_composition() -> None:
        with pytest.raises(ValueError, match="exactly one Into"):
            vw.Insert(vw.Values(vw.Param("id", 1))).render()
        with pytest.raises(ValueError, match="at most one Into"):
            vw.Insert(
                vw.Into(vw.Table("users")),
                vw.Into(vw.Table("users")),
                vw.Values(vw.Param("id", 1)),
            ).render()
        with pytest.raises(ValueError, match="requires Values"):
            vw.Insert(vw.Into(vw.Table("users"))).render()
        with pytest.raises(ValueError, match="cannot combine Select"):
            vw.Insert(
                vw.Into(vw.Table("users")),
                vw.Select(vw.Column("id")),
                vw.Values(vw.Param("id", 1)),
            ).render()
        with pytest.raises(ValueError, match="cannot include other clauses"):
            vw.Insert(
                vw.Into(vw.Table("users")),
                vw.Values(vw.Param("id", 1)),
                vw.From(vw.Table("users")),
            ).render()
        with pytest.raises(ValueError, match="at most one Values"):
            vw.Insert(
                vw.Into(vw.Table("users")),
                vw.Values(vw.Param("id", 1)),
                vw.Values(vw.Param("id", 2)),
            ).render()
        with pytest.raises(TypeError, match="Insert clause"):
            vw.Insert(cast("vw.Fragment", other.Into(other.Table("users"))))
        with pytest.raises(TypeError, match="fragment"):
            vw.Query(cast("vw.Fragment", vw.Insert(vw.Into(vw.Table("users")))))
        with pytest.raises(ValueError, match="Insert statement"):
            vw.Query(vw.Select(vw.Column("id")), vw.Values(vw.Param("id", 1))).render()
        with pytest.raises(ValueError, match="Insert statement"):
            vw.Query(vw.Select(vw.Column("id")), vw.Into(vw.Table("users"))).render()
        with pytest.raises(ValueError, match="at least one row"):
            vw.Values()
        with pytest.raises(ValueError, match="same number"):
            vw.Values((vw.Param("a", 1),), (vw.Param("b", 2), vw.Param("c", 3)))
        with pytest.raises(TypeError, match="expression"):
            vw.Values((vw.Param("a", 1),), cast("vw.Expression", other.Param("b", 2)))
