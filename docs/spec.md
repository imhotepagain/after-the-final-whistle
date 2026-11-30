# P6: After the Final Whistle (La ligne d'après)

**Theme on the form:** *Urbanisation, habitat et mobilité*, with disparities and peri-urbanisation as secondary angles
**Shared frame:** [team-rules.md](team-rules.md) (calendar, roles, data rules, Git workflow)
**Status:** chosen. Team pre-selected by HCP on 6 Nov 2026. The kick-off visio is announced for the week of 9 Nov (it replaces the 2 Nov launch); HCP asks teams to start collecting data now. Keep the 4 Dec deliverable target until the visio confirms dates. Forum and final: 15 Dec, Tangier.
**Update 30 Nov:** 4 Dec is confirmed and nothing was built yet, so this week we follow the cut-down [plan.md](plan.md). This spec stays as the full method; what we cut goes in the report's limits. The script names in §5 are from the first layout: the current ones are in the README.

---

## 0. Form fields (ready to paste)

**Thématique choisie :** Urbanisation, habitat et mobilité

**Titre de projet :** AFTER THE FINAL WHISTLE : tracer les navettes du Mondial 2030 à Tanger pour desservir durablement les quartiers périurbains

**Résumé du projet :**
> Les navettes d'un grand événement disparaissent souvent avec lui. Nous proposons un outil d'aide à la décision qui trace les lignes de transport de la Coupe du monde 2030 à Tanger avec un double objectif : transporter les supporters les jours de match (stade, gare, aéroport, fan zone), puis desservir au quotidien les quartiers qui ont grandi sans bus. L'outil répartit la population du RGPH 2014 et 2024 sur les bâtiments vus par satellite, repère les « déserts de transport » par apprentissage non supervisé à partir du réseau de bus d'OpenStreetMap, et prévoit leur croissance jusqu'en 2030. Il compare ensuite des scénarios de tracés (liaison directe, détour par les quartiers périurbains, meilleur accès à une gare) et choisit, pour un budget donné, la meilleure combinaison entre efficacité le jour du match et héritage. Les données de fréquentation n'étant pas publiques, chaque hypothèse est testée sur une fourchette de valeurs : seuls les tracés qui restent les meilleurs dans la plupart des cas sont recommandés. Livrables : carte des déserts de transport, courbe de compromis entre jour de match et héritage, et tableau de bord interactif.

**Problématique / enjeu territorial :**
> Tanger, ville hôte du Mondial 2030, a grandi rapidement entre 2014 et 2024, surtout dans ses périphéries (Bni Makada, Charf-Mghogha, communes périurbaines de la préfecture de Tanger-Assilah). Notre hypothèse : le réseau de bus n'a pas suivi, un écart que les moyennes nationales, calculées à l'échelle de la ville, ne montrent pas. Comment tracer les navettes temporaires du Mondial pour qu'elles transportent les supporters en 2030, puis desservent au quotidien les quartiers qui ont grandi sans transport public ?

---

## 1. Problématique and hypothesis

**Problématique (FR):**
> Comment tracer les lignes de transport temporaires de la Coupe du monde 2030 à Tanger pour qu'elles servent aussi, après le tournoi, les quartiers périurbains qui ont grandi le plus vite sans transport public ?

**Hypothesis:** Tangier's peri-urban districts grew fast between 2014 and 2024, faster than the bus network. Shuttle lines planned only for match day (station → stadium, airport → stadium) leave nothing behind. A small detour through those districts costs fans a few minutes on match day and gives tens of thousands of residents a daily line afterwards. A few routes do much better than the direct ones on both objectives at once.

## 2. Why it's unusual

| The obvious version | This project |
|---|---|
| Plan event shuttles for match-day flows only | **Two objectives:** match-day capacity *and* daily service after the tournament, shown as a trade-off curve (Pareto front) |
| "Underserved areas" picked by hand | **Unsupervised clustering** finds the transport deserts from data: density, growth, walking time to a stop, deprivation |
| Ridership predicted from data nobody has | **Honest about missing data:** we measure *potential users* and *access*, and test every assumption over a range |
| One scenario, one answer | **Robustness score:** a route is recommended only if it stays on top in most assumption combinations |
| Population from a global grid | **Population from HCP totals**, spread over buildings seen by satellite and checked against HCP |

## 3. Territory and unit of analysis

