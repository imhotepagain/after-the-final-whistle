# make all runs every numbered script in scripts/, in order.
.PHONY: setup all lint

setup:
	uv sync

all:
	@for f in scripts/[0-9]*.py; do \
		[ -e "$$f" ] || continue; \
		echo "== $$f"; \
		uv run python "$$f" || exit 1; \
	done

lint:
	uv run ruff check scripts
