"""BDD coverage for the oracle SQL fragment API."""

from typing import cast

import pytest

import vw.oracle as vw


def describe_core() -> None:
    def it_escapes_identifier_quotes() -> None:
        result = vw.Query(vw.Select(vw.Column('a"b'))).render()

        assert result.query == 'SELECT "A""B"'
        assert result.params == {}

    def it_normalizes_identifiers_to_uppercase() -> None:
        result = vw.Query(
            vw.Select(vw.Column("id")),
            vw.From(vw.Table("app.users")),
        ).render()

        assert result.query == 'SELECT "ID" FROM "APP"."USERS"'
        assert result.params == {}

    def it_preserves_identifier_case_when_requested() -> None:
        result = vw.Query(
            vw.Select(vw.Column("id", preserve_case=True)),
            vw.From(vw.Table("app.users", preserve_case=True)),
        ).render()

        assert result.query == 'SELECT "id" FROM "app"."users"'
        assert result.params == {}

    def it_rejects_case_insensitive_duplicate_parameter_names() -> None:
        query = vw.Query(vw.Select(vw.Param("x", 1), vw.Param("X", 2)))

        with pytest.raises(ValueError, match="Duplicate parameter name"):
            query.render()

    def it_validates_preserve_case_flags() -> None:
        with pytest.raises(TypeError, match="preserve_case must be a bool"):
            vw.Column("id", preserve_case=cast("bool", "yes"))  # ty: ignore[disjoint-cast]
        with pytest.raises(TypeError, match="preserve_case must be a bool"):
            vw.Table("users", preserve_case=cast("bool", 1))  # ty: ignore[disjoint-cast]

    def it_rejects_invalid_parameter_names() -> None:
        query = vw.Query(vw.Select(vw.Param("bad name", 1)))

        with pytest.raises(ValueError, match="valid SQL parameter identifiers"):
            query.render()


def describe_parameter_styles() -> None:
    def it_rejects_case_insensitive_duplicate_names_for_explicit_named_styles() -> None:
        query = vw.Query(vw.Select(vw.Param("x", 1), vw.Param("X", 2)))
        for style in (vw.ParamStyle.NAMED, vw.ParamStyle.PYFORMAT, vw.ParamStyle.DOLLAR_NAMED):
            with pytest.raises(ValueError, match="Duplicate parameter name"):
                query.render(paramstyle=style)
