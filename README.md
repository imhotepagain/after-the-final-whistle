# After the Final Whistle (La ligne d'après)

**Datathon Data-Territoires 2026 (HCP), theme *Urbanisation, habitat et mobilité*.**

The shuttles of a big event usually disappear with it. This project plans the World Cup 2030 shuttle lines in Tangier for two jobs: carry fans on match days (station, airport, fan zone → stadium), then serve, every day, the outer districts that grew without buses. It puts HCP's 2024 census population on a 100 m grid, measures who lives far from a bus stop, generates shuttle routes through those districts, and compares what each route costs fans with how many more residents it puts within reach of a bus. Every assumption is tested over a range, and the recommendation is given for each level of detour fans might accept.

- **This week's plan** (what we build, who does what, day by day): [docs/plan.md](docs/plan.md)
- **Full method** (the long version, beyond this week): [docs/spec.md](docs/spec.md)
- **Team rules** (dates, data rules, Git): [docs/team-rules.md](docs/team-rules.md)
- **How the jury scores us** (HCP's six criteria): [docs/jury-criteria.md](docs/jury-criteria.md)

## Team

| Part | Name | GitHub |
|---|---|---|
| A: Data and routes | Bassim Belcheikh | @imhotepagain |
| B: Population and maps | | @salimhamine |
| C: Analysis and scores | | |

Bassim owns the repo. Parts are described in [docs/plan.md](docs/plan.md) §4.

## Setup

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then:

```bash
git clone https://github.com/imhotepagain/after-the-final-whistle.git
cd after-the-final-whistle
uv sync
```

`uv sync` creates `.venv` with Python 3.11 and every library we use. The first `import osmnx` takes about a minute while matplotlib builds its font cache; it's a one-time wait.

## What's in the repo

```text
├── config/
│   ├── tangier.yaml      # study area, coordinates systems, arrondissements, anchors
│   ├── assumptions.yaml  # every uncertain number, with its range and where it comes from
│   └── sources.yaml      # every dataset: link, licence, date pulled
├── data/                 # raw/ and processed/ — never committed
├── docs/                 # plan, full method, team rules, jury criteria
├── figures/              # maps and charts for the report and slides
├── notebooks/            # trying things out
├── scripts/              # the numbered scripts below, run_all.py, common.py (shared folders and settings)
└── pyproject.toml        # libraries (uv.lock pins exact versions)
```

## Scripts

Each script below is written by its owner this week; create the file when you start it. ✅ marks the ones that exist. The same commands work on Windows, macOS and Linux:

```bash
uv run python scripts/run_all.py          # every script, in order
uv run python scripts/run_all.py 00 01    # only those starting with 00 or 01
uv run python scripts/02_bus_network.py   # one script
uv run ruff check scripts                 # tidy-code check
uv run python scripts/check_repo.py       # settings, HCP file, no stray data (a few seconds)
```

| Script | What it produces | Owner |
|---|---|---|
| `00_boundaries.py` ✅ | Outlines of the 7 zones we study, with their HCP names | A |
| `01_hcp_tables.py` ✅ | HCP 2024 figures per zone, with 2014 population and growth, joined to boundaries | A |
| `02_bus_network.py` ✅ | Bus stops with the lines that call there, bus lines, and the walking network | A |
| `03_population_grid.py` ✅ | Population per 100 m cell, summing to HCP totals | B |
| `04_walk_access.py` | Walking time to the nearest stop; residents beyond 5 / 10 / 15 minutes | C |
| `05_hexagons.py` | One row per neighbourhood hexagon: density, growth, access, poverty index | B |
| `06_deserts.py` | Neighbourhood types by clustering; the transport deserts | C |
| `07_routes.py` | Candidate shuttle routes through the deserts | A |
| `08_matchday_score.py` | Buses needed and fan travel time per route | A |
| `09_daily_score.py` | Residents each route newly puts within reach of a stop | C |
| `10_stress_test.py` | Price and robustness of each route over the 54 assumption cases; trade-off chart | C |
| `app.py` | Dashboard: map, trade-off chart, sliders | B |

Each script reads from `data/raw` or `data/processed` and writes to `data/processed` or `figures`:

```python
from common import RAW, PROCESSED, FIGURES, load_config

tangier = load_config()  # config/tangier.yaml
```

## Status (30 Nov 2026)

- ✅ HCP's 2024 census is published for Tangier's 4 arrondissements (Bni Makada, Mghogha, Souani, Médina).
- ✅ OpenStreetMap has the bus network as Alsa ran it until December 2025 (50 lines), and the boundaries of the arrondissements and communes. It matches 42 of the 44 lines in the last operator-based list: see [docs/bus-data-check.md](docs/bus-data-check.md).
- ✅ Zone outlines and HCP 2024 figures are in for the 7 zones (1,395,900 residents). The bus network is in too: 50 lines, 963 stops, and the walking network. So is the population grid: HCP's 2024 population spread over 33,095 cells of 100 m. Walking access and the rest are still to do: see [docs/plan.md](docs/plan.md) §4.
- ⏳ Still to find: stadium, station and airport coordinates; stadium capacity; the line list of the new operator (CTM-Transdev).