- **Territory:** Tanger-Assilah prefecture: the city of Tangier and its peri-urban communes (confirm the list in the HCP code table).
- **Match-day anchors:** Grand Stade de Tanger, Tanger-Ville station (Al Boraq), Ibn Battouta airport, the main hotel areas, and a fan zone. The fan zone's 2030 location is unknown, so it's a scenario parameter.
- **Units:**
  - 100 m cell: population and walking access
  - H3 hexagon, resolution 8 (about 0.7 km²): the "neighbourhood" used for clustering
  - commune / arrondissement: the HCP join
  - candidate stop and candidate route: the decision units

## 4. Data inventory

| # | Source | Content | Access | Level | Period | Risk |
|---|---|---|---|---|---|---|
| H1 | HCP RGPH 2024 platform | Population, age groups, employed people, school enrolment | Platform, "Tableaux RGPH 2024" tab | Commune **and arrondissement** | 2024 | **Checked 7 Nov:** Bni Makada, Mghogha, Souani and Médina are listed as separate zones with full tables (e.g. Bni Makada: 567,326 residents) |
| H2 | HCP RGPH 2014 | Same, for growth 2014 → 2024 | HCP tables / ask at launch | Commune | 2014 | Boundary changes → crosswalk |
| H3 | HCP RGPH 2024 | Housing type, IPM, deprivation | Platform | Commune | 2024 | Low |
| H4 | HCP CEE 2024 | Establishments by sector and size class (job destinations) | CEE tab | Commune | 2024 | Size classes are ranges → midpoints |
| O1 | OpenStreetMap | Roads, footpaths, `route=bus` relations, `highway=bus_stop` | Geofabrik Morocco | Vector | Snapshot | **Bus-line coverage unknown** → day-1 check |
| O2 | Microsoft Global ML Building Footprints | Building footprints only: no height, no capture date | Public download, Tangier = quadkey `033112113` (12.7 MB) | Polygon | Imagery 2014–2024 | **Checked 7 Nov:** 130,822 buildings in the Tangier tile; `height = -1` for all |
| O3 | GHSL: built surface, height, volume, population | Built height `JRC/GHSL/P2023A/GHS_BUILT_H` (2018) and volume `GHS_BUILT_V` give the vertical dimension; population grid used only as a cross-check | GEE | 100 m | 2015–2025 | Low |
| O4 | Dynamic World | Yearly built-up share: **the growth label** (§6.6) | `GOOGLE/DYNAMICWORLD/V1` | 10 m | 2016– | Noisy class → annual median composites |
| O5 | ONCF timetables | Train arrivals at Tanger-Ville (Al Boraq and conventional lines) | oncf.ma | Station | Current | Low |
| O6 | City bus operator | Published list and maps of bus lines (to check OSM) | Operator website | Line | Current | No GTFS expected |
| O7 | CAN 2025 in Tangier | Press and official notes on match-day transport | Web | Event | Dec 2025–Jan 2026 | Thin documentation |
| A1 | Assumptions | Match-day and daily-use parameters (§6.4, §6.5) | This spec | — | — | Tested by sensitivity (§6.9) |
| F1 | Field counts (ours) | Passengers boarding at 4–5 stops, 2 time slots each | Team, on foot | Stop | 1 day in W3 | Counts only, no photos or personal data |

**Not available, and we say so:** Google Open Buildings (v3 and 2.5D Temporal; Morocco is not in its coverage list), official bus ridership, household car ownership by commune (not listed on the RGPH 2024 platform; recheck the data handed over on 2 Nov), and the official 2030 transport plan.

## 5. Pipeline

```mermaid
flowchart LR
  H["HCP population 2014 + 2024"] --> POP["Population per 100 m cell"]
  B["MS footprints + GHSL volume + Dynamic World"] --> POP
  OSM["OSM roads + bus lines + stops"] --> NET["Walk + bus network"]
  ONCF["ONCF timetables"] --> NET
  POP --> FEAT["Features per H3 neighbourhood"]
  NET --> FEAT
  IPM["HCP IPM + housing"] --> FEAT
  FEAT --> CLU["Clustering: transport deserts"]
  B --> GROW["Growth model to 2030"]
  H --> GROW
  CLU --> STOPS["Candidate stops"]
  ANCH["Stadium, station, airport, fan zone"] --> ROUTES["Candidate routes"]
  STOPS --> ROUTES
  ROUTES --> MD["Match-day model"]
  ROUTES --> DAY["Daily potential users"]
  GROW --> DAY
  A["Assumptions (ranges)"] --> MD
  A --> DAY
  MD --> OPT["Two-objective optimisation under budget"]
  DAY --> OPT
  OPT --> SENS["Sensitivity: rank stability"]
  F["Field counts"] --> CHK["Sanity check"]
  DAY --> CHK
  SENS --> OUT["Ranked routes + Pareto chart + dashboard"]
```

