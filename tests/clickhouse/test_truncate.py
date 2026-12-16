"""BDD coverage for the clickhouse TRUNCATE TABLE statement."""

from typing import cast

import pytest

import vw.clickhouse as vw
import vw.postgres as other


def describe_truncate() -> None:
    def it_truncates_a_table() -> None:
        result = vw.Truncate(vw.Table("users")).render()
        assert result.query == "TRUNCATE TABLE `users`"
        assert result.params == {}

    def it_renders_with_the_render_helper_and_explicit_paramstyles() -> None:
        statement = vw.Truncate(vw.Table("users"))

        named = statement.render(paramstyle=vw.ParamStyle.NAMED)
        assert named.query == "TRUNCATE TABLE `users`"
        assert named.params == {}

        positional = statement.render(paramstyle=vw.ParamStyle.QMARK)
        assert positional.query == "TRUNCATE TABLE `users`"
        assert positional.params == ()

        via_render = vw.render(statement)
        assert via_render.query == "TRUNCATE TABLE `users`"
        assert via_render.params == {}

        via_named = vw.render(statement, paramstyle=vw.ParamStyle.NAMED)
        assert via_named.query == "TRUNCATE TABLE `users`"
        assert via_named.params == {}

    def it_validates_truncate_inputs_and_clause_composition() -> None:
        with pytest.raises(ValueError, match="requires exactly one Table"):
            vw.Truncate().render()
        with pytest.raises(ValueError, match="at most one Table"):
            vw.Truncate(vw.Table("a"), vw.Table("b")).render()
        with pytest.raises(ValueError, match="does not support Where"):
            vw.Truncate(
                vw.Table("users"),
                vw.Where(vw.Eq(vw.Column("id"), vw.Param("id", 1))),
            ).render()
        with pytest.raises(TypeError, match="Truncate clause"):
            vw.Truncate(cast("vw.Fragment", other.Table("users")))
        with pytest.raises(TypeError, match="fragment"):
            vw.Query(cast("vw.Fragment", vw.Truncate(vw.Table("users"))))
