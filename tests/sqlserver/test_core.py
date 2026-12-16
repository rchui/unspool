"""BDD coverage for the sqlserver SQL fragment API."""

import vw.sqlserver as vw


def describe_core() -> None:
    def it_escapes_identifier_quotes() -> None:
        result = vw.Query(vw.Select(vw.Column("a]b"))).render()

        assert result.query == "SELECT [a]]b]"
        assert result.params == ()

    def it_allows_repeated_and_non_identifier_parameter_names() -> None:
        result = vw.Query(
            vw.Select(
                vw.Param("bad name", 1),
                vw.Param("same", 2),
                vw.Param("same", 3),
            ),
        ).render()

        assert result.query == "SELECT ?, ?, ?"
        assert result.params == (1, 2, 3)