| Stage | Script | Output |
|---|---|---|
| 1. HCP tables | `ingest/hcp.py` | `hcp_units.parquet`: population 2014/2024, age, employed, enrolment, IPM per commune (and arrondissement if available) |
| 2. Buildings | `ingest/buildings.py` | Per 100 m cell: footprint area (Microsoft), built height and volume (GHSL), yearly built share 2016–2025 (Dynamic World) |
| 3. Population cells | `features/population.py` | `pop_cells.parquet`: HCP totals spread over building volume |
| 4. Network | `features/network.py` | Walk graph + bus graph (OSM lines, assumed headways) + train access |
| 5. Neighbourhood features | `features/hex.py` | Per H3 cell: density, building growth, walk time to stop, lines within 500 m, IPM, distance to centre |
| 6. Clustering | `model/deserts.py` | Cluster label per hexagon + stability score |
| 7. Growth | `model/growth.py` | Population 2030 per hexagon (low / mid / high) |
| 8. Stops and routes | `model/candidates.py` | Candidate stops (weighted k-medoids) and 20–40 candidate routes between anchors |
| 9. Match day | `model/matchday.py` | Buses needed and fan travel time per route, per assumption set |
| 10. Daily use | `model/daily.py` | Potential users and jobs reachable per route |
| 11. Optimisation | `model/optimise.py` | Pareto front and best route set under budget |
| 12. Sensitivity | `model/sensitivity.py` | Rank stability over the full assumption grid |
| 13. Viz | `viz/app.py` | Deserts map, proposed lines, Pareto chart, assumption sliders |

**Extra libraries** (all in `pyproject.toml`): `h3`, `osmnx`, `pandana` (fast walking access), HDBSCAN (in `scikit-learn`), `ortools` (optimisation). `r5py` only if a synthetic GTFS is built (needs Java).

## 6. Methods

### 6.1 Population at 100 m

- Spread each HCP unit's 2024 population over its 100 m cells in proportion to residential building volume: Microsoft footprint area in the cell × GHSL mean built height (`GHS_BUILT_H`, 2018). `GHS_BUILT_V` alone is the alternative weight, reported as a sensitivity. Cells inside OSM `landuse=industrial|commercial` get zero weight. Re-aggregating gives the HCP totals back by construction.
- **Validation:** if HCP publishes Tangier by arrondissement, spread the *city* total, then compare predicted arrondissement totals with HCP's. Report the error per arrondissement. If not, compare with GHS-POP as a sanity check only.

### 6.2 Transport deserts (unsupervised)

- **Features per H3 hexagon (standardised):**
  - population density
  - building growth 2016 → 2023
  - walking time to the nearest bus stop
  - number of bus lines within 500 m
  - IPM of the commune
  - distance to the city centre
- **Algorithm:** k-means with k = 3 to 6, chosen by silhouette score. HDBSCAN as a robustness check.
- **Stability:** bootstrap the hexagons 200 times; clusters must agree (adjusted Rand index ≥ 0.7).
- **Naming:** each cluster is named from its average profile. The "desert" cluster is high density or fast growth with poor bus access.
- **Sense check:** 10 desert hexagons inspected on imagery and against the operator's line maps.

### 6.3 Candidate stops and routes

- **Stops:** weighted k-medoids on desert-cluster cells (weight = population), snapped to roads. Plus fixed anchors: stadium, station, airport, fan zone.
- **Routes:** between each pair of anchors, the direct route plus detours through 1–3 desert stops. A detour adds at most +10 min (tested at +5 and +15), giving 20–40 candidates.

### 6.4 Match-day model (assumptions as ranges)

| Parameter | Low | Mid | High | Basis |
|---|---|---|---|---|
| Fans per match | stadium capacity | | | Official capacity, to confirm |
| Share using shuttles | 20% | 40% | 60% | No official figure; tested |
| Arrival window before kickoff | 3 h | | 2 h | Standard event-planning rule |
| Origin split (station / airport / hotels / fan zone) | split 1 | split 2 | split 3 | Scenarios |
| Bus capacity (passengers) | 80 | | 150 | Standard vs articulated bus |
| Bus speed on match day | 12 km/h | 18 km/h | | Congestion range |

