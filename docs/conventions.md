# Team conventions

How we work: calendar, roles, data rules, Git workflow and quality gates. The project itself is in [spec.md](spec.md); the jury's six criteria are in [evaluation-criteria.md](evaluation-criteria.md).

---

## 1. Calendar

| Date | Milestone | What we must have |
|---|---|---|
| 6 Nov 2026 | Team pre-selected by HCP | ✅ |
| Week of 9 Nov | Kick-off visio with HCP (date to be announced) | Repo ready, first data pulled, day-1 checks done |
| Nov | Technical workshops + mentoring | — |
| 23 Nov | Mid-point review (webinar), to confirm at the visio | Results listed in spec §13 |
| **4 Dec** | **Deliverables due**, to confirm at the visio | Dataset, Git repo, report (5–10 pages), slides |
| **15 Dec** | Forum Data-Territoires, Tangier: 10-minute pitch + Q&A | Rehearsed pitch, live demo |

Aim to be feature-complete by **29 Nov**. The weekly plan per role is in spec §9.

## 2. Roles

| Code | Role | Owns |
|---|---|---|
| **DATA** | Data & infra lead | Repo, Makefile, ingestion, DuckDB/GeoParquet store, boundary/key harmonisation, dashboard deployment |
| **GEO** | Geomatics & remote sensing | Earth Engine scripts, buildings and population cells, OSM network, imagery checks |
| **STAT** | Statistics & ML | Clustering, growth model, match-day and daily models, sensitivity, validation |
| **VIZ** | Visuals & storytelling | Maps, dashboard UX, report layout, pitch deck, rehearsals |

With 3 people, VIZ merges into STAT for W1–W3 and into DATA for W4–W6. Each stage module in `src/after_whistle` names its owner role.

## 3. Data rules

- **Units:** 100 m cell → H3 hexagon (res. 8) → arrondissement / commune. The HCP join uses the **HCP code** (commune or arrondissement).
- **CRS:** store in EPSG:4326; compute distances and areas in EPSG:32630 (UTM 30N). Both are in `config/territory.yaml`.
- **Name normalisation** (communes, arrondissements): lowercase, strip accents, unify `bni/beni/bani`, `sidi/si`, `el/al/l'`; keep the Arabic name column when there is one.
- **Folders:** `data/raw` = untouched downloads, `data/interim` = cleaned and reprojected, `data/processed` = analysis-ready GeoParquet, one row per unit. None of it is committed.
- **Every source** goes in `config/sources.yaml` (URL or Earth Engine ID, licence, date pulled) before it is used.
- **Every number in the report** comes from a `data/processed` table and a script. No hand-edited values.
- **Licences:** OSM and Microsoft buildings = ODbL (attribute), GHSL = CC BY 4.0, Earth Engine = non-commercial registration, HCP = cite source and date.

## 4. Git workflow

- `main` always works: `make test` passes.
- Work on a branch: `<stage>/<topic>` for pipeline work (e.g. `ingest/hcp`, `model/deserts`), `docs/<topic>` for the report and spec.
- Open a pull request; one teammate reviews before merging. Small PRs, merged often.
- **Never commit data, credentials or notebook outputs.** `.gitignore` covers the usual cases; check `git status` before committing.
- Notebooks are for exploration only, named `NN_initials_topic.ipynb` (e.g. `01_bb_osm_bus.ipynb`). Anything the pipeline needs moves into `src/`.

## 5. Quality gates

- [ ] HCP key coverage ≥ 95% for the units we use (W1)
- [ ] Day-1 checks of spec §12 all answered (W1)
- [ ] Validation results of spec §7 computed and in the mid-point deck (W3)
- [ ] `make all` from a clean clone reproduces every figure (W5)
- [ ] Every claim in the report has a source line (W5)
