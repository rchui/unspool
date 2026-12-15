default: check

check:
	mise run check

test:
	mise run test

lint:
	mise run lint

format:
	mise run format

typecheck:
	mise run typecheck

env:
	mise install
	uv sync --dev
