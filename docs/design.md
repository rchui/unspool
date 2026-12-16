# Design goals

## What vw is for

`vw` should make it straightforward to construct SQL programmatically without
building SQL through string concatenation. Code should compose typed fragments
into larger fragments and complete statements, with parameter values kept
separate from SQL text.

The API should stay close to SQL. A developer should be able to recognize the
statement and its clauses from the Python structure, and should retain
low-level control over the SQL being produced. The library is not intended to
hide SQL behind a high-level ORM or infer a query from application objects.

## Dialect-specific syntax trees

Each dialect should have its own component API, such as `vw.postgres` or
`vw.duckdb`. A component represents syntax for that dialect and renders
directly to that dialect's SQL. The implementation should not translate every
dialect through a shared, normalized query representation.

This keeps dialect-specific capabilities visible, avoids losing syntax during
translation, and lets users rely on database-specific features when needed.
Dialects tailor their public fragment names to their own syntax instead of
forcing one spelling across dialects: Oracle exposes `FetchFirst` and `Minus`,
SQL Server exposes `FetchNext`, and ClickHouse exposes `Alter` mutations.
Shared code is appropriate for mechanics that truly match across dialects;
syntax nodes should remain dialect-specific when their meaning or rendering
differs. Shared internals live under `vw/internal/` and are limited to
dialect-agnostic argument normalization, validation, and rendering mechanics;
clause/statement planning and rendering stay in each `vw/<dialect>/` package.
Static typing should make it difficult to combine components from different
dialects accidentally.

## Composition model

Expressions, clauses, and statements are fragments that can be assembled into
larger constructs. Construction should not depend on concatenating SQL strings.
For a complete statement, clause placement in Python should not dictate SQL
clause order; the statement root emits clauses in the order required by its
dialect. Repeated or incompatible clauses should eventually produce clear
errors rather than silently generating malformed SQL.

Fragments should support conditional assembly. For example, application code
can build a list of predicates based on available filters, then include those
predicates in a `Where` component. Parameters remain bound values, not quoted
strings inserted into SQL.

## Dialects and statement families

The implementation is intentionally small across eight dialects: PostgreSQL,
MySQL, DuckDB, Snowflake, SQLite, SQL Server, Oracle, and ClickHouse each
provide `SELECT`, `FROM`, and `WHERE`, a few expression nodes, identifier
quoting, and parameters. It is a starting point for the component model, not a
claim that these are the only required constructs.

Identifier quoting and default parameter forms:

| Dialect | Identifier quotes | Default parameter style |
| --- | --- | --- |
| PostgreSQL | `"name"` | `%(name)s` (`PYFORMAT`) |
| MySQL | `` `name` `` | `%(name)s` (`PYFORMAT`) |
| DuckDB | `"name"` | `$name` (`DOLLAR_NAMED`) |
| Snowflake | `"name"` | `%(name)s` (`PYFORMAT`) |
| SQLite | `"name"` | `?` (`QMARK`) |
| SQL Server | `[name]` | `?` (`QMARK`) |
| Oracle | `"name"` | `:name` (`NAMED`) |
| ClickHouse | `` `name` `` | `%(name)s` (`PYFORMAT`) |

Parameter syntax is a rendering choice, not fixed by the SQL dialect, because
one dialect may be used with multiple drivers. Each statement accepts a shared
`vw.ParamStyle` at render time and every dialect supports the full set:
`QMARK` (`?`), `NUMERIC` (`:1`), `NAMED` (`:name`), `FORMAT` (`%s`),
`PYFORMAT` (`%(name)s`), `DOLLAR_NUMERIC` (`$1`), and `DOLLAR_NAMED` (`$name`).
Named styles return a `params` dict and reject duplicate parameter names;
Oracle checks names case-insensitively. Positional styles return a `params`
tuple in render order, and parameter names there are labels only and may be
repeated or non-identifiers. Dialect rendering and parameter binding stay
separated: fragments own dialect SQL and identifier quoting, while the render
context owns placeholder formatting and parameter collection.

Oracle stores unquoted identifiers in uppercase, so `Column`, `Table`, and `As`
normalize names to uppercase before quoting unless `preserve_case=True` is
passed; Oracle bind names are validated case-insensitively.