**Per route:** peak flow = fans × shuttle share × origin share ÷ window. Buses needed = peak flow × round-trip time ÷ bus capacity. Fan travel time = in-vehicle time + half the headway.

### 6.5 Daily potential users

> **Potential users(route)** = Σ cells within W minutes' walk of a stop × population 2030 × share without a car × (employed share + enrolled share)

| Parameter | Values | Basis |
|---|---|---|
| Walking threshold W | 5 / 7 / 10 min | Usual 400–800 m catchment |
| Share without a car | 50% / 65% / 80% | No HCP figure listed; replace if 2 Nov data has it |
| Employed and enrolled shares | from HCP | RGPH 2024, per commune |
| Bus speed, normal day | 15 / 20 km/h | Range |

Also reported: **jobs reachable within 45 min** by bus (CEE 2024 establishments and industrial zones), before and after the route.

### 6.6 Growth to 2030 (supervised)

- Tangier has too few communes to train a commune-level model, so the **label is built-up growth per hexagon** from Dynamic World: the change in the share of pixels classed as built in the annual median composite (a pixel counts as new only if built two years running, to absorb class noise).
- **Training:** features measured in 2016 predict growth 2016 → 2020.
- **Testing:** predict 2020 → 2024 from 2020 features (temporal holdout).
- **Features:** distance to centre and main roads, slope, free buildable land, current density, growth in neighbouring hexagons.
- **Models:** LightGBM vs a linear baseline, with spatial block cross-validation. The model must beat the "same growth as last period" baseline.
- **HCP check:** summed predicted growth per commune vs the RGPH 2014 → 2024 change.
- **2030:** low / mid / high from the prediction interval.

### 6.7 Two-objective optimisation

- **Decision:** choose a set of routes from the candidates.
- **Objective 1:** carry the match-day peak with the lowest fan travel time.
- **Objective 2:** maximise daily potential users after the tournament.
- **Constraints:**
  - fleet size and total kilometres (budget)
  - every anchor served
  - maximum detour
- **Method:** integer programme (OR-Tools / PuLP) solved with the ε-constraint method, which gives the **Pareto front**. Costs (per bus, per km) are stated as assumptions.

### 6.8 Equity

- Minutes gained per resident; Gini coefficient and Lorenz curve of those minutes.
- Share of gains going to the desert cluster and to the poorest communes (IPM).

### 6.9 Sensitivity (the core of the argument)

- Run stages 9–11 over the full assumption grid (about 100+ combinations).
- **Headline metric:** in what share of combinations each route stays in the top 3. Kendall's τ between rankings.
- **Rule:** a route is recommended only if it stays in the top 3 in **≥ 80%** of combinations.

### 6.10 Field check

- Count boardings at 4–5 stops in desert and non-desert areas, 2 time slots each.
- Compare the ranking of stops (observed boardings vs potential users) with Spearman correlation.
- With n = 5 this is a sanity check, reported as such, not a validation.

## 7. Validation summary

| What | Checked against | Pass |
|---|---|---|
| Population per cell | HCP arrondissement totals (if published) | Median error < 15% |
| Growth model | 2020 → 2023 holdout; HCP 2014 → 2024 change per commune | Beats naive baseline |
| Deserts clustering | Bootstrap stability; imagery and operator maps | ARI ≥ 0.7; 8 of 10 sense checks correct |
| OSM bus network | Operator's published line list | ≥ 70% of lines present (else digitise) |
| Route ranking | Full assumption grid | Top routes stable in ≥ 80% of combinations |
| Daily potential | Field boarding counts | Positive rank correlation (sanity only) |

## 8. Decision output and visuals

- **Headline:** "Route B costs fans about N minutes on match day and gives about M residents of underserved districts a daily line. It stays the best choice in X% of our assumption combinations."
- **Pareto chart:** match-day travel time vs residents served, with Routes A / B / C labelled.
- **Map:** transport-desert clusters, current bus lines, proposed routes.
- **Sliders:** shuttle share, budget, walking threshold. The ranking updates live.
- **Robustness card:** for each recommended route, the share of combinations where it stays top 3.
- **Users:** the city's urban transport authority, the local 2030 organising bodies, Tanger-Assilah prefecture and the Region.

## 9. Week-by-week tasks

