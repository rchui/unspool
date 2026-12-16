# vw

`vw` builds SQL from composable, dialect-specific Python components instead of
joining SQL strings. Components stay close to SQL syntax and render directly to
SQL text plus bound parameters.

The initial implementation provides the same small fragment API for
PostgreSQL, MySQL, DuckDB, Snowflake, SQLite, SQL Server, Oracle, and
ClickHouse. Each module has its own component types, identifier quoting, and
default parameter syntax. For example:

```python
from vw.postgres import Column, Eq, From, Param, Query, Select, Table, Where

query = Query(
    Where(Eq(Column("active"), Param("active", True))),
    From(Table("users")),
    Select(Column("id"), Column("email")),
)

sql = query.render()
assert sql.query == 'SELECT "id", "email" FROM "users" WHERE "active" = %(active)s'
assert sql.params == {"active": True}
```

Use `vw.mysql`, `vw.duckdb`, `vw.snowflake`, `vw.sqlite`, `vw.sqlserver`,
`vw.oracle`, or `vw.clickhouse` in the same way. `Query` emits clauses in SQL
order regardless of the order in which they are passed. `Param` values stay
separate from SQL text.

Each dialect renders with a default parameter style, and every statement also
supports rendering with an explicit shared `ParamStyle`:

```python
from vw import ParamStyle
from vw.postgres import Param, Query, Select, render

query = Query(Select(Param("active", True)))

named = render(query, paramstyle=ParamStyle.NAMED)
assert named.query == "SELECT :active"
assert named.params == {"active": True}

positional = render(query, paramstyle=ParamStyle.QMARK)
assert positional.query == "SELECT ?"
assert positional.params == (True,)
```

The same `paramstyle=` keyword is accepted by the `.render()` method on
`Query`, `Insert`, `Update`, `Delete`, `Create`, `Drop`, `Truncate`, and
ClickHouse's `Alter`. Available
styles are `QMARK` (`?`), `NUMERIC` (`:1`), `NAMED` (`:name`), `FORMAT` (`%s`),
`PYFORMAT` (`%(name)s`), `DOLLAR_NUMERIC` (`$1`), and `DOLLAR_NAMED` (`$name`). Named styles return a
`params` dict and reject duplicate names; positional styles return a `params`
tuple in render order and treat names as labels only. The defaults are
`PYFORMAT` for PostgreSQL, MySQL, Snowflake, and ClickHouse; `DOLLAR_NAMED`
for DuckDB; `QMARK` for SQLite and SQL Server; and `NAMED` for Oracle.

Oracle stores unquoted identifiers in uppercase, so `vw.oracle` normalizes
names to uppercase before quoting by default; pass `preserve_case=True` to
`Column`, `Table`, or `As` for quoted case-sensitive names.

Queries also support `GroupBy`, `Having`, `With` CTEs, and the set operations
`Union`, `UnionAll`, `Intersect`, and `Except` (Oracle provides `Minus`). A
`Query` accepts at most one set operation so mixed operator precedence is
always explicit: put the nested operation in the right-hand query and it will
be parenthesized automatically. `OrderBy` and each dialect's pagination
clauses—`Limit`/`Offset` (Oracle: `FetchFirst`/`Offset`; SQL Server:
`FetchNext`/`Offset`)—on the outer query apply to the compound result. A `With`
clause accepts `(name, query)` pairs, an optional tuple of column names, or the
positional shorthand `With("name", query)` and `With("name", query, columns)`.
CTE names are deduplicated according to the dialect's identifier rules.

`Insert` is a top-level statement that composes clauses like `Query`. Use
`Into` for the target table and columns, and `Values`, `DefaultValues`
(PostgreSQL, DuckDB, SQLite, and SQL Server), or the `Select` clauses for the
data source:

```python
from vw.postgres import Column, Insert, Into, Param, Table, Values

statement = Insert(
    Into(Table("users"), Column("id"), Column("email")),
    Values((Param("id", 1), Param("email", "a@example.com"))),
)
assert statement.render().query == ('INSERT INTO "users" ("id", "email") VALUES (%(id)s, %(email)s)')
```

