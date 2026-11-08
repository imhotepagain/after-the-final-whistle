"""Checks that the shared config is valid and every pipeline stage is importable."""

import importlib

import pytest

from after_whistle.paths import load_config

STAGES = [
    "ingest.hcp",
    "ingest.buildings",
    "features.population",
    "features.network",
    "features.hex",
    "model.deserts",
    "model.growth",
    "model.candidates",
    "model.matchday",
    "model.daily",
    "model.optimise",
    "model.sensitivity",
]


def test_territory_config():
    territory = load_config("territory")
    assert territory["crs"]["metric"] == "EPSG:32630"
    assert len(territory["city_arrondissements"]) == 4
    assert set(territory["anchors"]) >= {"stadium", "station", "airport", "fan_zone"}


def test_every_source_is_documented():
    for key, source in load_config("sources").items():
        assert source.get("name"), f"{key}: missing name"
        assert source.get("licence"), f"{key}: missing licence"
        assert "url" in source or "gee" in source, f"{key}: needs url or gee"


@pytest.mark.parametrize("stage", STAGES)
def test_stage_importable(stage):
    module = importlib.import_module(f"after_whistle.{stage}")
    assert callable(module.main)