| Week | DATA | GEO | STAT | VIZ |
|---|---|---|---|---|
| W1 (2–8 Nov) | Repo; HCP exports; **day-1 checks** (§12) | OSM bus lines vs operator list; digitise missing lines | Assumption table v1; boundary crosswalk | Style, base map |
| W2 (9–15 Nov) | Walk + bus network; travel times | MS footprints + GHSL height → population cells | Hexagon features; clustering v1 | Deserts map prototype |
| W3 (16–22 Nov) | Candidate routes | **Field counts** (1 day) | Growth model + holdout; match-day model → **mid-point** | Mid-point deck |
| W4 (23–29 Nov) | Optimisation; sensitivity grid | Route geometry polish | Equity metrics; robustness scores | Dashboard with sliders |
| W5 (30 Nov–4 Dec) | `make all` | Figures | Report: methods + limits | Report + slides → **submit 4 Dec** |
| W6 (5–14 Dec) | Backup demo video | — | Q&A prep: "where is your ridership data?" | 3 timed rehearsals |

## 10. Risks and fallbacks

| Risk | Likelihood | Fallback |
|---|---|---|
| Tangier bus lines incomplete in OSM | Medium | Digitise from the operator's published maps in W1–W2 (a few dozen lines) |
| RGPH 2014 not found by arrondissement | Low–Med | Growth check at commune level only (Tangier city as one unit) |
| Car ownership not available | High | Already a range in §6.5; replace if the 2 Nov data includes it |
| Dynamic World built-up change too noisy for yearly growth labels | Medium | Label growth on GHSL epochs 2015 → 2020 (5-year) instead of yearly |
| Fan zone and 2030 plans unknown | High | Treat fan-zone location as a scenario; show results for 2–3 options |
| Jury: "no ridership data" | High | Lead with it: access and potential, robust over ranges, plus field counts |
| Field counting issues | Low | Public stops only, counts only, no photos; skip if not allowed |

## 11. How it scores on each jury criterion

The six official criteria, in HCP's wording, are in [jury-criteria.md](jury-criteria.md).

| # | Official criterion | How P6 answers it |
|---|---|---|
| 1 | Pertinence et impact territorial | Tangier is a 2030 host city in TTA with fast peri-urban growth; the deserts are measured per neighbourhood; fits *Urbanisation, habitat et mobilité* |
| 2 | Rigueur méthodologique et cohérence | HCP-calibrated population, clustering stability, temporal holdout, sensitivity grid, field check (§7) |
| 3 | Originalité et caractère innovant | HCP census + satellite building growth + OSM network + unsupervised deserts + two-objective optimisation; "legacy-first" event planning |
| 4 | Faisabilité dans le cadre du Datathon | Public data only, each stage a separate module, a fallback for every data risk (§10), a working dashboard as the demo |
| 5 | Valeur ajoutée pour l'aide à la décision | A ranked set of shuttle routes with fan time, residents served and robustness, for the transport authority, 2030 bodies, prefecture and Region (§8); the method reuses for any host city |
| 6 | Qualité du livrable et du pitch final | Pareto chart plus a map where the lines move as sliders change; 3 timed rehearsals (§9) |

## 12. Day-1 go/no-go (2 Nov)

1. **OSM bus coverage:** share of the operator's lines present in OSM. Below 50% → plan two days of digitising in W1.
   *7 Nov, Overpass, Tangier bbox:* 99 `route=bus` relations (about 50 line refs, both directions; operator Alsa), 883 `highway=bus_stop` nodes. The `LI*` refs look like industrial-zone lines: confirm, as they matter for the jobs-reachable metric. **Still to do:** compare with Alsa's published line list.
2. **RGPH 2024 by arrondissement** for Tangier: **resolved 7 Nov: yes**, on the public platform (4 arrondissements). The validation in §6.1 is possible. Still to find: the 2014 figures by arrondissement (HCP's 2014 legal-population tables), for growth.
3. ~~Open Buildings Temporal covers Tangier~~ **Resolved 7 Nov: it doesn't** (Morocco is outside Google Open Buildings). Switched to Microsoft footprints + GHSL height/volume + Dynamic World (§4, §6.1, §6.6).
4. **Stadium capacity** and the station / airport locations confirmed from official sources.

None of these kills the project; each picks a fallback.

## 13. What to show at the 23 Nov mid-point

1. Transport-desert map with cluster profiles and stability score.
2. Population-cell validation result.
3. Growth model holdout score vs baseline.
4. Match-day model for Routes A / B / C under the mid assumptions.
