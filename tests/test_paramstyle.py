"""Coverage for shared parameter styles and cross-dialect parity."""

from typing import Any

import pytest

import vw.clickhouse
import vw.duckdb
import vw.mysql
import vw.oracle
import vw.postgres
import vw.snowflake
import vw.sqlite
import vw.sqlserver
from vw import ParamStyle

_DIALECTS: tuple[tuple[Any, ParamStyle, str, str, str], ...] = (
    (
        vw.postgres,
        ParamStyle.PYFORMAT,
        "SELECT %(id)s",
        'INSERT INTO "t" VALUES (?)',
        'UPDATE "t" SET "v" = :v WHERE "id" = :id',
    ),
    (
        vw.mysql,
        ParamStyle.PYFORMAT,
        "SELECT %(id)s",
        "INSERT INTO `t` VALUES (?)",
        "UPDATE `t` SET `v` = :v WHERE `id` = :id",
    ),
    (
        vw.duckdb,
        ParamStyle.DOLLAR_NAMED,
        "SELECT $id",
        'INSERT INTO "t" VALUES (?)',
        'UPDATE "t" SET "v" = :v WHERE "id" = :id',
    ),
    (
        vw.snowflake,
        ParamStyle.PYFORMAT,
        "SELECT %(id)s",
        'INSERT INTO "t" VALUES (?)',
        'UPDATE "t" SET "v" = :v WHERE "id" = :id',
    ),
    (
        vw.sqlite,
        ParamStyle.QMARK,
        "SELECT ?",
        'INSERT INTO "t" VALUES (?)',
        'UPDATE "t" SET "v" = :v WHERE "id" = :id',
    ),
    (
        vw.sqlserver,
        ParamStyle.QMARK,
        "SELECT ?",
        "INSERT INTO [t] VALUES (?)",
        "UPDATE [t] SET [v] = :v WHERE [id] = :id",
    ),
    (
        vw.oracle,
        ParamStyle.NAMED,
        "SELECT :id",
        'INSERT INTO "T" VALUES (?)',
        'UPDATE "T" SET "V" = :v WHERE "ID" = :id',
    ),
    (
        vw.clickhouse,
        ParamStyle.PYFORMAT,
        "SELECT %(id)s",
        "INSERT INTO `t` VALUES (?)",
        "ALTER TABLE `t` UPDATE `v` = :v WHERE `id` = :id",
    ),
)

_STYLE_EXPECTED = (
    (ParamStyle.QMARK, "SELECT ?, ?", (1, 2)),
    (ParamStyle.NUMERIC, "SELECT :1, :2", (1, 2)),
    (ParamStyle.NAMED, "SELECT :first, :second", {"first": 1, "second": 2}),
    (ParamStyle.FORMAT, "SELECT %s, %s", (1, 2)),
    (ParamStyle.PYFORMAT, "SELECT %(first)s, %(second)s", {"first": 1, "second": 2}),
    (ParamStyle.DOLLAR_NUMERIC, "SELECT $1, $2", (1, 2)),
    (ParamStyle.DOLLAR_NAMED, "SELECT $first, $second", {"first": 1, "second": 2}),
)


def describe_paramstyle() -> None:
    def it_uses_standard_names_as_string_values() -> None:
        assert ParamStyle.NAMED.value == "named"
        assert ParamStyle.NAMED == "named"
        assert str(ParamStyle.NAMED) == "named"

    def it_rejects_unknown_styles() -> None:
        with pytest.raises(ValueError, match="is not a valid ParamStyle"):
            ParamStyle("bogus")


