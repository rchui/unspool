# Project guidance

## Where things live

- `vw/<dialect>/` — one package per dialect (PostgreSQL, MySQL, DuckDB,
  Snowflake, SQLite, SQL Server, Oracle, ClickHouse). See `vw/AGENTS.md` for the
  module layout, cross-dialect rules, and how to add fragments or dialects.
- `vw/internal/` — shared dialect-agnostic mechanics only. See
  `vw/internal/AGENTS.md` before editing.
- `tests/<dialect>/` — dialect test coverage. See `tests/AGENTS.md`.
- `docs/design.md` — goals, architecture, and the dialect parameter/quoting
  table. See `docs/AGENTS.md`.
- `README.md` — user-facing API summary and runnable examples.

The eight dialect packages are deliberately kept parallel; a shared behavior
change usually applies to all of them. Diff `vw/postgres/` against another
dialect to see the meaningful deltas.

Keep these guides architectural: describe boundaries, invariants, and change
recipes rather than listing classes or functions. The code and each package's
exports are the source of truth for the current API.

## Design direction

- Build SQL from composable, dialect-specific Python fragments instead of
  concatenating SQL strings.
- Keep fragment types and rendering behavior in the matching `vw/<dialect>/`
  package. Do not route dialect syntax through a shared normalized SQL model.
- Keep SQL values in bound parameters. Quote identifiers with the dialect's
  rules.
- Use pytest-describe BDD style for tests. See `tests/AGENTS.md` for the test
  layout rule.

## Tooling

- Use mise tasks as the project task interface.
- `mise run check` runs tests, Ruff lint, and type checking.
- Use `mise run format` to format Python code.
- Use `uv` for Python project dependencies.
