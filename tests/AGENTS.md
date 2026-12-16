# Test layout

Mirror the `vw/` package layout under `tests/`. Put tests for a dialect module
in the matching directory, such as `vw/postgres/` tests in `tests/postgres/`.
Keep dialect-specific fragment coverage in that dialect's test directory.

## Style

- Use pytest-describe BDD style: `describe_<feature>()` functions containing
  `it_<behavior>()` functions, one feature per `describe_*`.
- In each dialect test module, import the dialect under test as `vw`
  (`import vw.postgres as vw`) and a second dialect as `other`
  (`import vw.mysql as other`) for cross-dialect rejection tests.
- Assert on rendered SQL text, the `params` mapping/tuple, and the exact error
  type and message where validation is the behavior under test.
- Dialect directories are near-copies; a shared behavior change usually needs
  the same test added to all eight directories, with dialect-specific expected
  SQL/params and capability-gate assertions. Use each dialect's native fragment
  names where its syntax differs (for example `FetchFirst`, `FetchNext`, or
  `Minus`) instead of forcing a shared spelling.