def describe_cross_dialect_parameter_style_parity() -> None:
    def it_preserves_each_dialect_default_parameter_style() -> None:
        positional = {ParamStyle.QMARK, ParamStyle.NUMERIC, ParamStyle.FORMAT, ParamStyle.DOLLAR_NUMERIC}
        for module, default_style, default_sql, _insert_sql, _update_sql in _DIALECTS:
            query = module.Query(module.Select(module.Param("id", 1)))
            expected_params: object = (1,) if default_style in positional else {"id": 1}

            rendered = query.render()
            assert rendered.query == default_sql
            assert rendered.params == expected_params

            via_function = module.render(query)
            assert via_function.query == default_sql
            assert via_function.params == expected_params

    def it_renders_every_parameter_style_for_every_dialect() -> None:
        for module, *_ in _DIALECTS:
            query = module.Query(module.Select(module.Param("first", 1), module.Param("second", 2)))

            for style, sql, params in _STYLE_EXPECTED:
                rendered = module.render(query, paramstyle=style)
                assert rendered.query == sql
                assert rendered.params == params

    def it_renders_insert_and_update_with_explicit_styles() -> None:
        for module, _default_style, _default_sql, insert_sql, update_sql in _DIALECTS:
            insert = module.Insert(
                module.Into(module.Table("t")),
                module.Values((module.Param("id", 1),)),
            )
            inserted = insert.render(paramstyle=ParamStyle.QMARK)
            assert inserted.query == insert_sql
            assert inserted.params == (1,)

            if module is vw.clickhouse:
                update = module.Alter(
                    module.Table("t"),
                    module.Update(module.Column("v"), module.Param("v", 1)),
                    module.Where(module.Eq(module.Column("id"), module.Param("id", 2))),
                )
            else:
                update = module.Update(
                    module.Table("t"),
                    module.Set(module.Column("v"), module.Param("v", 1)),
                    module.Where(module.Eq(module.Column("id"), module.Param("id", 2))),
                )
            updated = update.render(paramstyle=ParamStyle.NAMED)
            assert updated.query == update_sql
            assert updated.params == {"v": 1, "id": 2}

    def it_renders_delete_with_explicit_styles() -> None:
        expected_delete_sql = {
            vw.postgres: 'DELETE FROM "t" WHERE "id" = :id',
            vw.mysql: "DELETE FROM `t` WHERE `id` = :id",
            vw.duckdb: 'DELETE FROM "t" WHERE "id" = :id',
            vw.snowflake: 'DELETE FROM "t" WHERE "id" = :id',
            vw.sqlite: 'DELETE FROM "t" WHERE "id" = :id',
            vw.sqlserver: "DELETE FROM [t] WHERE [id] = :id",
            vw.oracle: 'DELETE FROM "T" WHERE "ID" = :id',
            vw.clickhouse: "ALTER TABLE `t` DELETE WHERE `id` = :id",
        }
        for module, *_ in _DIALECTS:
            if module is vw.clickhouse:
                delete = module.Alter(
                    module.Table("t"),
                    module.Delete(),
                    module.Where(module.Eq(module.Column("id"), module.Param("id", 2))),
                )
            else:
                delete = module.Delete(
                    module.Table("t"),
                    module.Where(module.Eq(module.Column("id"), module.Param("id", 2))),
                )
            deleted = delete.render(paramstyle=ParamStyle.NAMED)
            assert deleted.query == expected_delete_sql[module]
            assert deleted.params == {"id": 2}

    def it_allows_repeated_and_non_identifier_names_in_positional_styles() -> None:
        expected_sql = {
            ParamStyle.QMARK: "SELECT ?, ?, ?",
            ParamStyle.NUMERIC: "SELECT :1, :2, :3",
            ParamStyle.FORMAT: "SELECT %s, %s, %s",
            ParamStyle.DOLLAR_NUMERIC: "SELECT $1, $2, $3",
        }
        for module, *_ in _DIALECTS:
            query = module.Query(
                module.Select(
                    module.Param("bad name", 1),
                    module.Param("same", 2),
                    module.Param("same", 3),
                ),
            )

            for style, sql in expected_sql.items():
                rendered = query.render(paramstyle=style)
                assert rendered.query == sql
                assert rendered.params == (1, 2, 3)

    def it_rejects_duplicate_names_in_named_styles() -> None:
        for module, *_ in _DIALECTS:
            query = module.Query(module.Select(module.Param("same", 1), module.Param("same", 2)))

            for style in (ParamStyle.NAMED, ParamStyle.PYFORMAT, ParamStyle.DOLLAR_NAMED):
                with pytest.raises(ValueError, match="Duplicate parameter name"):
                    query.render(paramstyle=style)

    def it_rejects_unknown_parameter_styles() -> None:
        for module, *_ in _DIALECTS:
            query = module.Query(module.Select(module.Param("id", 1)))

            with pytest.raises(ValueError, match="is not a valid ParamStyle"):
                query.render(paramstyle="bogus")

    def it_rejects_non_statement_values() -> None:
        for module, *_ in _DIALECTS:
            with pytest.raises(TypeError, match="render requires"):
                module.render(module.Select(module.Column("id")))