`Insert` also supports `INSERT ... SELECT` by combining `Into` with
`Select`/`From`/`Where` clauses. `Into` column lists accept `Column` fragments
variadically or as an ordered collection passed positionally or with `columns=`.
`Values` accepts one or more rows of expressions; Oracle accepts a single row
per `Values` clause.

`Update` is a top-level statement that composes a target `Table` (or an
`As`-aliased table where the dialect supports target aliases), `Set`
assignments, and optional `With`, `From`, `Where`, and `Returning` clauses in
any order. `Set` accepts `(Column, expression)` pairs positionally, as an
ordered collection, or with `assignments=`:

```python
from vw.postgres import Column, Eq, Param, Set, Table, Update, Where

statement = Update(
    Table("users"),
    Set(Column("email"), Param("email", "a@example.com")),
    Where(Eq(Column("id"), Param("id", 1))),
)
assert statement.render().query == ('UPDATE "users" SET "email" = %(email)s WHERE "id" = %(id)s')
assert statement.render().params == {"email": "a@example.com", "id": 1}
```

`From` is supported for `UPDATE` in PostgreSQL, DuckDB, Snowflake, SQLite, and
SQL Server, and is rejected in MySQL, Oracle, and ClickHouse. `Returning` is
provided by PostgreSQL, DuckDB, and SQLite. Aliased update targets are rejected
in SQL Server and ClickHouse. ClickHouse exposes its mutation syntax directly
through `Alter` with `Update` assignments or a `Delete` clause and a
required `Where` clause:

```python
from vw.clickhouse import Alter, Column, Eq, Param, Table, Update, Where

statement = Alter(
    Table("users"),
    Update(Column("email"), Param("email", "a@example.com")),
    Where(Eq(Column("id"), Param("id", 1))),
)
assert statement.render().query == ("ALTER TABLE `users` UPDATE `email` = %(email)s WHERE `id` = %(id)s")
```

`Delete` is a top-level statement that composes a target `Table` (or an
`As`-aliased table where the dialect supports target aliases), optional `With`
and `Where` clauses, and optional extra source clauses in any order. `Returning`
is provided by PostgreSQL, DuckDB, and SQLite. PostgreSQL, DuckDB, Snowflake,
and MySQL accept `Using` with table sources for multi-table deletes, while SQL
Server accepts `From`; SQLite and Oracle reject extra source clauses. MySQL
`Using` must include the target table (or matching aliased target) in its
source references. Aliased delete targets are rejected in SQL Server:

```python
from vw.postgres import Column, Delete, Eq, Param, Returning, Table, Where

statement = Delete(
    Table("users"),
    Where(Eq(Column("id"), Param("id", 1))),
    Returning(Column("id")),
)
assert statement.render().query == ('DELETE FROM "users" WHERE "id" = %(id)s RETURNING "id"')
```

ClickHouse models its deletion mutation through `Alter` with `Delete()`
and the same required `Where` clause as `Update`:

```python
from vw.clickhouse import Alter, Column, Delete, Eq, Param, Table, Where

statement = Alter(
    Table("users"),
    Delete(),
    Where(Eq(Column("id"), Param("id", 1))),
)
assert statement.render().query == "ALTER TABLE `users` DELETE WHERE `id` = %(id)s"
```

`Create` is a top-level statement for `CREATE TABLE`, composing a `Table` target
with one or more `TableColumn` definitions and optional `IfNotExists` in any
order. Each dialect exports its own `DataType` enum of native SQL type names;
parameterized types call the member with numeric modifiers to produce a
`TypeSpec` (for example `DataType.DECIMAL(10, 2)`). A `TableColumn` combines a
column name, a same-dialect `DataType` or `TypeSpec`, and optional constraints
from `NotNull`, `PrimaryKey`, `Unique`, and `Default`:

