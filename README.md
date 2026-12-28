# After the Final Whistle (La ligne d'après)

**Who in Tangier lives far from a bus stop, and could the World Cup 2030 shuttles stay on as everyday bus lines for them?**

Team **vastech**, Datathon Data-Territoires 2026 organised by the Haut-Commissariat au Plan (HCP). Theme: *Urbanisation, habitat et mobilité*.

The free shuttles of a big event usually disappear when it ends. Tangier will host World Cup 2030 matches at the Grand Stade, and in 2025 the city already ran free shuttles from several pick-up points to the stadium. At the same time, some residents, many of them on the edge of the city, live far from any bus stop.

This project asks whether one investment can do both jobs: carry fans to the stadium on match days, then serve those districts every day after the tournament. We put HCP's 2024 census on a 100 m grid, measure how far every resident walks to the nearest bus stop, find the districts where most people are far from a stop, generate candidate shuttle routes and everyday lines through them, and weigh what each option costs fans against the time it saves residents. The baseline (direct shuttles, then nothing) is scored like every other option, and "no detour is worth it" is an answer the method is built to give.

**Read more:** [final report (EN)](reports/report.md) · [rapport final (FR)](reports/rapport.md) · [PDF](reports/report.pdf) · [plan](docs/plan.md) · [full method](docs/spec.md) · [method audit](docs/audit.md) · [jury criteria](docs/jury-criteria.md)

---

## Contents

