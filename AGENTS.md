# Project guidance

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
