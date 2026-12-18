default: check

check:
	mise run check

lint:
	mise run lint

format:
	mise run format

typecheck:
	mise run typecheck

env:
	mise install
	uv sync --dev
