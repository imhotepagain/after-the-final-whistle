> **STAND-IN LIST, NOT A RESULT.** The 5 hexagons below were picked from fabricated clusters made to test the script, before `06_deserts.py` had run. Run `uv run python scripts/06b_deserts_map.py` after `06_deserts.py` and commit the regenerated file; delete this note then. No reading has been made.

# Satellite check of 5 desert hexagons

Written by `scripts/06b_deserts_map.py` from `data/processed/hexagons.parquet`; the map is
`figures/deserts_map.png`, where the hexagons carry the numbers 1 to 5 below. The script picks
the hexagons and writes everything except the reading, which a person types in the last table.
Re-running the script keeps the reading as long as the same 5 hexagons come out.

**Rule (ticket 09, step 2):** the 5 desert hexagons (`is_desert`) with the most residents; ties
are broken by hex_id. Limit to name in the report: these are the *largest* desert hexagons, the
likeliest to be built up. A pass here shows that the label is not an artefact in the clearest
cases. It does not show that every desert hexagon is built-up housing.

## The 5 hexagons

| # | Hexagon (H3, resolution 8) | Zone | Centre (latitude, longitude) | Residents (2024) |
|---|---|---|---|---|
| 1 | `88391a1853fffff` | Mghogha | 35.74685, -5.77884 | 19,454 |
| 2 | `88391a1b51fffff` | Médina | 35.75439, -5.86103 | 15,755 |
| 3 | `88391a1a1dfffff` | Médina | 35.78780, -5.80989 | 14,094 |
| 4 | `88391accdbfffff` | Gueznaia | 35.71202, -5.89771 | 12,621 |
| 5 | `88391a1b55fffff` | Médina | 35.74733, -5.86715 | 7,004 |

Residents are HCP 2024 totals spread over the grid by the GHSL 2020 pattern, so a hexagon the
imagery shows as empty may still carry residents in the table: that is a finding, write it down.
A hexagon is about 0.9 km across. Corners, for drawing it on the imagery:

- 1: 35.75187, -5.77818; 35.74983, -5.78364; 35.74481, -5.78430; 35.74183, -5.77949; 35.74387, -5.77403; 35.74889, -5.77337
- 2: 35.75941, -5.86038; 35.75737, -5.86585; 35.75235, -5.86650; 35.74937, -5.86168; 35.75141, -5.85622; 35.75643, -5.85557
- 3: 35.79282, -5.80923; 35.79078, -5.81470; 35.78576, -5.81535; 35.78278, -5.81054; 35.78481, -5.80508; 35.78983, -5.80442
- 4: 35.71704, -5.89706; 35.71500, -5.90252; 35.70997, -5.90317; 35.70700, -5.89836; 35.70904, -5.89290; 35.71406, -5.89225
- 5: 35.75235, -5.86650; 35.75031, -5.87196; 35.74529, -5.87261; 35.74231, -5.86780; 35.74435, -5.86233; 35.74937, -5.86168

## Open each on imagery

Zoom level 16 shows about one hexagon. Use the newest imagery the viewer offers and
write down its date: Esri Wayback lists the date of each image; the other viewers show it at
the bottom of the map.

