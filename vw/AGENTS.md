# Dialect packages

Each supported dialect has its own package under `vw/<dialect>/` with the same
module layout. The current dialect list and public API live in the package
directories and each package's `__init__.py`; do not maintain a symbol inventory
in these guides.

## Module responsibilities

- `vw/paramstyle.py` — shared public `ParamStyle` enum naming the parameter
  binding conventions accepted by every dialect renderer.

- `core.py` — foundational fragment/expression primitives and the per-dialect
  render context: identifier quoting, parameter placeholder/bind handling, and
  the type markers that keep dialects from composing.
- `clauses.py` — statement clause fragments.
- `expressions.py` — expression fragments and precedence/parenthesis behavior.
- `query.py` — statement roots and clause planning: validate clause
  combinations, emit clauses in SQL order, render complete statements, and
  handle subquery behavior. Dialect-specific pagination and statement syntax
  live here.
- `__init__.py` — the public API. Every public fragment is explicitly
  re-exported here; use this as the symbol index instead of documenting one.

Fragments are same-dialect only: type checks reject fragments from another
dialect. Never import another dialect package from production code; tests import
a second dialect only to verify that rejection.

## Shared internals boundary

Use `vw/internal/` only for dialect-agnostic mechanics (argument-shape
normalization, validation, and precedence-aware rendering helpers). Do not put
SQL syntax, clause ordering/planning, quoting, or parameter placeholder rules
there. Shared helpers receive dialect-specific types, validators, and labels
from the caller and must not import a dialect package. See
`vw/internal/AGENTS.md`.

## Cross-dialect parallelism

The eight packages are deliberately near-copies whose shared files stay
structurally parallel, but public syntax names should match the dialect rather
than contort another dialect's keywords into a shared spelling. The meaningful
deltas are identifier quoting, parameter placeholder/dedup behavior, identifier
case handling, capability gates, dialect-native syntax names, and
pagination/statement syntax. Statement roots differ mainly in which clauses they
accept and how they render them.

When changing shared behavior:

1. Use `vw/postgres/` as the baseline and diff against it to find the real
   per-dialect deltas.
2. Apply the change to all dialects where the behavior applies.
3. Where a dialect does not support a construct, reject it with a clear
   `ValueError`/`TypeError` naming the dialect rather than emitting invalid SQL.
4. Keep reader-facing behavior in sync with `README.md` and `docs/design.md`.

Capability gates are intentional; do not remove one just to make APIs uniform.

## Adding or changing a fragment

1. Implement it as a frozen dataclass fragment or expression in the matching
   dialect package.
2. Validate types and argument shapes at construction, requiring same-dialect
   fragments by type.
3. Render through the fragment render method: bind values through the dialect's
   parameter mechanism and quote identifiers through its quoting helper. Never
   interpolate user values into SQL text; keep the raw escape hatch explicit.
4. Export the new public name from `vw/<dialect>/__init__.py`.
5. Add tests under the matching `tests/<dialect>/` for every dialect that
   exposes it. See `tests/AGENTS.md`.

## Adding a dialect

Copy the closest existing package (usually `vw/postgres/`), then adjust its
quoting and bind behavior, clause/statement capability gates and rendering,
public exports, and mirrored tests. Update the dialect notes in `README.md` and
the table in `docs/design.md`.
