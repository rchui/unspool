# Documentation

- `docs/design.md` is the architectural source of truth: goals, the
  dialect-specific syntax-tree direction, the shared-internals boundary, and
  the per-dialect parameter/quoting/pagination table. Read it before changing
  architecture or public behavior.
- `README.md` is the user-facing API summary with runnable examples and dialect
  notes. Update it when public fragments, behavior, or dialect support change.
- Keep docs and code in sync in the same change. If behavior changes, check
  `README.md`, `docs/design.md`, and the root `AGENTS.md`.
- Prefer concise prose and concrete rendered-SQL examples over restating class
  signatures; the code is the API reference.
