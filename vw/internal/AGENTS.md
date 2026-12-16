# Shared internals

`vw/internal/` holds mechanics that are genuinely identical across dialects. It
is not part of the public API.

## What belongs here

- Argument-shape normalization (positional vs keyword, ordered iterables,
  row/pair parsing, rejecting mappings/sets where order matters).
- Validation mechanics (identifiers, function names, cast types, counts).
- Precedence-aware rendering and parenthesis helpers.

## Rules

- Keep everything dialect-agnostic. Shared helpers receive dialect-specific
  types, validators, and display names from the caller. Do not import a dialect
  package here.
- Do not put SQL syntax, clause ordering, statement planning, quoting rules, or
  parameter placeholder logic in this package. Those stay in the matching
  `vw/<dialect>/` package.
- Do not add a helper that only one dialect uses; keep it in that dialect.
- Error messages must name the dialect passed by the caller and follow the
  existing `TypeError`/`ValueError` conventions, since tests assert on them.
- Changes here affect all eight dialects; run `mise run check` before finishing.
