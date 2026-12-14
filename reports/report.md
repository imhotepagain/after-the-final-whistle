# After the Final Whistle

**Who in Tangier lives far from a formal bus stop, and could World Cup 2030 shuttle routes be kept as everyday lines for them?**

Team vastech. Datathon Data-Territoires 2026 (HCP), theme *Urbanisation, habitat et mobilité*. Final report, 8 December 2026. References to the repository updated on 13 December 2026, when its pull requests were merged; no number or figure is changed. Route results added on 14 December 2026, after the hand-in (Summary, sections 3.5, 6, 7 and 8); the diagnosis of sections 1 to 5 is unchanged.

Repository: github.com/imhotepagain/after-the-final-whistle

## Summary

We put HCP's 2024 census population of Tangier's seven zones (1,395,900 residents) on a 100 m grid and measured, along the walking network of OpenStreetMap, how long each resident walks to the nearest formal bus stop.

- **On the 2030 stop table** (today's mapped stops, plus line 19 as drawn from the 2018-2019 line study, plus the planned rapid-bus stations), **74,972 residents (5.4%) live more than 10 minutes' walk from a stop**. On today's mapped stops alone the figure is 80,792 (5.8%).
- The figure depends on choices we made, and we report each value: 98,050 (7.0%) if stops served only by regional or industrial lines are left out; 199,367 (14.3%) under a second population pattern; about 105,000 and 57,000 at walking speeds of 4 and 5 km/h.
- Gueznaia and Médina hold about the same number of these residents (24,770 and 23,581). Gueznaia has the highest share on the main grid (27.9%), but which zone comes first changes with the method.
- A written rule, fixed before any result, finds 7 groups of neighbouring hexagons where most residents are far from a stop. They hold 30,905 residents beyond 10 minutes (36,046 residents in all): **41.2% of all residents beyond 10 minutes, under half with our rule as fixed** (58.7% if a hexagon counted as far at 40% instead of 50%; 56.5% with the other stop definition).
- **Routes, run after the hand-in (13 and 14 December, section 6).** In the 28 cases that change one assumption at a time, no detour could be chosen at all: the fleet limit or the per-route limits removed every one first, so these cases do not test the idea. In 8 joint cases (10% spare buses with each uptake and each timing rule), one detour is chosen in 15 of 72 solves, always the same one (in 7 before we corrected, on 14 December, how detours are timed; section 6). Our model cannot show a gain from detouring: it gives a detour nothing that a line run on its own would not also give, so lines tied to detours can never net more than lines chosen freely. What the data show is narrower. At the lowest measured uptake and the headline timing, every one of the 37 detours costs fans more minutes than its line saves residents over 30 days and over one year. Over 5 years the line of one detour saves residents 105,428 person-minutes more than the detour costs fans (13.3 extra minutes per fan; the fans' minutes are paid back after 4.3 years). The direct route from the same pick-up point with a line on it gives 157,031, so our programme does not allow this detour there. This number exists only since the correction of 14 December, made after the results were seen (before it: -186,926). We found no case in which detouring gives more than lines run without it, and our model could not have found one on minutes alone. Changes to today's network chosen by the same programme net 470,844 person-minutes a year at the lowest measured uptake (1,290 a day for the whole city), for 2% more bus-km. About half of it (229,173) comes from its two reroutes, almost all from that of line LI9, which our tables cost at no bus-km and no loss to today's passengers; without the reroutes the set nets 241,671.

## 1. Problem

The free shuttles of a large event usually stop when the event ends. Tangier will host World Cup 2030 matches at the Grand Stade, and in 2025 the city already ran free shuttles from several pick-up points to the stadium. Meanwhile some residents live far from any formal bus stop.

We ask two questions. First, a diagnosis: who lives far from a formal bus stop, and where? Second, a test: could a match-day shuttle be detoured through those districts, then kept after the tournament as an everyday line, and would that be worth what it costs fans and the city? The answer "no detour is worth its cost" is a valid result, and the method is built so that it can give it. The baseline, the direct shuttle and today's network, is scored like any other option.

We measure formal bus access only: the walk to a mapped stop of a line. We do not measure how often buses come, and the data hold no grand or petit taxis, which carry many trips in Tangier.

## 2. Data

| Source | What we use | Licence |
|---|---|---|
| HCP, RGPH 2024 | Population of the 7 study zones, total 1,395,900; zone rates of illiteracy, unemployment and slum housing | HCP, cite source and date |
| GHSL GHS-POP 2020, 100 m (JRC) | Where people live inside each zone (the spatial pattern only) | CC BY 4.0 |
| GHSL GHS-BUILT-S 2015 and 2020 (JRC) | Built-up growth per hexagon | CC BY 4.0 |
| OpenStreetMap (pulled 30 Nov 2026) | Bus stops, bus routes, walking and driving networks, industrial land, zone outlines | ODbL |
| TrackBest line study of Tangier (2024); 2018-2019 line 19 study | Line list, passengers per line, minutes between buses; the path of line 19 | Published studies, cited |
| FIFA 2030 bid evaluation report (Nov 2024) | Stadium capacity, 75,600 seats (gross) | Cited |

**HCP 2024 scaling.** GHS-POP gives a population pattern on a 100 m grid; HCP gives the counts. In each zone we keep the GHS-POP pattern, set cells on OpenStreetMap industrial land to zero, and scale the cells so that they add up exactly to HCP's 2024 population of that zone. The scaling matters: GHS-POP's own totals differ from HCP's by -51.9% in Gueznaia to +57.5% in Laaouama (`population_check.csv`). Every zone total in our tables equals HCP's figure, and the seven add up to 1,395,900.

**The 2030 stop table.** OpenStreetMap holds 963 bus stops. Ticket 19 adds two planned changes: line 19, drawn from the 2018-2019 study (21.6 km against the study's 21.1 km, 55 stops), and the planned rapid-bus line, drawn as a 20.7 km corridor with 42 stations about every 500 m. The table has 1,060 stops. We use two stop definitions:

- **all stops**: every stop on a line, 1,036 (939 from OpenStreetMap);
- **without regional and industrial lines**: stops served only by regional or industrial lines left out, 772 (675 from OpenStreetMap).

The 24 mapped stops attached to no line are not counted. The 2030 table is the cautious choice: it adds stops and so lowers the number of residents far from a stop. Statements about today use today's mapped stops only.

**OpenStreetMap routes.** Of 99 mapped routes, 84 are one unbroken path, 10 were repaired by filling gaps with the shortest road path (longest gap 2.65 km), and 5 are marked incomplete and are never extended or rerouted (ticket 19).

![The 2030 bus network](figures/bus_network_2030.png)

*Figure 1. The 2030 network used for walking times: today's mapped lines, line 19 as drawn from the 2018-2019 study, and our approximation of the planned rapid-bus corridor. Source: `figures/bus_network_2030.png`, on `main` (ticket 19, PR #33), script `scripts/03b_bus_network_2030.py`.*

## 3. Method

### 3.1 Population grid

The grid has 100 m cells over the seven zones. Each cell carries HCP 2024 residents spread by the GHS-POP pattern, as described above. Zone totals are always taken from the cells, never from coarser units.

![Population grid](figures/population.png)

*Figure 2. Residents per km² on the 100 m grid, HCP 2024 totals spread by the GHS-POP 2020 pattern. Source: `figures/population.png` on `origin/main` (population grid, PR #24), script `scripts/03_population_grid.py`.*

### 3.2 Walking time to a stop

For every cell we compute the shortest walk along the OpenStreetMap walking network to the nearest stop of each definition, at 4.5 km/h (75 m a minute, set in `config/assumptions.yaml`). Ten minutes is therefore 750 m on the street network, the generous end of the usual 400 to 800 m catchment. "Beyond" is strict: more than 10 minutes. We report 5, 10 and 15 minutes.

Two rules handle edge cases, and both only shorten walks. A cell further than 300 m from any street (706 residents, 0.05%) is timed on the straight line × 1.3 and counted apart. A cell that contains a stop takes the shorter of its network walk and the straight line to that stop × 1.3; this shortens 539 cells holding 68,303 residents, of whom 52 had been beyond 10 minutes.

### 3.3 Hexagons

For description and for routes we group cells into H3 hexagons at resolution 8 (about 0.7 km²): 500 hexagons over the zones, 367 of them with residents, whose populations add up to 1,395,900. Each holds the mean walking time of its residents, the number of lines with a stop within 500 m of its centre (today's stops), density, distance to the city centre and built-up growth 2015-2020. A hexagon is given the zone holding most of its residents; 89 hexagons straddle zones, so 76,787 residents (5.5%) sit in a hexagon labelled with a neighbouring zone; Souani is the most affected (34,568 of its 110,723 residents). Every access figure below is a count of residents; hexagon counts appear only to describe the rule, always next to the residents they hold.

### 3.4 Deserts by a written rule

The audit of the method (section 7) found that the first desert definition, by k-means clusters, mostly redrew the zones and fixed the number of deserts in advance. The definition was rewritten before it was run. The rule is fixed in `config/assumptions.yaml`:

1. a hexagon is **far** when at least half of its residents are more than 10 minutes' walk from a stop (2030 table, all stops);
2. far hexagons that share an edge form a group;
3. a group is a **transport desert** when it holds at least 1,000 residents beyond 10 minutes.

Zero groups is an allowed result. The rule is also run at 5 and 15 minutes, with 500 and 2,000 residents, with the other stop definition, and with Gueznaia never far.

**k-means only describes.** We cluster the 351 hexagons with at least one resident on five standardised features (density, built-up growth, walking time, lines within 500 m, distance to the centre). The three zone rates are not inputs, because they hold one value per zone. The silhouette score picks k = 4 (0.367, against 0.272 to 0.344 for k = 3, 5 and 6). Agreement between clusters and zones (adjusted Rand index) is 0.047, against 0.487 when the zone rates are added, which confirms that the rates were drawing the zones. Over 200 bootstrap resamples the mean adjusted Rand index is 0.825 (0.54 at the 5th percentile); the fastest-growing type has 19 hexagons and 5,687 residents (0.4%), so we do not conclude that fast-growing districts are the deserts. The clusters name neighbourhood types; they do not name deserts.

### 3.5 Routes

The route method follows `docs/plan.md` §6 and the team leader's rulings of 8 December, written after the audit.

**Two lives of a route.** On match day fans board at one of 7 pick-up points (Tanger-Ville station, Corniche, Place de la Ligue arabe, Place Faro, route de Rabat car park, Merkala, and the airport, our addition) and ride nonstop to the stadium, so a detour costs them riding time only. After the tournament the same path can run as an everyday line with stops.

**Candidates** (ticket 10). For each pick-up point: the direct path (the baseline, what the city ran in 2025), and detours through 1 to 3 via-points, run on the way in only or both ways. Via-points are each desert group's centre and its most populated hexagons. Everyday lines, extensions of existing lines, reroutes and separate lines start and end only at allowed ends chosen by a written rule (existing terminals, mapped roundabouts large enough for a 12 m bus to turn, pick-up points, the stadium) on streets a bus can use. Paths come from shortest paths on the driving network, with street variants added. The generator does not rank or choose.

**Scores.** Match day (ticket 11): fans at each point = capacity × shuttle share × the origin split, shared equally among the points of a group; extra minutes per fan against the fastest direct path under the same timing rule, so no extra minute is negative; extra buses and bus-km. Everyday (ticket 12): journey time door to destination (city centre, station, job zones), walk + half the wait + ride, at most one change, before and after, capped per trip; today's frequencies from the line study; uptake measured on today's lines as passengers ÷ residents within 10 minutes' walk of their stops, used as a low, middle and high value.

**Criteria.** One objective, net person-minutes: uptake × horizon × residents' minutes saved per day − fans' minutes lost − today's passengers' minutes lost on reroutes. Limits: extra minutes per fan of 5, 10 or 15 (each reported); "justified by today's residents" (with zero growth, a detour's net minutes exceed those of the direct route at the same point); fleet after the match; everyday budget; terminal space; road suitability. Reported, never added into the score: jobs and services within reach, who gains, operating cost, duplication with existing lines, stability.

**The programme** (ticket 13, corrected after the audit). The match-day pattern x[r] (exactly one per pick-up point) is separate from z[l], "everyday line l runs after the tournament", and the residents' saving is credited only through z. A direct route is never removed by a limit. Five levels are solved and shown side by side:

1. **usual**: every shuttle direct, no everyday line; 0 by definition and always feasible. This is the baseline.
2. **Run A**: shuttle detours and the everyday lines they become.
3. **direct shuttles plus the same lines**: every shuttle direct, with everyday lines chosen from the same candidates but not tied to a shuttle path. Run A minus this row is the price of tying a line to a shuttle path. It cannot be positive, by construction: a line can always run without detouring the shuttle.
4. **Run B**: direct shuttles plus separate lines, extensions and reroutes, and Run A's lines run separately. It is called a ceiling only if the check "Run B ≥ level 3" passes.
5. Run A's gain over the usual approach, split into what its lines save and what its detours cost fans.

Each detour cap (5, 10, 15 minutes) and horizon (30, 365, 1,825 days) is solved at the low uptake. Stability is tested in 28 cases that change one assumption at a time, and in 8 joint cases added after the audit (10% spare buses with each uptake and each timing rule), reported apart. For every solve the script counts the detours available to choose: within the cap, justified by today's residents, and fitting the fleet. When none is picked and none was available, it prints "no detour is picked, and none could be chosen under these limits".

## 4. Results: walking access

All figures in this section are on the 2030 stop table unless the row says otherwise.

| Case (beyond 10 minutes' walk) | All stops | Without regional and industrial lines |
|---|---|---|
| **Main case**: 2030 stop table, GHS-POP pattern, 4.5 km/h | **74,972 (5.4%)** | **98,050 (7.0%)** |
| Today's mapped stops only (no line 19, no rapid bus) | 80,792 (5.8%) | 119,671 (8.6%) |
| Six zones without Gueznaia (share of their residents) | 50,202 (3.8%) | 55,864 (4.3%) |
| Second population pattern: each zone's total spread evenly over its inhabited, non-industrial cells | 199,367 (14.3%) | 244,055 (17.5%) |
| Straight line × 1.45 instead of the street network | 72,743 (5.2%) | 95,848 (6.9%) |
| Walking speed 4 km/h (auditor's count) | 105,040 (7.5%) | 127,915 (9.2%) |
| Walking speed 5 km/h (auditor's count) | 56,949 (4.1%) | 80,020 (5.7%) |
| Beyond 5 minutes | 458,949 (32.9%) | 478,419 (34.3%) |
| Beyond 15 minutes | 21,481 (1.5%) | 43,692 (3.1%) |

*Source: `access_sensitivity.csv` and `access_by_zone.csv` (ticket 06, script `scripts/04_walk_access.py`, PR #34, on `main`).*

Within 10 minutes plus beyond 10 minutes equals HCP's population in every zone. The second population pattern is a deliberately pessimistic pattern, not a maximum: other even spreads give higher counts (214,548 if industrial cells are kept, auditor's count). It shows how much the answer rests on where GHS-POP places people inside each zone.

**By zone** (beyond 10 minutes, 2030 stop table):

| Zone | Residents (HCP 2024) | All stops | Without regional and industrial lines |
|---|---|---|---|
| Gueznaia | 88,673 | 24,770 (27.9%) | 42,186 (47.6%) |
| Médina | 342,492 | 23,581 (6.9%) | 23,646 (6.9%) |
| Bni Makada | 567,326 | 12,630 (2.2%) | 12,630 (2.2%) |
| Mghogha | 252,177 | 9,573 (3.8%) | 9,768 (3.9%) |
| Al Bahraoyine | 15,457 | 2,944 (19.0%) | 7,235 (46.8%) |
| Laaouama | 19,052 | 1,268 (6.7%) | 2,378 (12.5%) |
| Souani | 110,723 | 207 (0.2%) | 207 (0.2%) |
| **Total** | **1,395,900** | **74,972 (5.4%)** | **98,050 (7.0%)** |

*Source: `access_by_zone.csv` (ticket 06).*

Read with care:

- With all stops, Gueznaia and Médina hold about the same number of residents beyond 10 minutes (24,770 and 23,581), and Gueznaia has the highest share (27.9%). With the other stop definition Gueznaia holds the most (42,186), and Gueznaia and Al Bahraoyine have about the same share (47.6% and 46.8%).
- The order changes with the method. By straight line × 1.45, Médina holds more than Gueznaia (22,477 against 18,758). Under the second population pattern Médina holds about twice as many as Gueznaia, and Al Bahraoyine has the highest share.
- Gueznaia's share is high, but most residents far from a stop live elsewhere: 50,202 of the 74,972 are outside it.

**The 2030 additions change walking access little.** Line 19 and the rapid-bus line lower the count from 80,792 to 74,972 (all stops). By straight line, 228,072 residents live within 500 m of a rapid-bus station, but only 3,782 of them are not already within 500 m of today's stops; together with line 19 the two bring 4,435 more residents within 500 m of a stop (0.3%). Both run along roads that already have stops. This counts where stops are, not how often or how fast buses run, so it does not measure what the rapid-bus line changes for passengers.

![Walking access on the 2030 stop table](figures/walk_access.png)

*Figure 3. Walking time from each 100 m cell to the nearest stop on the 2030 stop table (today's mapped stops + line 19 as drawn + planned rapid-bus stations). Left: all stops. Middle, labelled "urban": without stops served only by regional or industrial lines. Right: share of each zone's residents beyond 10 minutes. The right panel shows the main case only; the order of zones changes with the method (section 4). Source: `figures/walk_access.png` (ticket 06, PR #34, on `main`).*

## 5. Results: transport deserts

Under the written rule, 135 hexagons are far. Seven groups pass the 1,000-resident floor: 42 hexagons holding 36,046 residents, of whom 30,905 (85.7%) are beyond 10 minutes. These 30,905 are **41.2% of all residents beyond 10 minutes**. The other 44,067 residents beyond 10 minutes live in scattered cells or small groups outside any desert. Under the rule as fixed, a route aimed only at the desert groups passes near at most 41.2% of the residents far from a stop.

| Group | Zone | Hexagons | Residents | Beyond 10 minutes |
|---|---|---|---|---|
| D1 | Gueznaia | 6 | 18,743 | 15,529 |
| D2 | Bni Makada | 1 | 5,975 | 4,983 |
| D4 | Mghogha | 7 | 3,617 | 3,059 |
| D3 | Gueznaia | 16 | 3,397 | 3,393 |
| D6 | Gueznaia | 7 | 1,691 | 1,319 |
| D5 | Médina | 4 | 1,347 | 1,347 |
| D7 | Médina | 1 | 1,276 | 1,276 |
| **All 7** | | **42** | **36,046** | **30,905** |

*Source: `desert_centres.parquet` and `cluster_diagnostics.csv` (ticket 08, script `scripts/06_deserts.py`, PR #36, on `main`). Zones as given in that table.*

Three of the seven groups and 23,831 of the 36,046 residents are in Gueznaia. With Gueznaia's hexagons never counted as far, 4 groups remain, holding 12,215 residents, of whom 10,664 are beyond 10 minutes: 14.2% of all residents beyond 10 minutes, or 21.1% of those who live outside Gueznaia's hexagons. Médina has 23,581 residents beyond 10 minutes, but only 2,623 of them are in a desert group.

**The rule's own judgement values** (number of groups, and the share of all residents beyond the threshold who live in a desert group):

| Stops, threshold | ≥ 500 far residents | ≥ 1,000 (main) | ≥ 2,000 |
|---|---|---|---|
| All stops, 5 min | 12 groups, 39.8% | 11 groups, 39.7% | 9 groups, 39.0% |
| All stops, 10 min | 11 groups, 45.5% | **7 groups, 41.2%** | 4 groups, 36.0% |
| All stops, 15 min | 4 groups, 40.1% | 3 groups, 36.4% | 2 groups, 30.6% |
| Without regional and industrial lines, 10 min | 10 groups, 58.4% | 8 groups, 56.5% | 5 groups, 52.2% |
| Without regional and industrial lines, 15 min | 6 groups, 72.5% | 5 groups, 70.7% | 3 groups, 64.8% |

*Source: `cluster_diagnostics.csv` (ticket 08).*

With all stops and the 50% line, the share stays between 30.6% and 45.5% across the thresholds and floors we ran. It is not stable under the other choices. The 50% line was fixed before any result; the other lines, in our tables since 12 December, give 58.7% at a 40% line (8 groups, 63,957 residents, 43,980 beyond 10 minutes) and 40.2% at a 60% line. Two hexagons in Médina with 45% of their residents beyond 10 minutes (10,333 such residents) fall just under the line. Without stops served only by regional or industrial lines the share is 52.2% to 58.4% at 10 minutes and 64.8% to 72.5% at 15 minutes, because Gueznaia (180 to 68 stops) and Laaouama (93 to 30) then lose most of their stops and Al Bahraoyine 20 of its 47.

The desert groups are thinly populated outskirts (1,164 residents per km² on average), not dense districts. Half of the desert residents beyond 10 minutes (15,573 of 30,905) are between 10 and 15 minutes from a stop.

**Neighbourhood types.** The four k-means types hold 1,054,053, 326,102, 10,052 and 5,687 residents. They describe the city; they are not used to draw deserts.

![Desert groups and neighbourhood types](figures/deserts_map.png)

*Figure 4. Desert groups D1 to D7 under the written rule (hatched), over the four k-means neighbourhood types (colours, a description only). Numbers 1 to 5 are the hexagons chosen for an imagery check. The figure's legend says 'checked'; the check has not been done yet (section 7). Lines and stops drawn are today's network; the rule uses the 2030 stops. Source: `figures/deserts_map.png` (ticket 09, script `scripts/06b_deserts_map.py`, PR #37, on `main`, where the legend was corrected on 12 December).*

## 6. Routes

The route settings of section 3.5 were fixed in `config/assumptions.yaml` (8 December, commit `db19d36`; on `main` as `63a2195`) before any route was scored: every cap, range and judgement value, with its basis, and the value of each used for headline sentences.

<!-- ROUTES-RESULTS -->

**What was run.** Tickets 10 to 13 were run on the real tables on 13 and 14 December, after the hand-in. Ticket 10 gives 5,881 candidate lines. The base set holds 2,741 of them: 19 direct shuttles, 37 shuttle detours and 2,685 everyday candidates (new lines, extensions, reroutes and separate lines); the other 3,140 enter only the wider-set case. Ticket 13 solves the levels of section 3.5 in 28 one-at-a-time cases and 8 joint cases, each at three detour caps and three horizons: 324 solves per level. Each ticket is a draft pull request (#42 to #45) with its own bias audit; none is merged.

**Detours.** In the 28 one-at-a-time cases (252 solves) no detour was available to choose. In 26 of them there is no spare bus, and every detour needs more buses than its direct route. No candidate detour adds 5 minutes or less per fan in any case. In the two cases with spare buses, no detour is both within the cap and justified by today's residents. So these cases do not show that the programme weighed the detours and set them aside: the limits removed them first. They do not test the idea.

The 8 joint cases give 10% spare buses with each uptake (low, middle, high) and each timing rule (headline; main roads not timed faster; shuttles at 15 km/h). In their 72 solves, 28 detours were available to choose, in 15 solves, and a detour is chosen in all 15. It is always the same one (`sh_place_ligue_arabe_010`, through the centre of desert group 7). It adds 9.3 minutes per fan with shuttles at 15 km/h (chosen at the 10- and 15-minute caps), 11.0 with main roads not timed faster and 13.3 under the headline timing (15-minute cap only). It is chosen over 5 years, or over 1 year at the high uptake. At the low uptake it is chosen in 3 solves, under the two other timing rules. Under the headline timing it is chosen at the middle and high uptakes only: at the low uptake its own balance over 5 years is positive (105,428 person-minutes) but smaller than what the direct route from the same pick-up point gives with its strongest line (157,031), so the programme does not count it as justified.

**A correction to how detours are timed (14 December).** With main roads timed faster, the direct route took the fastest streets under that rule while each detour kept the streets that are fastest at one speed everywhere. Two of our audits had named this: the detours' extra minutes were an upper bound, which leans against them. Each detour now drives the fastest of the paths we hold through its own via-points, as the direct routes do (`scripts/07b_detour_paths.py`). No route, via-point, pick-up point or limit changes, and with one speed on every street every score is identical. The everyday lines were not rebuilt on the new streets (see the limits). Under the headline timing, the detours run on the way in only that fit the 15-minute cap go from 6 to 16 of 25. The detour above went from 19.4 to 13.3 extra minutes per fan, and its 5-year balance at the low uptake from -186,926 to +105,428 person-minutes. Before the correction a detour was chosen in 7 of the 72 joint solves; after it, in 15. Table 1, the 28 one-at-a-time cases and every Run B number are unchanged. We made this correction after seeing the results, and it moves toward our own idea; both versions are in the repository (branch `routes-report` before, `detour-timing` after).

Where a detour is chosen, Run A still nets less than direct shuttles with lines chosen freely. With main roads not timed faster, low uptake and 5 years: Run A 252,738 person-minutes (residents save 775,122, fans lose 522,384); level 3 nets 1,215,022 and Run B 2,354,218. Over the 15 solves, Run A nets 21% to 62% of level 3. This holds by construction, as section 3.5 says, so it is not a finding. So this comparison does not test the idea either; the test is the detour's own balance, in the next paragraph.

In this model a detour is chosen only when three things hold together: spare buses for it (6 to 9 more buses than the direct shuttles need, for example 348.3 against 339.5 under the headline timing, against 280 bought), fans who accept the minutes it adds, and enough residents using its line for long enough. Under the headline timing the detour nearest to paying back adds 13.3 minutes per fan. Over 5 years its line saves residents more than the detour costs fans at every measured uptake (by 105,428 person-minutes at the low uptake, the fans' minutes being paid back after 4.3 years). With main roads not timed faster, where nothing depends on the correction, the same balance is 214,560. Over 1 year it is short at the low uptake (by 484,127) and at the middle one (by 163,789), and ahead at the high one (by 833,481). Over 30 days no detour pays back in any case.

*Table 1. Headline case (low uptake 0.20%, no growth, no spare bus, budget 2% of today's bus-km). Net person-minutes against the usual approach; the same at every detour cap.*

| Level | 30 days | 1 year | 5 years | Bus-km a year |
|---|---|---|---|---|
| Usual approach (baseline) | 0 | 0 | 0 | 0 |
| Run A: all shuttles direct, lines on their paths | 5,164 | 62,828 | 314,138 | 387,476 |
| Direct shuttles, lines chosen freely (level 3) | 19,973 | 243,004 | 1,215,022 | 428,204 |
| Run B: direct shuttles, changes to today's network (ceiling) | 38,699 | 470,844 | 2,354,218 | 431,670 |

*Source: `run_a_vs_run_b.csv` (ticket 13, `scripts/10_stress_test.py`, PR #45). Run A minus level 3 is -14,809, -180,177 and -900,884: the price of tying a line to a shuttle path. If Run A's lines stop after the tournament it nets 0. Run A's 5,164 over 30 days is 172 person-minutes a day. Run B charges every longer journey in full; read otherwise, its 30-day value is 38,763 or 40,878.*

**What Run B chooses.** Run B chooses changes to today's network among the 2,685 everyday candidates. The headline budget is 2% of today's 21,720,016 bus-km a year. The 5% and 10% rows are two of the stability cases, not a recommendation.

*Table 2. Run B at three budgets: one year, low uptake, no growth.*

| Budget | Changes chosen | Net person-minutes a year | Bus-km a year | Net minutes per bus-km |
|---|---|---|---|---|
| 2% (headline) | 4: 2 new lines; reroutes of L13 and LI9 | 470,844 | 431,670 | 1.09 |
| 5% | 7: 3 new lines; extensions of L2, L6, L7; reroute of LI9 | 638,348 | 1,073,807 | 0.59 |
| 10% | 10: 4 new lines; extensions of L2, L6, L7, L10, L20; reroute of LI9 | 818,049 | 2,169,685 | 0.38 |

*Source: `chosen_sets.csv` and `network_effect.csv` (`scripts/11_network_effect.py`). 470,844 a year is 1,290 person-minutes a day for the whole city.*

At the 2% budget all 431,670 bus-km are those of the two new lines. The reroute of LI9 is costed at 0 bus-km and gives about half of the 470,844 net minutes; the reroute of L13 gives 42 person-minutes a year for 30 residents and is chosen only because it costs nothing in the model. Without the two reroutes the set nets 241,671, or 0.56 minutes per bus-km (523,614 at 5% and 701,554 at 10%). The three sets are not nested: only the reroute of LI9 is in all three, and the new lines of the 2% set are in neither of the others. This is why some counts below fall as the budget rises. Each added bus-km brings less: 0.26 net minutes from 2% to 5%, 0.16 from 5% to 10%.

Who gains: residents living in squares where the average trip gets shorter by at least the given minutes (all residents / those more than 10 minutes' walk from a stop today / those in the desert groups).

| Trip shorter by | 2% (4 changes) | 5% (7 changes) | 10% (10 changes) |
|---|---|---|---|
| more than 0 min | 340,005 / 40,369 / 17,476 | 540,588 / 54,622 / 28,981 | 1,019,863 / 61,381 / 29,615 |
| 0.5 min or more | 229,518 / 33,672 / 12,693 | 282,553 / 38,222 / 14,027 | 372,709 / 41,622 / 14,465 |
| 1 min or more | 129,933 / 30,241 / 10,740 | 149,742 / 33,882 / 11,578 | 172,914 / 36,401 / 11,930 |
| 2 min or more | 32,861 / 22,249 / 8,753 | 65,061 / 27,205 / 10,045 | 80,413 / 31,765 / 10,099 |
| 5 min or more | 4,537 / 4,225 / 1,705 | 5,690 / 4,317 / 2,414 | 7,299 / 3,268 / 1,056 |

*Source: `network_effect.csv`. Out of 1,395,900 residents, 74,972 far from a stop and 36,046 in the desert groups. Only the 2% column is the headline case; the other two are stability cases.*

The savings are small. Where a trip gets shorter it does so by 1.0 minute on average at the 2% budget (median 0.8), 0.9 at 5% and 0.6 at 10%; at 10%, half of the residents counted save less than 2 seconds per trip. In the desert groups the mean is 2.3, 1.6 and 1.5 minutes. At the low uptake the 340,005 residents of the first row are about 670 people using these lines on a day, and the 129,933 with a minute or more about 255. Without the two reroutes, 65,857 residents have a trip shorter by a minute or more at the 2% budget, not 129,933.

In each of the three sets, 100,191 residents live in squares where a journey gets longer, because of the reroute of LI9: by 0.2 minutes per trip on average, by 0.5 minutes or more for 7,782 of them, by 1 minute or more for 3,418, by up to 6.8 minutes. The table does not net the two effects: 8,763 of these residents (2% set; 32,673 and 58,243 in the others) are also counted above, because another chosen line shortens their trip. These figures count every resident of a square, not the people who would take the bus: the uptake is what turns them into minutes. We give every threshold because the 1-minute line of Figure 5 was drawn after the numbers were seen.

Uptake sets the size. At the 2% budget Run B nets 470,844 person-minutes a year at the low measured uptake (0.20%), 1,494,187 at the middle (0.62%) and 4,680,035 at the high (1.95%).

![Changes to today's network at three budgets](figures/network_changes.png)

*Figure 5. Today's bus lines (grey) and the changes Run B chooses at budgets of 2%, 5% and 10% of today's bus-km (orange), with the squares where the average trip gets shorter. One year, low uptake, no growth. Only the 2% panel is the headline case; the other two are stability cases. Squares where the trip changes by less than 0.5 minutes are not drawn; squares where a trip gets longer by 0.5 minutes or more are in red (7,782 residents). In the titles, the percentage is of the 74,972 residents far from a stop. At the 2% budget the largest desert group (18,743 residents) has 213 residents with a minute or more, and two groups (3,397 residents in the south-west, 1,347 in the north) have none. The 1-minute line in the panel titles was drawn after the numbers were seen; the table above gives every threshold. Source: `figures/network_changes.png`, script `scripts/11_network_effect.py` (branch `routes-report`).*

![Every candidate detour against the four levels](figures/tradeoff.png)

*Figure 6. Each of the 37 candidate detours, at the three measured uptakes: fans' minutes lost over all matches against its own net minutes with its strongest everyday line, at 30 days, 1 year and 5 years, headline settings otherwise (no spare bus). Points above zero are detours that would pay back if a spare bus existed and fans accepted their extra minutes; crosses mark those above the 15-minute cap. Run A, level 3, Run B and the usual approach are drawn at the 15-minute cap. The four levels are drawn at the low uptake only: a detour point at the middle or high uptake must not be compared with them (Run B over one year is 1,494,187 at the middle uptake and 4,680,035 at the high). At the low uptake one detour is above zero, over 5 years only (105,428), since the correction of 14 December; none before. A detour's own net includes its line's minutes, which the line would also give without the detour. Source: `figures/tradeoff.png`, script `scripts/10_stress_test.py` (PR #45).*

![Run A where it bends a shuttle](figures/run_a_detour.png)

*Figure 7. Run A in a joint case where it bends a shuttle at the low uptake: 10% spare buses, main roads not timed faster, 15-minute cap, 5 years. The bent shuttle (purple) adds 11.0 minutes per fan and needs 559.5 buses after a match against 552.3 for the direct shuttles; fans lose 522,384 person-minutes, residents save 775,122 with the two lines Run A runs (orange), net 252,738. The same budget with every shuttle direct and lines chosen freely nets 1,215,022, and the same lines save residents the same minutes with the shuttle left direct. Of the 3 solves where Run A picks a detour at the low uptake, this is the one where the shuttle is timed on the streets drawn; it picked the detour before the correction of 14 December too. It is not the headline case, where no detour can be chosen. Source: `figures/run_a_detour.png`, script `scripts/11_network_effect.py` (branch `detour-timing`).*

## 7. Limits and next steps

**How the method was checked.** An audit of the method (PR #31, `docs/audit.md`) gave 40 findings: 3 blocking, 33 to fix before submission, 4 to state as a limit. Most findings concerned choices that leaned toward our hypothesis. Each ticket run on real data then had its own bias audit. The audits were done by AI agents; the same assistant helped write earlier parts of the repository, so they are not fully independent. The pull requests of tickets 03, 06 to 10 and 19 and of the audit were merged on 13 December without a teammate's review.

**Blocking findings and where they stand.**

1. *The programme was not fully specified for the direct route* (one variable for both the shuttle and its everyday line; criterion 6 could remove a direct route that saves nothing). Fixed in the rulings: x and z are separate, the usual approach is always feasible and scores 0, and no direct route is ever removed. Run on Tangier on 13 and 14 December (section 6).
2. *The detour was credited with the everyday line's minutes, and Run B could not contain that line.* Fixed in the rulings: the row "direct shuttles plus the same lines" is added, and Run B includes Run A's lines run separately. Run on Tangier on 13 and 14 December (section 6).
3. *The desert clusters mostly redrew the zones and fixed the number of deserts in advance.* Fixed: deserts follow the written rule of section 3.4, zero is allowed, and k-means is a description (agreement with zones 0.047).
4. *Ticket 03's own audit: the stadium drop-off limit (180 buses an hour, no source found) was worked back from our own demand.* It covers the pre-match peak (169.9 buses an hour) but not the post-match peak that ticket 11 measures (339.8). Under the rulings drop-off is a check printed for the whole match-day plan, not a constraint on routes. Since 12 December the entry holds 350 and says it is a size we report, not a limit.

**Sensitivity of the headline.**

- *The population pattern is not validated below zone level.* Predicting each of the four arrondissements from the total of the four, the GHS-POP pattern is off by 10% to 37% (median 19.8%), above the 15% pass mark set in the spec (`population_check.csv`). The three communes, where the grid is furthest from HCP (Gueznaia -51.9%), are not in that test. HCP fixes each zone's total; where residents sit inside a zone is the grid's guess, and every count of residents beyond 10 minutes depends on it.
- *Walking speed.* Many residents sit near the limit: 26,886 between 9 and 10 minutes and 15,988 between 10 and 11 (auditor's count). At 4 km/h about 105,000 residents (7.5%) are beyond 10 minutes with all stops; at 5 km/h about 57,000 (4.1%). Half a km/h moves the headline by a quarter to 40%.
- *Population pattern.* The second pattern gives 199,367 (14.3%), more than two and a half times the main case.
- *Stop definition.* Leaving out regional and industrial lines gives 98,050 (7.0%). It drops lines by their name, not by how often buses run, and takes Gueznaia from 180 stops to 68.
- *Industrial land.* The headline was not recomputed with the industrial-land rule switched off. Gueznaia, where that rule removes the most grid residents, holds 33% of the residents beyond 10 minutes with all stops and 43% with the other definition.

**Limits of the walking times.**

- Each 100 m cell is attached to its nearest street. Where that street does not lead directly to a nearby stop, the walk is overstated: about 6,300 of the 74,972 residents beyond 10 minutes have a stop less than 375 m away in a straight line. We cannot tell a real barrier from a path missing in OpenStreetMap.
- In Gueznaia walks by street are 1.52 times the straight line, against 1.45 in the other zones. If its streets were as direct as elsewhere, residents beyond 10 minutes there would fall from 24,770 to 18,758. The close city totals by street and by straight line are not an independent check, because the 1.45 was measured on the same network.
- The 24 stops mapped without a line are not counted; adding them lowers the count by about 0.5%.

**Limits of the data** (the audit's four limits, and those of the tickets).

- *The stop data is the old operator's network.* Stops and lines were mapped by volunteers, mostly in October 2024, and are tagged with the previous operator, Alsa. Since December 2025 a new operator runs the buses; 280 buses were bought for it, against 190 under Alsa, and no list of its lines is public. If stops were added, fewer residents are far from a stop than we count.
- *The pick-up points come from the 2025 Africa Cup.* Six of the 7 are the 2025 shuttle points (the operator's portal shows four: station, Corniche, Place de la Ligue arabe, route de Rabat; Merkala comes from one press report and Place Faro from another); the airport is our addition. The Place de la Ligue arabe point is 533 m from the 2025 boarding point; which one is the anchor is not settled. Where World Cup fans will start is not known, and no other origin is tested.
- *Stadium and matches.* We take the gross capacity, 75,600 seats, and assume every seat is filled, which overstates fans and what a detour costs them. FIFA has not published matches per stadium; we use 9, the most any stadium has in 2026, with 5 and 7 as other values (fans' minutes lost would be 44% or 22% lower). The post-match exit window is 90 minutes, the span of the 2025 timetable and the longest the window can be. The route headline uses 90 minutes; 60 minutes is one of the 28 route cases, where the direct shuttles alone need 509 buses after a match. A longer window needs fewer buses at the peak, so this choice pushes toward fewer extra buses and makes detours look cheaper in buses than they may be. The two park-and-ride car parks had 600 spaces each in 2025; our scenarios send 2,300 to 20,400 shuttle fans through them per match, which above about 4,000 needs more parking than existed.
- *Built-up growth.* GHSL's 2015 and 2020 epochs are modelled from imagery whose last image is from 2018, so building after 2018 is not seen. This matters most in Gueznaia and Laaouama. Built-up growth per hexagon is a ratio on a small base in 165 of 367 hexagons (under 1% built-up in 2015).
- *The largest desert group rests on one hexagon.* D1 (18,743 residents) depends on a hexagon beside the Gueznaia industrial zone holding 12,621 residents, 35% of all desert residents. Its grid residents are multiplied by 3.72 to reach HCP's commune total after industrial land is removed. The desert rule was not re-run under the second population pattern.
- *Small rules that lean the same way.* Stops on new lines would be placed where they reach most residents while bus speed is a fixed average, so extra stops cost no time. Waiting is half the time between buses on all lines, which overstates waits on infrequent lines.
- *The 2030 additions are our drawings.* The rapid-bus corridor is 20.7 km against the published 22 km; 49% of it lies on the four streets the announcement names, the rest is our shortest-path link, and the stations are equal intervals. Line 19 is drawn with 55 stops against the study's 26, assumed to run in 2030 although the operator changed, and its western part probably duplicates the mapped line LI19. Line 19 passes 1,034 m from the airport terminal; the ticket's 500 m test was changed after the result was seen, to a recorded measurement that stops above 1,500 m. Its 445 m from the stadium is not independent of how we placed the drawing. The case "rapid bus not built" is given only as the today's-stops row. Lines LI5 and LI8 have a wrong last stop in OpenStreetMap; their lengths and terminals in our tables are wrong.
- *Hexagon features.* "Lines within 500 m" is counted from the hexagon centre on today's stops, while walking time uses the 2030 stops. A value of 0 does not mean no bus nearby: 52% of the residents of such hexagons are within 10 minutes of a stop. A hexagon's walking time is a mean over its residents, not a count of residents far from a stop.

**Limits of the route results** (the audits of tickets 10 to 13 and the rulings of 14 December).

- Half of Run B's headline number rests on reroutes costed at nothing: at the 2% budget the two reroutes bring 229,173 of the 470,844 net person-minutes for 0 bus-km and 0 minutes lost by today's passengers in our tables. Without them the set nets 241,671 (0.56 per bus-km), close to level 3.
- Until 14 December each detour kept, with main roads timed faster, the streets that are fastest at one speed everywhere, so its extra minutes were an upper bound. This is corrected (section 6), after the results were seen. For 17 of the 45 detour rows the fastest path under one timing rule or both drives a street piece twice in the same direction, which our route rules forbid; these drive the fastest of the other paths we hold, and their extra minutes stay an upper bound. A detour's line was not rebuilt: it stays on the earlier streets. With main roads timed faster, the one detour chosen shares 46% of its line's streets (97% before the correction), so fans' minutes and residents' minutes are no longer measured on the same route. The balance of +105,428 rests on this; the +214,560 under the rule with one speed on every street does not. The balance of +105,428 is positive in each of our 28 cases over 5 years (smallest: +25,088 with everyday buses at 15 km/h) but depends on the street path: 2.2 more minutes per fan bring it to zero.
- The changes drawn in Figure 5 are those of the headline case. Run B's pick is the same in 18 of the 28 one-at-a-time cases; it changes, among others, with the everyday bus speed, the time between buses and the list of destinations. The lines shown are an output of our settings, not a proposal.
- "Average trip" is a modelled trip: the door-to-destination time by formal bus (or on foot when quicker), averaged with equal weights over our fixed list of destinations, the railway station among them. It is not an average of the trips residents make; no trip survey is used.
- The 28 one-at-a-time cases had no detour to choose: no spare bus in 26 of them, and the per-route limits in the other two. Only the 8 joint cases put a detour before the programme.
- The headline stacks the cautious value of each assumption (lowest measured uptake, no growth, no spare bus). The stability cases change one value at a time, plus the 8 joint cases.
- Run A can never be ahead of level 3, by construction: the model gives a detour no benefit of its own (no shared fleet, no stop that exists only because the shuttle ran). We report the gap as the price of tying a line to a shuttle, not as a finding.
- The objective counts minutes only. Bus-km enter only through the budget limit, so a line that saves few minutes is run if the budget has room.
- 608 of the 1,576 reroute candidates are costed at 0 extra bus-km and 0 passengers' minutes lost, and Run B's two reroutes at the 2% budget are among them. Passengers who board at a stop a reroute drops are not counted in the loss. Reroute minutes are not reliable in either direction. Run B is the most the programme finds among our candidates, not an upper bound on what the city could do.
- A new line or an extension can only shorten journeys in this model: it is added to today's network and no bus is taken from another line. That its minutes are positive is not a finding; only their size is.
- The "could it say yes" test (uptake set to 1, 20% spare buses, 15-minute cap) picks a detour at each of the three horizons since the correction of 14 December (before it, over 5 years only). Its pass rule, a detour at one horizon or more, was settled after the first result was known.
- Under ticket 12's "urban" stop definition, extended and rerouted regional lines keep stops that today's lines are not given. This is a known error; that case is used in no sentence.
- The direct shuttles alone need 340 buses after a match in the headline, against 280 bought. This assumes 89 passengers a bus, the 2018-2019 average; at 118 it would be 256.
- The spare-bus allowance of the joint cases is a share of the buses the direct shuttles need, which include a 10-minute layover at each end, our own choice.
- Where a round trip is longer than the exit window, the formula still charges a detour extra buses in proportion to its length. This overstates the bus cost of detours.
- The "who gains" counts are residents of 100 m squares, not bus users, and rest on the same population grid as sections 4 and 5.
- Ticket 10's candidate ids of everyday lines are not stable between runs; the 5,881 lines are those of the run of 13 December.

**Things a person must confirm before these results are final.**

- The 10 hexagons (3,193 residents, 0.2%) whose built-up growth is above +100%, explained by the script as small or doubled bases but not checked on imagery.
- The satellite reading of the 5 largest desert hexagons (`docs/desert-check.md`); the reading table is still empty. A pass would show that the label is not an artefact in the clearest cases, not that every desert hexagon is housing.
- The coordinates of the 12 anchor points on two sources each, the source for Place Faro, and the drop-off value of blocking finding 4.
- The 33 findings marked "fix before submission".

**Next steps.** Have a teammate review the four route pull requests (#42 to #45) and fix ticket 12's "urban" case; cost the reroutes that now cost nothing; add the industrial-land case to the sensitivity table; have a teammate review what was merged and read the imagery.

## 8. Reproducibility

With Python 3.11 and `uv`. On `main`, `run_all.py` runs scripts 00 to 07 (since 13 December, when PRs #32 to #37 and #39 were merged). It will run the route scripts too once pull requests #42 to #45 are merged:

```bash
uv sync
uv run python scripts/run_all.py        # every script in order; ends with "All done."
uv run python scripts/check_repo.py     # settings, HCP file, no stray data
```

- Every uncertain value is in `config/assumptions.yaml`, with its role, unit, basis and other values; every dataset is in `config/sources.yaml` with its link, licence and date pulled. Data files are not committed, except the HCP file; the scripts download what they need.
- Each script checks its own merge tests and stops with a clear message if one fails. The walking-access script runs in about 11 seconds.
- Scripts: `00_boundaries.py`, `01_hcp_tables.py`, `02_bus_network.py`, `03_population_grid.py`, `03b_bus_network_2030.py`, `04_walk_access.py`, `05_hexagons.py`, `06_deserts.py`, `06b_deserts_map.py`, `07_routes.py`. The route scripts `08_matchday_score.py`, `09_daily_score.py`, `10_stress_test.py` and `11_network_effect.py` are on the branches of pull requests #42 to #45 (`routes-direct-lines`, `matchday-score`, `daily-score`, `route-evaluation`) and on `routes-report`. Script 10 needs about 50 minutes and 16 GB of memory the first time, and about 14 minutes when solved programmes are kept on disk (`ROUTE_EVAL_STORE`).
- The results in this report come from the branches `walk-access` (PR #34), `hexagons` (PR #35), `bus-network-2030` (PR #33), `anchors` (PR #32), `deserts` (PR #36), `deserts-map` (PR #37) and `audit` (PR #31), run on the real data on 8 December 2026 and merged into `main` on 13 December. The route results of section 6 come from the run of 14 December (02:56 to 03:10, commit `710ee03` on `route-evaluation`) and from `scripts/11_network_effect.py`.
