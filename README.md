# After the Final Whistle (La ligne d'après)

**Datathon Data-Territoires 2026 (HCP), theme *Urbanisation, habitat et mobilité*.**

The shuttles of a big event usually disappear with it. This project designs the World Cup 2030 shuttle lines in Tangier for two jobs: carry fans on match days (stadium, station, airport, fan zone), then serve, every day, the peri-urban districts that grew without buses. It spreads HCP census population over buildings seen by satellite, finds transport deserts by clustering, forecasts growth to 2030, and picks the best set of routes for a given budget, trading match-day efficiency against legacy. Every assumption is tested over a range; only routes that stay on top in most cases are recommended.

- **Full spec:** [docs/spec.md](docs/spec.md)
- **How we work** (calendar, roles, data rules, Git workflow): [docs/conventions.md](docs/conventions.md)
- **How the jury evaluates us** (HCP's six criteria): [docs/evaluation-criteria.md](docs/evaluation-criteria.md)

## Team

| Name | Role | GitHub |
|---|---|---|
| Bassim Belcheikh | | @imhotepagain |
| | | |
| | | |
| | | |

## Quickstart

Install [uv](https://docs.astral.sh/uv/getting-started/installation/). On macOS, also install OpenMP, which LightGBM needs (Linux and Windows don't):

```bash
brew install libomp
```

Then:

```bash
git clone https://github.com/imhotepagain/after-the-final-whistle.git
cd after-the-final-whistle
uv sync                           # creates .venv with Python 3.11 and all dependencies
uv run earthengine authenticate   # once per person; needs a non-commercial Earth Engine project
make test                         # config is valid and every stage imports
```

The first `import osmnx` takes about a minute while matplotlib builds its font cache; it's a one-time wait.

## Layout

```text
├── Makefile              # make ingest | features | model | app | all | test | lint
├── pyproject.toml        # dependencies (uv.lock pins exact versions)
├── config/
│   ├── territory.yaml    # study area, CRS, arrondissements, match-day anchors
│   └── sources.yaml      # every dataset: URL / Earth Engine ID, licence, date pulled
├── data/                 # raw/ interim/ processed/ — never committed
├── docs/                 # spec + team conventions
├── notebooks/            # exploration only
├── reports/              # report, slides, figures
├── src/after_whistle/
│   ├── ingest/           # one script per source
│   ├── features/         # population cells, networks, hexagon features
│   ├── model/            # deserts, growth, routes, optimisation, sensitivity
│   └── viz/              # Streamlit dashboard
└── tests/
```

## Pipeline

Each stage is one module; run a single stage with `uv run python -m after_whistle.<module>`. All stages are stubs for now: pick one, branch, and replace its `main()`.

| # | Module | Output | Owner |
|---|---|---|---|
| 1 | `ingest.hcp` | HCP population, age, employment, enrolment, IPM per commune and arrondissement | DATA |
| 2 | `ingest.buildings` | Footprints (Microsoft), height and volume (GHSL), yearly built share (Dynamic World) | GEO |
| 3 | `features.population` | Population per 100 m cell, summing to HCP totals | GEO |
| 4 | `features.network` | Walk + bus + train network | DATA |
| 5 | `features.hex` | Features per H3 neighbourhood | STAT |
| 6 | `model.deserts` | Transport-desert clusters + stability | STAT |
| 7 | `model.growth` | Population 2030 per hexagon (low / mid / high) | STAT |
| 8 | `model.candidates` | Candidate stops and routes | DATA |
| 9 | `model.matchday` | Buses needed and fan travel time per route | STAT |
| 10 | `model.daily` | Daily potential users and jobs reachable per route | STAT |
| 11 | `model.optimise` | Pareto front and best route set under budget | DATA |
| 12 | `model.sensitivity` | Rank stability over the assumption grid | STAT |
| 13 | `viz/app.py` | Dashboard (`make app`) | VIZ |

## Status (8 Nov 2026)

- ✅ RGPH 2024 is published by arrondissement for Tangier (Bni Makada, Mghogha, Souani, Médina).
- ✅ OSM has the Alsa bus network: 99 route relations (~50 lines) and 883 stops. Still to compare with Alsa's official list.
- ✅ Buildings: Google Open Buildings doesn't cover Morocco → Microsoft footprints + GHSL + Dynamic World.
- ⏳ RGPH 2014 by arrondissement; match-day anchor coordinates; stadium capacity.