MySQL and ClickHouse `%(name)s` placeholders follow driver-side interpolation
rather than server-side prepared binds, so those drivers substitute values into
the query text. ClickHouse's `{name:Type}` server-side parameter form is a
separate mode and is not mixed with `%(name)s`.

Pagination also follows each dialect: MySQL and SQLite require a `Limit` with
`Offset`, while ClickHouse also accepts a standalone `Offset` (which should be
paired with `OrderBy` when a deterministic row order matters); SQL Server
provides `Offset` and `FetchNext` and requires `OrderBy` for
`OFFSET ... ROWS FETCH NEXT ... ROWS ONLY`; Oracle provides `Offset` and
`FetchFirst` for `OFFSET ... ROWS` and `FETCH FIRST ... ROWS ONLY`.
SQL Server's `OFFSET`/`FETCH` requires SQL Server 2012+, Oracle pagination
requires Oracle 12.1+, and SQLite `RightJoin`/`FullJoin` require SQLite >= 3.39.

The driver-facing syntax is documented by the [PostgreSQL/DB-API adapter
docs](https://www.psycopg.org/psycopg3/docs/basic/params.html), [MySQL
Connector/Python](https://dev.mysql.com/doc/connector-python/en/connector-python-api-mysqlcursor-execute.html),
[DuckDB](https://duckdb.org/docs/current/clients/python/execute_sql),
[Snowflake](https://docs.snowflake.com/en/developer-guide/python-connector/python-connector-example),
[SQLite](https://docs.python.org/3/library/sqlite3.html),
[SQL Server](https://learn.microsoft.com/en-us/sql/connect/python/pyodbc/python-sql-driver-pyodbc),
[Oracle](https://python-oracledb.readthedocs.io/en/latest/user_guide/bind.html), and
[ClickHouse](https://clickhouse-driver.readthedocs.io/en/latest/quickstart.html#parameters-binding).

The same model covers `INSERT`, `UPDATE`, `DELETE`, `CREATE TABLE`,
`DROP TABLE`, and `TRUNCATE TABLE` (including ClickHouse `Alter`
Update/Delete mutations), using components that correspond to their dialect
syntax, and should grow to cover other SQL statement families and DDL forms.
Each dialect exports its own `DataType` enum
of native SQL type names (with `TypeSpec` for numeric modifiers and supported
array forms), used by `TableColumn` and `Cast`. `Create` targets a `Table` and composes `TableColumn`
definitions with constraints and optional `IfNotExists`, gated per dialect;
ClickHouse requires its `Engine` clause and rejects inline primary-key/unique
constraints. `Drop` targets a `Table` and composes optional `IfExists`,
`Cascade`, and `Restrict` clauses gated per dialect, while `Truncate` targets a
single `Table` and is rejected on SQLite. `DELETE` targets, aliases, extra
`Using`/`From` sources, and `Returning` availability follow each dialect's
syntax and capability gates.
Dialects can add or omit constructs according to their SQL support. The core
package has no database driver dependencies; applications
choose and install their own drivers, and the public APIs remain separated by
dialect module/package. If a driver- or library-specific integration is added
later, it belongs in a separate module and optional extra rather than making
drivers part of the core install.

## Why this direction

- It replaces fragile string concatenation with composable, inspectable values.
- It keeps generated SQL understandable and close to the SQL a developer
  intends to write.
- It preserves low-level control instead of normalizing away dialect details.
- It makes dynamic query construction natural while preserving bound
  parameters.
- It gives `INSERT`, `UPDATE`, DDL, and dialect-specific syntax a direct path
  into the API instead of forcing them into a SELECT-centered fluent builder.

## Development workflow

`mise` is the project task and Python-version entry point. The Python project
continues to use the existing `uv`, `pytest`, `ruff`, and `ty` tooling; mise
pins Python and exposes the common tasks. The Makefile remains a thin
compatibility wrapper around those tasks. Install whichever database driver
your application uses directly; `vw` does not install or import drivers itself.
SQLite uses the standard library `sqlite3` driver.