```python
from vw.postgres import Create, DataType, NotNull, PrimaryKey, Table, TableColumn

statement = Create(
    Table("users"),
    TableColumn("id", DataType.INTEGER, NotNull(), PrimaryKey()),
    TableColumn("email", DataType.TEXT, NotNull()),
    TableColumn("balance", DataType.DECIMAL(10, 2)),
)
assert statement.render().query == (
    'CREATE TABLE "users" ("id" INTEGER NOT NULL PRIMARY KEY, "email" TEXT NOT NULL, "balance" DECIMAL(10, 2))'
)
```

`IfNotExists` is supported by PostgreSQL, MySQL, DuckDB, Snowflake, SQLite, and
ClickHouse; SQL Server and Oracle reject it with a dialect-specific error.
`Default` accepts only `Raw` expressions, since DDL defaults cannot use bound
parameters. ClickHouse additionally requires a ClickHouse-native `Engine`
clause and rejects inline `PrimaryKey`/`Unique` constraints:

```python
from vw.clickhouse import Create, DataType, Engine, Table, TableColumn

statement = Create(
    Table("events"),
    TableColumn("id", DataType.UINT64),
    Engine("MergeTree"),
)
assert statement.render().query == "CREATE TABLE `events` (`id` UInt64) ENGINE = MergeTree()"
```

`Drop` is a top-level statement for `DROP TABLE`, composing a `Table` target
with optional `IfExists`, `Cascade`, and `Restrict` clauses in any order:

```python
from vw.postgres import Cascade, Drop, IfExists, Table

statement = Drop(IfExists(), Table("users"), Cascade())
assert statement.render().query == 'DROP TABLE IF EXISTS "users" CASCADE'
```

`IfExists` is supported by every dialect except Oracle. `Cascade` and `Restrict`
are supported by PostgreSQL, MySQL, DuckDB, and Snowflake; SQLite, SQL Server,
Oracle, and ClickHouse reject them with a dialect-specific error. `Cascade` and
`Restrict` cannot be combined.

`Truncate` is a top-level statement for `TRUNCATE TABLE`, composing a single
`Table` target:

```python
from vw.postgres import Table, Truncate

statement = Truncate(Table("users"))
assert statement.render().query == 'TRUNCATE TABLE "users"'
```

SQLite has no `TRUNCATE` statement and rejects `Truncate` with a
dialect-specific error.

Expressions include `Case` with `When` and optional `Else` branches, an optional
leading simple-CASE operand expression, plus `Cast` and `Exists`. A `Query` can be used directly as a
scalar expression, as a derived table via `From(As(query, "alias"))`, or inside
`In` and `Exists` predicates; it renders parenthesized automatically. `Cast`
accepts a same-dialect `DataType` or `TypeSpec` rather than bound parameter values.

Dialect notes:

- MySQL requires 8.0+ for CTEs and 8.0.31+ for `INTERSECT`/`EXCEPT`.
- Oracle provides `Minus` for its `MINUS` set operation and `FetchFirst` for
  its `FETCH FIRST` row limit.
- SQL Server provides `FetchNext` for its `FETCH NEXT` row limit, requires SQL
  Server 2016+ for `Drop` with `IfExists`, and treats CTE names
  case-insensitively for duplicate detection.
- ClickHouse does not support CTE column lists; `With` rejects them rather
  than emitting invalid SQL. `INTERSECT`, `EXCEPT`, and `WITH RECURSIVE`
  require current ClickHouse releases.
- Dialect-native renames are intentional in this pre-1.0 API: use Oracle
  `Minus`/`FetchFirst` instead of `Except`/`Limit`, SQL Server `FetchNext`
  instead of `Limit`, ClickHouse `Alter` with `Update` assignments or
  `Delete` clauses instead of top-level mutations, and dialect-specific
  `Using`/`From` sources for `Delete`.

See [the design](docs/design.md) for the goals, rationale, and direction of the
library.

## API status

This is a clean-slate, pre-1.0 redesign. The previous fluent API was removed;
the fragment API is an incompatible replacement and is still being built out.

## Development

Install the pinned tools and project dependencies with `mise install` and
`uv sync --dev`. Use mise tasks as the development interface:

```sh
mise run lint
mise run format
mise run typecheck
mise run test
mise run check
```
