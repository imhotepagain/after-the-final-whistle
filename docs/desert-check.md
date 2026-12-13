# Satellite check of 5 desert hexagons

Written by `scripts/06b_deserts_map.py` from `data/processed/hexagons.parquet`; the map is
`figures/deserts_map.png`, where the hexagons carry the numbers 1 to 5 below. The script picks
the hexagons and writes everything except the reading, which a person types in the last table.
Re-running the script keeps the reading as long as the same 5 hexagons come out.

**Rule (ticket 09, step 2):** the 5 desert hexagons (`is_desert`, the written rule of
`06_deserts.py`) with the most residents, whatever their desert group; ties are broken by hex_id. Limit to name in the report: these are
the *largest* desert hexagons, the likeliest to be built up. A pass here shows that the label is not an artefact in the clearest
cases. It does not show that every desert hexagon is built-up housing.

## The 5 hexagons

| # | Hexagon (H3, resolution 8) | Desert group | Zone | Centre (latitude, longitude) | Residents (2024) | Imagery |
|---|---|---|---|---|---|---|
| 1 | `88391accdbfffff` | D1 | Gueznaia | 35.71202, -5.89771 | 12,621 | [satellite](https://www.google.com/maps/@35.71202,-5.89771,16z/data=!3m1!1e3) |
| 2 | `88391a1869fffff` | D2 | Bni Makada | 35.72851, -5.82800 | 5,975 | [satellite](https://www.google.com/maps/@35.72851,-5.82800,16z/data=!3m1!1e3) |
| 3 | `88391a1b2dfffff` | D1 | Gueznaia | 35.71108, -5.88743 | 3,824 | [satellite](https://www.google.com/maps/@35.71108,-5.88743,16z/data=!3m1!1e3) |
| 4 | `88391a1aadfffff` | D4 | Mghogha | 35.75390, -5.77272 | 1,462 | [satellite](https://www.google.com/maps/@35.75390,-5.77272,16z/data=!3m1!1e3) |
| 5 | `88391a1b5dfffff` | D7 | Médina | 35.75533, -5.87131 | 1,276 | [satellite](https://www.google.com/maps/@35.75533,-5.87131,16z/data=!3m1!1e3) |

Residents are HCP 2024 totals spread over the grid by the GHSL 2020 pattern, so a hexagon the
imagery shows as empty may still carry residents in the table: that is a finding, write it down.
A hexagon is about 0.9 km across. Corners, for drawing it on the imagery:

- 1: 35.71704, -5.89706; 35.71500, -5.90252; 35.70997, -5.90317; 35.70700, -5.89836; 35.70904, -5.89290; 35.71406, -5.89225
- 2: 35.73353, -5.82735; 35.73149, -5.83281; 35.72647, -5.83346; 35.72349, -5.82865; 35.72553, -5.82319; 35.73055, -5.82254
- 3: 35.71610, -5.88678; 35.71406, -5.89225; 35.70904, -5.89290; 35.70606, -5.88808; 35.70810, -5.88262; 35.71313, -5.88197
- 4: 35.75892, -5.77206; 35.75689, -5.77753; 35.75187, -5.77818; 35.74889, -5.77337; 35.75092, -5.76791; 35.75594, -5.76725
- 5: 35.76035, -5.87066; 35.75831, -5.87613; 35.75329, -5.87678; 35.75031, -5.87196; 35.75235, -5.86650; 35.75737, -5.86585

## Open each on imagery

Zoom level 16 shows about one hexagon. Use the newest imagery the viewer offers and
write down its date: Esri Wayback lists the date of each image; the other viewers show it at
the bottom of the map.

| # | Satellite | Aerial | Dated imagery | Street map (to compare) |
|---|---|---|---|---|
| 1 | [Google Maps satellite](https://www.google.com/maps/@35.71202,-5.89771,16z/data=!3m1!1e3) | [Bing aerial](https://www.bing.com/maps?cp=35.71202~-5.89771&lvl=16&style=a) | [Esri Wayback (dated imagery)](https://livingatlas.arcgis.com/wayback/#mapCenter=-5.89771%2C35.71202%2C16) | [OpenStreetMap](https://www.openstreetmap.org/#map=16/35.71202/-5.89771) |
| 2 | [Google Maps satellite](https://www.google.com/maps/@35.72851,-5.82800,16z/data=!3m1!1e3) | [Bing aerial](https://www.bing.com/maps?cp=35.72851~-5.82800&lvl=16&style=a) | [Esri Wayback (dated imagery)](https://livingatlas.arcgis.com/wayback/#mapCenter=-5.82800%2C35.72851%2C16) | [OpenStreetMap](https://www.openstreetmap.org/#map=16/35.72851/-5.82800) |
| 3 | [Google Maps satellite](https://www.google.com/maps/@35.71108,-5.88743,16z/data=!3m1!1e3) | [Bing aerial](https://www.bing.com/maps?cp=35.71108~-5.88743&lvl=16&style=a) | [Esri Wayback (dated imagery)](https://livingatlas.arcgis.com/wayback/#mapCenter=-5.88743%2C35.71108%2C16) | [OpenStreetMap](https://www.openstreetmap.org/#map=16/35.71108/-5.88743) |
| 4 | [Google Maps satellite](https://www.google.com/maps/@35.75390,-5.77272,16z/data=!3m1!1e3) | [Bing aerial](https://www.bing.com/maps?cp=35.75390~-5.77272&lvl=16&style=a) | [Esri Wayback (dated imagery)](https://livingatlas.arcgis.com/wayback/#mapCenter=-5.77272%2C35.75390%2C16) | [OpenStreetMap](https://www.openstreetmap.org/#map=16/35.75390/-5.77272) |
| 5 | [Google Maps satellite](https://www.google.com/maps/@35.75533,-5.87131,16z/data=!3m1!1e3) | [Bing aerial](https://www.bing.com/maps?cp=35.75533~-5.87131&lvl=16&style=a) | [Esri Wayback (dated imagery)](https://livingatlas.arcgis.com/wayback/#mapCenter=-5.87131%2C35.75533%2C16) | [OpenStreetMap](https://www.openstreetmap.org/#map=16/35.75533/-5.87131) |

## The reading (a person fills this in, looking at imagery only)

- **Built-up housing:** `yes` when most of the hexagon is houses or apartment blocks; `no` when it is
  mostly fields, bare land, forest, industry or a large single site. Any other word is rejected by the
  script.
- **About what share of the hexagon is housing:** a rough percentage, by eye. It is recorded, not
  tested: it shows how much of the hexagon the word `yes` stands for.
- **Bus stop in view inside the hexagon:** `yes` when a bus stop or shelter can be seen from the
  imagery or from street view inside the hexagon; `no` otherwise. Do not look at the table below
  before filling this in.
- **Bus stop visible on the same screen outside the hexagon:** `yes` or `no`. It is recorded, not
  tested: stops lie just outside the edge of several of these hexagons.
- **Verdict:** `real desert` (built-up housing and no bus stop in view), `not a desert`, or `unclear`
  with a few words why.
- **Read by:** name, date, imagery source and the date of the image. A reading made by an AI agent
  must be labelled "read by an AI agent on <date>, to be redone by a teammate" and does not
  replace a teammate's.

Merge test: at least 4 of the 5 are `yes` for built-up housing and `no` for bus stop in view
inside the hexagon. A row counts only when its last cell names the person who read it; a row
labelled as an AI agent's is not counted, and a verdict starting with `unclear` does not pass.
If fewer than 4 pass, that is a stop-and-discuss, not a reason to change the wording above,
which was written before any reading.

| Hexagon | Built-up housing (yes/no) | About what share of the hexagon is housing (%) | Bus stop in view inside the hexagon (yes/no) | Bus stop visible on the same screen outside the hexagon (yes/no) | Verdict | Read by, date, imagery source and its date |
|---|---|---|---|---|---|---|
| `88391accdbfffff` |  |  |  |  |  |  |
| `88391a1869fffff` |  |  |  |  |  |  |
| `88391a1b2dfffff` |  |  |  |  |  |  |
| `88391a1aadfffff` |  |  |  |  |  |  |
| `88391a1b5dfffff` |  |  |  |  |  |  |

## For comparison, after reading (from our tables, not from imagery)

| # | Hexagon | Grid cells with residents, of the cells in it | Cells on OpenStreetMap industrial land | Today's OpenStreetMap stops on a line inside it | Centre to the nearest of today's stops (m, straight line) | Centre to the nearest stop of the 2030 table (m) | Edge of the hexagon to the nearest stop of the 2030 table (m; 0 = inside) | Mean walk to a stop of the 2030 table (min) | Today's lines with a stop within 500 m of the centre |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `88391accdbfffff` | 41 of 78 | 35 | 0 | 683 | 528 | 60 | 12.7 | 0 |
| 2 | `88391a1869fffff` | 37 of 80 | 0 | 0 | 681 | 681 | 132 | 13.0 | 0 |
| 3 | `88391a1b2dfffff` | 33 of 80 | 0 | 0 | 632 | 632 | 104 | 16.5 | 0 |
| 4 | `88391a1aadfffff` | 20 of 79 | 0 | 0 | 957 | 957 | 482 | 12.2 | 0 |
| 5 | `88391a1b5dfffff` | 20 of 78 | 0 | 0 | 1,350 | 1,350 | 824 | 15.5 | 0 |

The desert rule and the mean walk use the 2030 stop table (today's mapped stops, line 19 as
drawn, the planned rapid bus); the stop counts and the lines are today's OpenStreetMap stops.

**Limits to name in the report.** A "built-up housing" reading confirms that people live in the
hexagon, not how many: hexagon 1 carries 12,621 residents,
2.1 times the GHSL 2020 count for the same cells, and
35 of its 78 grid cells are on industrial land. A bus stop is
rarely visible on satellite imagery, so "no bus stop in view" cannot catch a stop missing from
OpenStreetMap; a stop of the 2030 table lies 60 to 132 m
outside the edge of 3 of the 5 hexagons.

A mismatch between a reading and this table is not an error to hide: OpenStreetMap may miss a stop
(see `docs/bus-data-check.md`), or imagery may show a stop that is not on a line.

Imagery viewers are public web pages and not data sources of the pipeline; nothing is downloaded.
