"""BDD coverage for the snowflake SQL fragment API."""

import pytest

import vw.snowflake as vw


def describe_core() -> None:
    def it_escapes_identifier_quotes() -> None:
        result = vw.Query(vw.Select(vw.Column('a"b'))).render()

        assert result.query == 'SELECT "a""b"'
        assert result.params == {}

    def it_rejects_invalid_parameter_names() -> None:
        query = vw.Query(vw.Select(vw.Param("bad name", 1)))

        with pytest.raises(ValueError, match="valid SQL parameter identifiers"):
            query.render()
