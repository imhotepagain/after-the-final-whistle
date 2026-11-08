# Each pipeline stage is one module in src/after_whistle (docs/spec.md §5).
PY := uv run python -m after_whistle

.PHONY: setup ingest features model app all test lint

setup:
	uv sync

ingest:
	$(PY).ingest.hcp
	$(PY).ingest.buildings

features:
	$(PY).features.population
	$(PY).features.network
	$(PY).features.hex

model:
	$(PY).model.deserts
	$(PY).model.growth
	$(PY).model.candidates
	$(PY).model.matchday
	$(PY).model.daily
	$(PY).model.optimise
	$(PY).model.sensitivity

app:
	uv run streamlit run src/after_whistle/viz/app.py

all: ingest features model

test:
	uv run pytest

lint:
	uv run ruff check src tests