- [The team](#the-team)
- [Key results](#key-results)
- [How it works](#how-it-works)
- [Figures](#figures)
- [Data sources](#data-sources)
- [Setup and running](#setup-and-running)
- [Repository layout](#repository-layout)
- [Scripts](#scripts)
- [Limits](#limits)
- [Documents](#documents)

---

## The team

| | Name | GitHub | Role |
|---|---|---|---|
| A | **Bassim Belcheikh** (team leader) | [@imhotepagain](https://github.com/imhotepagain) | Data and routes: zone boundaries, HCP tables, bus network, candidate routes, match-day score, network effect. Owns the repository, the submission and the report. |
| B | **Salim Hamine** | [@salimhamine](https://github.com/salimhamine) | Population and maps: the 100 m population grid scaled to HCP 2024, hexagon features, the maps and the dashboard. |
| C | **Abdessamad Bouibes** | [@abdessamadbouibes](https://github.com/abdessamadbouibes) | Analysis and scores: walking access, desert rule and clustering, daily score, stress test. Also the team's **bias auditor**, assigned to check parts A and B for choices that lean toward our own hypothesis. |

So that nobody audits their own work, the bias check on part C is assigned to Bassim. In practice most pull requests were merged without a teammate's review on GitHub; the method audits were done by AI agents (see [Limits](#limits)). The full team rules are in [docs/team-rules.md](docs/team-rules.md); who does what, day by day, is in [docs/plan.md](docs/plan.md) §4.

---

## Key results

All figures come from the [final report](reports/report.md) and the tables the scripts write. Every one of them depends on assumptions we chose, so each is given with its range.

**1. About 75,000 residents (5.4%) live more than 10 minutes' walk from a bus stop.**
Out of 1,395,900 residents in the seven study zones (HCP 2024), on the 2030 stop table (today's stops, plus line 19 and the planned rapid-bus stations). The range we report: 57,000 to 105,000 at walking speeds of 5 and 4 km/h; 98,050 (7.0%) if stops served only by regional or industrial lines are left out; 199,367 (14.3%) under a second, deliberately pessimistic, population pattern.

**2. The problem is concentrated but not in one place.**
Gueznaia has the highest share (27.9% of its residents beyond 10 minutes) and Médina about the same number of people (24,770 and 23,581). But two thirds of the residents far from a stop live outside Gueznaia, and which zone comes first changes with the method.

| Zone | Residents (HCP 2024) | Beyond 10 min, all stops | Beyond 10 min, without regional/industrial lines |
|---|---:|---:|---:|
| Gueznaia | 88,673 | 24,770 (27.9%) | 42,186 (47.6%) |
| Médina | 342,492 | 23,581 (6.9%) | 23,646 (6.9%) |
| Bni Makada | 567,326 | 12,630 (2.2%) | 12,630 (2.2%) |
| Mghogha | 252,177 | 9,573 (3.8%) | 9,768 (3.9%) |
| Al Bahraoyine | 15,457 | 2,944 (19.0%) | 7,235 (46.8%) |
| Laaouama | 19,052 | 1,268 (6.7%) | 2,378 (12.5%) |
| Souani | 110,723 | 207 (0.2%) | 207 (0.2%) |
| **Total** | **1,395,900** | **74,972 (5.4%)** | **98,050 (7.0%)** |

**3. Seven "transport deserts" hold 41% of the residents far from a stop.**
A written rule, fixed before any result, groups neighbouring hexagons where at least half the residents are beyond 10 minutes. Seven groups pass the 1,000-resident floor. They hold 30,905 of the 74,972 residents beyond 10 minutes: under half, so a route aimed only at the deserts reaches less than half of the problem. They are thinly populated outskirts, not dense districts.

**4. The 2030 projects change walking access little.**
Line 19 and the planned rapid-bus line bring only 4,435 more residents within 500 m of a stop, because both run along roads that already have stops. (This counts where stops are, not how often buses come.)

**5. We found no case where bending a shuttle beats running the line on its own, and our model could not have found one on minutes alone.**
Over 5,881 candidate lines, with the selection programme solved 324 times per level:
- In the 28 cases that change one assumption at a time, the fleet and per-route limits removed every detour before it could be weighed.
- In 8 joint cases with 10% spare buses, one detour (through desert group 7) is chosen in 15 of 72 solves. It adds 9.3 to 13.3 minutes per fan, depending on how streets are timed. Over 5 years its line saves residents more minutes than the detour costs fans. Direct shuttles with lines chosen freely always net more, but that holds by construction: the model gives a detour nothing that a line run on its own would not also give.
- Changes to today's network chosen by the same programme net about **470,000 person-minutes a year** for 2% more bus-km. That is small (about 1,290 minutes a day for the whole city) and half of it comes from one reroute our tables cost at nothing.

In short: **the results do not support detouring the shuttles, and the gains we find from changing today's network are small.** The lines the programme picks are an output of our settings, not a proposal.

---

## How it works

```text
HCP 2024 census ─┐
GHSL population ─┼─► 100 m population grid ─► walking time to nearest stop ─► H3 hexagons ─► desert rule
OpenStreetMap ───┘          (03)                       (04)                       (05)           (06)
                                                                                                  │
                     candidate routes ◄───────────────────────────────────────────────────────────┘
                           (07, 07b)
                              │
          ┌───────────────────┴────────────────────┐
   match-day score (08)                     daily score (09)
   fans' extra minutes, buses               residents' minutes saved, jobs in reach
          └───────────────────┬────────────────────┘
                     selection programme and stress test (10)
                              │
                     network effect and figures (11, 11b, 11c)
```

1. **Population grid.** HCP gives the population of each zone; GHSL (100 m) tells us where people live inside it. We keep the GHSL pattern, set industrial land to zero, and scale each zone to add up exactly to HCP's 2024 count. Without this scaling GHSL is off by −52% to +58% per zone.
2. **Walking access.** For every cell, the shortest walk along the OpenStreetMap street network to the nearest stop, at 4.5 km/h. Ten minutes is 750 m on the street.
3. **Hexagons and deserts.** Cells are grouped into H3 hexagons (about 0.7 km²). A hexagon is "far" when half its residents are beyond 10 minutes; touching far hexagons form a group; a group with 1,000+ residents beyond 10 minutes is a desert. Zero deserts was an allowed result. A k-means clustering of hexagons only *describes* neighbourhood types; it does not draw deserts.
4. **Candidate routes.** From each of 7 pick-up points (station, Corniche, Place de la Ligue arabe, Place Faro, route de Rabat car park, Merkala, airport), the direct path to the stadium plus detours through 1 to 3 points in the deserts; and everyday lines, extensions and reroutes of today's lines between allowed terminals. The generator builds candidates and never ranks them.
5. **Scores.** Match day: fans per route, extra minutes per fan, buses needed after a match. Every day: door-to-destination time before and after, walk + half the wait + ride, with uptake measured on today's lines.
6. **Selection.** One objective, net person-minutes (residents' minutes saved − fans' minutes lost − today's passengers' minutes lost), under limits on fans' extra minutes, fleet and budget. Four levels are solved side by side: the usual approach (0 by definition), Run A (shuttle detours and their lines), direct shuttles with lines chosen freely, and Run B (any change to today's network).
7. **Stress test.** Every result is re-solved in 28 one-at-a-time cases and 8 joint cases, at three detour caps (5, 10, 15 min) and three horizons (30 days, 1 year, 5 years).

Every uncertain number lives in [config/assumptions.yaml](config/assumptions.yaml) with its range and source. The route settings were fixed before any route was scored; the main correction made after seeing results (how detours are timed, 14 December) is described in the report, §6.

---

## Figures

All figures are made by the scripts and saved in [figures/](figures/).

### The bus network in 2030

![The 2030 bus network](figures/bus_network_2030.png)

*Today's mapped lines, line 19 as drawn from the 2018–2019 study, and our approximation of the planned rapid-bus corridor. Script: `03b_bus_network_2030.py`.*

### Where people live

![Population grid](figures/population.png)

*Residents per km² on the 100 m grid: HCP 2024 totals spread by the GHSL 2020 pattern. Script: `03_population_grid.py`.*

### Walking time to the nearest stop

![Walking access](figures/walk_access.png)

*Left: all stops. Middle: without stops served only by regional or industrial lines. Right: share of each zone's residents beyond 10 minutes. Script: `04_walk_access.py`.*

### Transport deserts

![Desert groups and neighbourhood types](figures/deserts_map.png)

*Desert groups D1 to D7 under the written rule (hatched), over the four k-means neighbourhood types (colours, a description only). Script: `06b_deserts_map.py`.*

### The four levels compared

![The four levels in the headline case](figures/levels_ladder.png)

*Net person-minutes a year in the headline case (low uptake, no growth, no spare bus, 2% budget). The gaps, not the order, are the result: Run B may run every line the other levels run. Script: `11b_levels_figures.py`.*

### Every candidate detour

![Trade-off of every candidate detour](figures/tradeoff.png)

*Each of the 37 candidate detours: fans' minutes lost against its own net minutes with its best everyday line, at 30 days, 1 year and 5 years. Points above zero would pay back if a spare bus existed and fans accepted the extra minutes. Script: `10_stress_test.py`.*

### What the programme would change

![Changes to today's network at three budgets](figures/network_changes.png)

*Today's lines (grey) and the changes Run B chooses at 2%, 5% and 10% of today's bus-km (orange), with the squares where the average trip gets shorter. Only the 2% panel is the headline case. Script: `11_network_effect.py`.*

More figures in [figures/](figures/): study zones, today's bus network, cluster profiles, candidate routes, levels by case, the bent shuttle of Run A and how much of each desert the chosen lines reach.

---

## Data sources

| Source | What we use | Licence |
|---|---|---|
| HCP, RGPH 2024 | Population of the 7 zones (1,395,900), zone rates of illiteracy, unemployment, slum housing | HCP, cite source and date |
| GHSL GHS-POP 2020, 100 m (JRC) | Where people live inside each zone (pattern only) | CC BY 4.0 |
| GHSL GHS-BUILT-S 2015, 2020 (JRC) | Built-up growth per hexagon | CC BY 4.0 |
| OpenStreetMap (pulled 30 Nov 2026) | Bus stops and routes, walking and driving networks, industrial land, zone outlines | ODbL |
| TrackBest line study (2024); 2018–2019 line 19 study | Lines, passengers per line, time between buses; path of line 19 | Published studies |
| FIFA 2030 bid evaluation report (Nov 2024) | Stadium capacity, 75,600 seats | Cited |

Every dataset is listed in [config/sources.yaml](config/sources.yaml) with its link, licence and date pulled. Data files are never committed, except two small HCP files read by hand; the scripts download everything else.

© OpenStreetMap contributors. GHSL © European Union, JRC.

---

## Setup and running

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then:

```bash
git clone https://github.com/imhotepagain/after-the-final-whistle.git
cd after-the-final-whistle
uv sync
```

`uv sync` creates `.venv` with Python 3.11 and every library we use. The first `import osmnx` takes about a minute while matplotlib builds its font cache; it is a one-time wait.

The same commands work on Windows, macOS and Linux:

```bash
uv run python scripts/run_all.py          # every script, in order; ends with "All done."
uv run python scripts/run_all.py 00 01    # only those starting with 00 or 01
uv run python scripts/04_walk_access.py   # one script
uv run ruff check scripts                 # tidy-code check
uv run python scripts/check_repo.py       # settings, HCP file, no stray data (a few seconds)
```

Each script checks its own results and stops with a clear message if a test fails, so "All done." means every check passed.

`10_stress_test.py` is the heavy one: about 50 minutes and 16 GB of memory the first time, about 14 minutes afterwards. It reads three environment settings: `ROUTE_EVAL_WORKERS` (programmes solved at once; default: cores less one), `ROUTE_EVAL_TIME_LIMIT` (seconds per programme; default 1500) and `ROUTE_EVAL_STORE` (a folder where solved programmes are kept and reused; off when unset).

---

## Repository layout

```text
├── config/
│   ├── tangier.yaml      # study area, coordinate systems, zones, pick-up points
│   ├── assumptions.yaml  # every uncertain number, with its range and source
│   └── sources.yaml      # every dataset: link, licence, date pulled
├── data/                 # raw/ and processed/, never committed
├── docs/                 # plan, full method, audit, team rules, jury criteria
├── figures/              # maps and charts made by the scripts
├── notebooks/            # trying things out
├── reports/              # final report in English and French (Markdown, HTML, PDF, LaTeX)
├── scripts/              # the numbered scripts, run_all.py, common.py
└── pyproject.toml        # libraries (uv.lock pins exact versions)
```

Each script reads from `data/raw` or `data/processed` and writes to `data/processed` or `figures`:

```python
from common import RAW, PROCESSED, FIGURES, load_config

tangier = load_config()  # config/tangier.yaml
```

---

## Scripts

| Script | What it produces | Part |
|---|---|---|
| `00_boundaries.py` | Outlines of the 7 study zones, with their HCP names | A |
| `01_hcp_tables.py` | HCP 2024 figures per zone, with 2014 population and growth | A |
| `02_bus_network.py` | Bus stops with their lines, bus lines, and the walking network | A |
| `03_population_grid.py` | Population per 100 m cell, summing to HCP totals | B |
| `03b_bus_network_2030.py` | The 2030 stop table: today's stops plus line 19 and the rapid-bus stations | A |
| `04_walk_access.py` | Walking time to the nearest stop; residents beyond 5 / 10 / 15 minutes | C |
| `05_hexagons.py` | One row per H3 hexagon: density, growth, access, distance to centre | B |
| `06_deserts.py` | The desert groups by the written rule; neighbourhood types by clustering | C |
| `06b_deserts_map.py` | Map of the desert groups over the neighbourhood types | B |
| `07_routes.py` | Every candidate line: shuttles (direct and detours), everyday lines, extensions, reroutes | A |
| `07b_detour_paths.py` | Fastest streets of each shuttle detour, timed the same way as the direct routes | A |
| `08_matchday_score.py` | Match-day score of every shuttle: fans, extra minutes, buses needed | A |
| `09_daily_score.py` | Daily score of every everyday line: minutes saved, jobs in reach, bus-km | C |
| `10_stress_test.py` | Selection programme at four levels, 28 + 8 cases, trade-off figure | C |
| `11_network_effect.py` | Who gains from the changes chosen at three budgets | A |
| `11b_levels_figures.py` | Figures comparing the four levels | A |
| `11c_desert_reach.py` | How much of each desert group the chosen lines reach | A |

A Streamlit dashboard (map, trade-off chart, sliders) was planned as part B but is not in the repository yet.

---

## Limits

The [report](reports/report.md) §7 lists every limit; the main ones:

- **We measure formal bus access only.** Grand and petit taxis, which carry many trips in Tangier, are not in the data, and we measure where stops are, not how often buses come.
- **The stop data is the old operator's.** OpenStreetMap holds the network as Alsa ran it until December 2025. A new operator now runs 280 buses (against 190), and its line list is not public.
- **Where people live inside each zone is a model.** HCP fixes each zone's total; the 100 m pattern comes from GHSL and is off by 10% to 37% when tested at arrondissement level.
- **The headline is sensitive.** Half a km/h of walking speed moves it by a quarter to 40%; the second population pattern multiplies it by 2.7.
- **The route model gives a detour no benefit of its own** (no shared fleet, no stop that exists only because the shuttle ran), so a detour can never beat a line run on its own. We report that gap as the price of tying a line to a shuttle, not as a finding.
- **The audits were done by AI agents**, and the same assistant helped write parts of the code, so they are not fully independent. A human still has to read the satellite imagery of the largest desert hexagons ([docs/desert-check.md](docs/desert-check.md)) and confirm the anchor coordinates.

---

## Documents

| Document | What it holds |
|---|---|
| [reports/report.md](reports/report.md) / [rapport.md](reports/rapport.md) | Final report, English and French |
| [docs/plan.md](docs/plan.md) | Plan of the week: approach, who does what, routes and how we judge them |
| [docs/spec.md](docs/spec.md) | Full method, beyond the datathon week |
| [docs/audit.md](docs/audit.md) | Method audit: 40 findings on the method |
| [docs/why-detour.md](docs/why-detour.md) | Does detouring the shuttles add anything over direct shuttles plus everyday lines? |
| [docs/pitch-routes.md](docs/pitch-routes.md) | Route results as told in the pitch |
| [docs/bus-data-check.md](docs/bus-data-check.md) | OpenStreetMap lines checked against the operator's list |
| [docs/desert-check.md](docs/desert-check.md) | Satellite check of the largest desert hexagons |
| [docs/team-rules.md](docs/team-rules.md) | Dates, data rules, Git |
| [docs/jury-criteria.md](docs/jury-criteria.md) | HCP's six evaluation criteria |

## Licence and credits

Code by team vastech for the HCP Datathon Data-Territoires 2026. Data © their owners: HCP (cite source and date), OpenStreetMap contributors (ODbL), GHSL / European Commission JRC (CC BY 4.0).
