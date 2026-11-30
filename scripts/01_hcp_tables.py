"""HCP's 2024 census figures for each zone, joined to the zone outlines.

Reads   data/raw/hcp/rgph2024_zones.csv   figures read from HCP's platform (see config/sources.yaml)
        data/raw/hcp/rgph2014_zones.csv   2014 population, from HCP's 2014 census PDF
        data/processed/zones.parquet      from 00_boundaries.py
Writes  data/processed/hcp_zones.parquet  one row per zone, with outline
        data/processed/hcp_zones.csv      same without the outline, to open in Excel

The raw file has one line per zone and indicator, for all residents ("Ensemble" for both
Milieu and Sexe). Here we keep the indicators the project uses and give them short names.
"""

import geopandas as gpd
import pandas as pd

from common import PROCESSED, RAW, load_config

# HCP's indicator title -> our column name
KEEP = {
    "Population municipale": "population",
    "Nombre de ménages": "households",
    "Taille moyenne des ménages": "household_size",
    "Part de la population de moins de 15 ans (%)": "pct_under_15",
    "Part de la population de 15-59 ans (%)": "pct_15_59",
    "Part de la population de 60 ans et plus (%)": "pct_60_plus",
    "Taux d'activité des 15 ans et plus (%)": "activity_rate",
    "Taux de chômage (%)": "unemployment_rate",
    "Taux d'analphabétisme des 10 ans et plus (%)": "illiteracy_rate",
    "Taux de scolarisation des 6-11 ans en 2023/2024 (%)": "school_enrolment_6_11",
    "Part des ménages sédentaires vivant dans une maison sommaire ou dans un bidonville (%)": (
        "pct_slum_housing"
    ),
    "Part des ménages sédentaires vivant dans un logement de moins de 10 ans (%)": (
        "pct_housing_under_10y"
    ),
}

# 1. Read the raw figures. Numbers come as text like "567,326": drop the comma.
raw = pd.read_csv(RAW / "hcp" / "rgph2024_zones.csv")
raw = raw[raw["indicator"].isin(KEEP)]
raw["value"] = raw["value"].str.replace(",", "").astype(float)

# 2. One row per zone, one column per indicator.
hcp = raw.pivot(index="zone", columns="indicator", values="value").rename(columns=KEEP)
hcp = hcp[list(KEEP.values())].reset_index()

# 3. Every zone in the settings file must be there, with every indicator.
wanted = set(load_config()["zones"].values())
if set(hcp["zone"]) != wanted:
    raise SystemExit(f"Zones differ. Missing: {wanted - set(hcp.zone)}. Extra: {set(hcp.zone) - wanted}")
if hcp.isna().any().any():
    raise SystemExit(f"Missing values:\n{hcp[hcp.isna().any(axis=1)]}")

# 4. Join to the outlines and add two figures we need later.
zones = gpd.read_parquet(PROCESSED / "zones.parquet")
hcp = zones.merge(hcp, on="zone", validate="one_to_one")
hcp["density_per_km2"] = (hcp["population"] / hcp["area_km2"]).round(0)

# Share of ALL residents who have a job. HCP gives rates for people aged 15 and over,
# so: (share aged 15+) x (activity rate) x (1 - unemployment rate). This is our estimate.
hcp["pct_employed"] = (
    (100 - hcp["pct_under_15"]) * hcp["activity_rate"] / 100 * (100 - hcp["unemployment_rate"]) / 100
).round(1)

# 5. Growth between the two censuses. Both figures are the "population municipale".
#    Annual rate = the yearly growth that turns the 2014 figure into the 2024 one in 10 years.
census_2014 = pd.read_csv(RAW / "hcp" / "rgph2014_zones.csv")
census_2014 = census_2014.rename(columns={"population_municipale_2014": "population_2014"})
hcp = hcp.merge(census_2014[["zone", "population_2014"]], on="zone", validate="one_to_one")
hcp["growth_2014_2024_pct"] = ((hcp["population"] / hcp["population_2014"] - 1) * 100).round(1)
hcp["annual_growth_pct"] = (((hcp["population"] / hcp["population_2014"]) ** (1 / 10) - 1) * 100).round(2)

# 6. Save.
hcp.to_parquet(PROCESSED / "hcp_zones.parquet")
hcp.drop(columns="geometry").to_csv(PROCESSED / "hcp_zones.csv", index=False)

show = ["zone", "population_2014", "population", "growth_2014_2024_pct", "annual_growth_pct"]
show += ["density_per_km2", "pct_employed"]
print(hcp[show].to_string(index=False))
total_2014, total_2024 = hcp.population_2014.sum(), hcp.population.sum()
print(
    f"Total population: {total_2024:,.0f} in {len(hcp)} zones "
    f"({total_2014:,.0f} in 2014, {(total_2024 / total_2014 - 1) * 100:+.1f}%)"
)
