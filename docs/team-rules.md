# Team rules

Dates, data rules and how we use Git. Who does what this week is in [plan.md](plan.md) §4.

## Dates

| Date | What |
|---|---|
| **Fri 4 Dec 2026** | Deliverables due: dataset, Git repo, report (5–10 pages), slides |
| **Tue 15 Dec 2026** | Forum Data-Territoires, Tangier: 10-minute pitch + Q&A, live demo |

## Data rules

- **Units:** 100 m cell → H3 hexagon (resolution 8, about 0.7 km²) → arrondissement / commune.
- **Coordinates:** store in EPSG:4326; compute distances and areas in EPSG:32630 (UTM 30N). Both are in `config/tangier.yaml`.
- **Names** of communes and arrondissements: lowercase, strip accents, unify `bni/beni/bani`, `sidi/si`, `el/al/l'`. OSM and HCP spell the arrondissements differently: the name table is in [plan.md](plan.md) §5.
- **Folders:** `data/raw` = downloads, untouched. `data/processed` = tables ready for analysis, one row per unit. Neither is committed, with one exception: `data/raw/hcp/rgph2024_zones.csv`, the HCP figures read by hand from the platform, which no script can download again.
- **Every source** goes in `config/sources.yaml` with its licence and the date pulled, before it is used.
- **Every number in the report** comes from a table in `data/processed` and a script. No hand-edited values.
- **Credits:** OpenStreetMap = ODbL (attribute), GHSL = CC BY 4.0, HCP = cite source and date.

## Git

- `main` always works.
- One short branch per task, named after it (e.g. `population-grid`, `walk-access`).
- Open a pull request; the next person in the loop A → B → C → A reviews it. Small pull requests, merged often.
- **Never commit data, passwords or notebook outputs.** Check `git status` before committing.
- Notebooks are for trying things out, named `NN_initials_topic.ipynb` (e.g. `01_bb_bus_stops.ipynb`). Anything the results depend on moves into `scripts/`.
