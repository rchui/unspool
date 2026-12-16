"""BDD coverage for the clickhouse CREATE statement."""

from typing import cast

import pytest

import vw.clickhouse as vw
import vw.postgres as other


def describe_create() -> None:
    def it_creates_a_table_with_table_columns_and_constraints() -> None:
        result = vw.Create(
            vw.Table("users"),
            vw.TableColumn("id", vw.DataType.UINT64, vw.NotNull()),
            vw.TableColumn("email", vw.DataType.STRING, vw.Default(vw.Raw("''"))),
            vw.Engine("MergeTree"),
        ).render()
        assert (
            result.query
            == "CREATE TABLE `users` (`id` UInt64 NOT NULL, `email` String DEFAULT '') ENGINE = MergeTree()"
        )
        assert result.params == {}

        reordered = vw.Create(
            vw.Table("users"), vw.TableColumn("id", vw.DataType.UINT64), vw.Engine("MergeTree")
        ).render()
        assert reordered.query == "CREATE TABLE `users` (`id` UInt64) ENGINE = MergeTree()"

    def it_renders_parameterized_types() -> None:
        result = vw.Create(
            vw.Table("items"),
            vw.TableColumn("amount", vw.DataType.DECIMAL(10, 2)),
            vw.Engine("MergeTree"),
        ).render()
        assert result.query == "CREATE TABLE `items` (`amount` Decimal(10, 2)) ENGINE = MergeTree()"

    def it_supports_if_not_exists_when_available() -> None:
        result = vw.Create(
            vw.IfNotExists(),
            vw.TableColumn("id", vw.DataType.UINT64),
            vw.Engine("MergeTree"),
            vw.Table("users"),
        ).render()
        assert result.query == "CREATE TABLE IF NOT EXISTS `users` (`id` UInt64) ENGINE = MergeTree()"
        assert result.params == {}
        with pytest.raises(ValueError, match="at most one IfNotExists"):
            vw.Create(
                vw.Table("users"),
                vw.TableColumn("id", vw.DataType.UINT64),
                vw.IfNotExists(),
                vw.IfNotExists(),
            ).render()

    def it_requires_an_engine_and_validates_engine_syntax() -> None:
        column = vw.TableColumn("id", vw.DataType.UINT64)
        with pytest.raises(ValueError, match="requires exactly one Engine"):
            vw.Create(vw.Table("users"), column).render()
        with pytest.raises(ValueError, match="at most one Engine"):
            vw.Create(
                vw.Table("users"),
                column,
                vw.Engine("MergeTree"),
                vw.Engine("MergeTree"),
            ).render()
        result = vw.Create(
            vw.Table("events"),
            column,
            vw.Engine("ReplacingMergeTree", vw.Column("version")),
        ).render()
        assert result.query == "CREATE TABLE `events` (`id` UInt64) ENGINE = ReplacingMergeTree(`version`)"
        assert result.params == {}
        with pytest.raises(ValueError, match="function identifier"):
            vw.Engine("Bad Name")
        with pytest.raises(TypeError, match="must be a string"):
            vw.Engine(cast("str", 1))  # ty: ignore[disjoint-cast]
        with pytest.raises(TypeError, match="Engine argument"):
            vw.Engine("MergeTree", cast("vw.Fragment", other.Column("id")))
        with pytest.raises(TypeError, match="Engine argument"):
            vw.Engine("MergeTree", vw.Param("x", 1))
        with pytest.raises(ValueError, match="aliasable"):
            vw.As(vw.Engine("MergeTree"), "x")

    def it_validates_create_inputs_and_clause_composition() -> None:
        columns = vw.TableColumn("id", vw.DataType.UINT64)
        with pytest.raises(ValueError, match="requires exactly one Table"):
            vw.Create(columns).render()
        with pytest.raises(ValueError, match="at most one Table"):
            vw.Create(vw.Table("a"), vw.Table("b"), columns).render()
        with pytest.raises(ValueError, match="requires at least one TableColumn"):
            vw.Create(vw.Table("users")).render()
        with pytest.raises(ValueError, match="Duplicate Create column"):
            vw.Create(vw.Table("users"), columns, columns).render()
        with pytest.raises(ValueError, match="does not support Where"):
            vw.Create(
                vw.Table("users"),
                columns,
                vw.Where(vw.Eq(vw.Column("id"), vw.Param("id", 1))),
            ).render()
        with pytest.raises(TypeError, match="TableColumn name must be a string"):
            vw.TableColumn(cast("str", 1), vw.DataType.UINT64)  # ty: ignore[disjoint-cast]
        with pytest.raises(ValueError, match="TableColumn name must not be empty"):
            vw.TableColumn("", vw.DataType.UINT64)
        with pytest.raises(ValueError, match="TableColumn name must be unqualified"):
            vw.TableColumn("users.id", vw.DataType.UINT64)
        with pytest.raises(TypeError, match=r"TableColumn type must be a .* DataType or TypeSpec"):
            vw.TableColumn("id", cast("vw.DataType", "INTEGER"))  # ty: ignore[disjoint-cast]
        with pytest.raises(TypeError, match=r"TableColumn type must be a .* DataType or TypeSpec"):
            vw.TableColumn("id", other.DataType.INTEGER)  # ty: ignore[invalid-argument-type]
        with pytest.raises(ValueError, match="DataType modifiers must not be empty"):
            vw.DataType.DECIMAL()
        with pytest.raises(TypeError, match="TypeSpec modifiers must be integers"):
            vw.DataType.DECIMAL(cast("int", "10"))  # ty: ignore[disjoint-cast]
        with pytest.raises(TypeError, match="TypeSpec modifiers must be integers"):
            vw.DataType.DECIMAL(True)
        with pytest.raises(ValueError, match="TypeSpec modifiers must be non-negative"):
            vw.DataType.DECIMAL(-1)
        with pytest.raises(TypeError, match="TableColumn constraint"):
            vw.TableColumn(
                "id",
                vw.DataType.UINT64,
                vw.Where(vw.Eq(vw.Column("a"), vw.Column("b"))),
            )
        with pytest.raises(ValueError, match="at most one NotNull"):
            vw.TableColumn("id", vw.DataType.UINT64, vw.NotNull(), vw.NotNull())
        with pytest.raises(TypeError, match=r"Raw fragment for"):
            vw.Default(cast("vw.Raw", vw.Param("active", True)))
        with pytest.raises(TypeError, match="Raw fragment"):
            vw.Default(cast("vw.Raw", other.Raw("1")))
        with pytest.raises(TypeError, match="ClickHouse NotNull or Default"):
            vw.TableColumn("id", vw.DataType.UINT64, vw.PrimaryKey())
        with pytest.raises(TypeError, match="ClickHouse NotNull or Default"):
            vw.TableColumn("id", vw.DataType.UINT64, vw.Unique())
        with pytest.raises(TypeError, match="Create clause"):
            vw.Create(cast("vw.Fragment", other.Column("id")))
        with pytest.raises(TypeError, match="fragment"):
            vw.Query(cast("vw.Fragment", vw.Create(vw.Table("users"), columns)))
        with pytest.raises(ValueError, match="Create clauses must be used with a Create statement"):
            vw.Query(vw.Select(vw.Column("id")), columns).render()
        with pytest.raises(ValueError, match="table or alias"):
            vw.From(columns)
