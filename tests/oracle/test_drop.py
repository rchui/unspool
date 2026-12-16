"""BDD coverage for the oracle DROP TABLE statement."""

from typing import cast

import pytest

import vw.oracle as vw
import vw.postgres as other


def describe_drop() -> None:
    def it_drops_a_table() -> None:
        result = vw.Drop(vw.Table("users")).render()
        assert result.query == 'DROP TABLE "USERS"'
        assert result.params == {}

    def it_renders_with_the_render_helper_and_explicit_paramstyles() -> None:
        statement = vw.Drop(vw.Table("users"))

        named = statement.render(paramstyle=vw.ParamStyle.NAMED)
        assert named.query == 'DROP TABLE "USERS"'
        assert named.params == {}

        positional = statement.render(paramstyle=vw.ParamStyle.QMARK)
        assert positional.query == 'DROP TABLE "USERS"'
        assert positional.params == ()

        via_render = vw.render(statement)
        assert via_render.query == 'DROP TABLE "USERS"'
        assert via_render.params == {}

        via_named = vw.render(statement, paramstyle=vw.ParamStyle.NAMED)
        assert via_named.query == 'DROP TABLE "USERS"'
        assert via_named.params == {}

    def it_rejects_if_exists_when_unsupported() -> None:
        with pytest.raises(ValueError, match="Oracle does not support IfExists clauses in Drop statements"):
            vw.Drop(vw.IfExists(), vw.Table("users")).render()

    def it_rejects_cascade_and_restrict_when_unsupported() -> None:
        with pytest.raises(ValueError, match="Oracle does not support Cascade clauses in Drop statements"):
            vw.Drop(vw.Cascade(), vw.Table("users")).render()
        with pytest.raises(ValueError, match="Oracle does not support Restrict clauses in Drop statements"):
            vw.Drop(vw.Restrict(), vw.Table("users")).render()

    def it_validates_drop_inputs_and_clause_composition() -> None:
        with pytest.raises(ValueError, match="requires exactly one Table"):
            vw.Drop().render()
        with pytest.raises(ValueError, match="at most one Table"):
            vw.Drop(vw.Table("a"), vw.Table("b")).render()
        with pytest.raises(ValueError, match="does not support Where"):
            vw.Drop(
                vw.Table("users"),
                vw.Where(vw.Eq(vw.Column("id"), vw.Param("id", 1))),
            ).render()
        with pytest.raises(TypeError, match="Drop clause"):
            vw.Drop(cast("vw.Fragment", other.Table("users")))
        with pytest.raises(TypeError, match="fragment"):
            vw.Query(cast("vw.Fragment", vw.Drop(vw.Table("users"))))
        with pytest.raises(ValueError, match="Drop clauses must be used with a Drop statement"):
            vw.Query(vw.Select(vw.Column("id")), vw.IfExists()).render()
