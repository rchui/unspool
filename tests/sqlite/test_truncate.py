"""BDD coverage for the sqlite TRUNCATE TABLE statement."""

from typing import cast

import pytest

import vw.postgres as other
import vw.sqlite as vw


def describe_truncate() -> None:
    def it_rejects_truncate_when_unsupported() -> None:
        with pytest.raises(ValueError, match="SQLite does not support Truncate statements"):
            vw.Truncate(vw.Table("users")).render()

    def it_rejects_truncate_through_the_render_helper_when_unsupported() -> None:
        with pytest.raises(ValueError, match="SQLite does not support Truncate statements"):
            vw.render(vw.Truncate(vw.Table("users")))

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
