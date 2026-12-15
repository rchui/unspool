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
Shared code is appropriate for mechanics that truly match across dialects;
syntax nodes should remain dialect-specific when their meaning or rendering
differs. Static typing should make it difficult to combine components from
different dialects accidentally.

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

The first implementation is intentionally small across four dialects:
PostgreSQL, MySQL, DuckDB, and Snowflake each provide `SELECT`, `FROM`, and
`WHERE`, a few expression nodes, identifier quoting, and named parameters. It
is a starting point for the component model, not a claim that these are the
only required constructs.

The initial parameter forms match common Python driver conventions:

| Dialect | Identifier quotes | Named parameter |
| --- | --- | --- |
| PostgreSQL | `"name"` | `%(name)s` |
| MySQL | `` `name` `` | `%(name)s` |
| DuckDB | `"name"` | `$name` |
| Snowflake | `"name"` | `%(name)s` |

The driver-facing syntax is documented by the [PostgreSQL/DB-API adapter
docs](https://www.psycopg.org/psycopg3/docs/basic/params.html), [MySQL
Connector/Python](https://dev.mysql.com/doc/connector-python/en/connector-python-api-mysqlcursor-execute.html),
[DuckDB](https://duckdb.org/docs/current/clients/python/execute_sql), and
[Snowflake](https://docs.snowflake.com/en/developer-guide/python-connector/python-connector-example).

The same model should grow to cover other SQL statement families, including
`INSERT`, `UPDATE`, and `CREATE`, using components that correspond to their
dialect syntax. Dialects can add or omit constructs according to their SQL
support. Optional package extras can install dialect-specific dependencies;
the public APIs remain separated by dialect module/package.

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
compatibility wrapper around those tasks. Install dialect drivers through
extras when needed, such as `vw[postgres]`, `vw[mysql]`, `vw[duckdb]`, and
`vw[snowflake]`.