| # | Satellite | Aerial | Dated imagery | Street map (to compare) |
|---|---|---|---|---|
| 1 | [Google Maps satellite](https://www.google.com/maps/@35.74685,-5.77884,16z/data=!3m1!1e3) | [Bing aerial](https://www.bing.com/maps?cp=35.74685~-5.77884&lvl=16&style=a) | [Esri Wayback (dated imagery)](https://livingatlas.arcgis.com/wayback/#mapCenter=-5.77884%2C35.74685%2C16) | [OpenStreetMap](https://www.openstreetmap.org/#map=16/35.74685/-5.77884) |
| 2 | [Google Maps satellite](https://www.google.com/maps/@35.75439,-5.86103,16z/data=!3m1!1e3) | [Bing aerial](https://www.bing.com/maps?cp=35.75439~-5.86103&lvl=16&style=a) | [Esri Wayback (dated imagery)](https://livingatlas.arcgis.com/wayback/#mapCenter=-5.86103%2C35.75439%2C16) | [OpenStreetMap](https://www.openstreetmap.org/#map=16/35.75439/-5.86103) |
| 3 | [Google Maps satellite](https://www.google.com/maps/@35.78780,-5.80989,16z/data=!3m1!1e3) | [Bing aerial](https://www.bing.com/maps?cp=35.78780~-5.80989&lvl=16&style=a) | [Esri Wayback (dated imagery)](https://livingatlas.arcgis.com/wayback/#mapCenter=-5.80989%2C35.78780%2C16) | [OpenStreetMap](https://www.openstreetmap.org/#map=16/35.78780/-5.80989) |
| 4 | [Google Maps satellite](https://www.google.com/maps/@35.71202,-5.89771,16z/data=!3m1!1e3) | [Bing aerial](https://www.bing.com/maps?cp=35.71202~-5.89771&lvl=16&style=a) | [Esri Wayback (dated imagery)](https://livingatlas.arcgis.com/wayback/#mapCenter=-5.89771%2C35.71202%2C16) | [OpenStreetMap](https://www.openstreetmap.org/#map=16/35.71202/-5.89771) |
| 5 | [Google Maps satellite](https://www.google.com/maps/@35.74733,-5.86715,16z/data=!3m1!1e3) | [Bing aerial](https://www.bing.com/maps?cp=35.74733~-5.86715&lvl=16&style=a) | [Esri Wayback (dated imagery)](https://livingatlas.arcgis.com/wayback/#mapCenter=-5.86715%2C35.74733%2C16) | [OpenStreetMap](https://www.openstreetmap.org/#map=16/35.74733/-5.86715) |

## The reading (a person fills this in, looking at imagery only)

- **Built-up housing:** `yes` when most of the hexagon is houses or apartment blocks; `no` when it is
  mostly fields, bare land, forest, industry or a large single site. Any other word is rejected by the
  script.
- **Bus stop in view:** `yes` when a bus stop or shelter can be seen from the imagery or from street
  view inside the hexagon; `no` otherwise. Do not look at the table below before filling this in.
- **Verdict:** `real desert` (built-up housing and no bus stop in view), `not a desert`, or `unclear`
  with a few words why.
- **Read by:** name, date, imagery source and the date of the image. A reading made by an AI agent
  must say so and does not replace a teammate's.

Merge test: at least 4 of the 5 are `yes` for built-up housing and `no` for bus stop in view.

| Hexagon | Built-up housing (yes/no) | Bus stop in view (yes/no) | Verdict | Read by, date, imagery source and its date |
|---|---|---|---|---|
| `88391a1853fffff` |  |  |  |  |
| `88391a1b51fffff` |  |  |  |  |
| `88391a1a1dfffff` |  |  |  |  |
| `88391accdbfffff` |  |  |  |  |
| `88391a1b55fffff` |  |  |  |  |

## For comparison, after reading (from our tables, not from imagery)

| # | Hexagon | OSM bus stops on a line inside it | Straight-line distance, centre to nearest stop (m) | Mean walk to a stop (min) | Lines with a stop within 500 m of the centre |
|---|---|---|---|---|---|
| 1 | `88391a1853fffff` | 4 | 328 | 6.9 | 7 |
| 2 | `88391a1b51fffff` | 0 | 664 | 9.3 | 0 |
| 3 | `88391a1a1dfffff` | 0 | 621 | 7.9 | 0 |
| 4 | `88391accdbfffff` | 0 | 683 | 13.0 | 0 |
| 5 | `88391a1b55fffff` | 2 | 460 | 9.3 | 5 |

A mismatch between a reading and this table is not an error to hide: OpenStreetMap may miss a stop
(see `docs/bus-data-check.md`), or imagery may show a stop that is not on a line.

Imagery viewers are public web pages and not data sources of the pipeline; nothing is downloaded.
