from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from shapely.geometry import box

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.geo import UTM43N, round_coords, to_wgs84  # noqa: E402

BASE_X, BASE_Y = 500_000.0, 2_050_000.0


def make_feature(fid: str, geom, props: dict, layer: str):
    return SimpleNamespace(
        id=fid,
        geom_utm=geom,
        props=props,
        geom_wgs84=round_coords(to_wgs84(geom, UTM43N)),
        layer=layer,
    )


def make_revenue(fid="REV-0001", dx=0.0, survey="PN-0001", owner="Ramesh Patil", layer="revenue_parcels"):
    geom = box(BASE_X + dx, BASE_Y, BASE_X + 48 + dx, BASE_Y + 40)
    return make_feature(fid, geom, {"survey_no": survey, "owner_name": owner, "land_use": "Residential"}, layer)


def make_municipal(fid="MUN-0001", dx=0.0, survey="PN-0001", owner="Ramesh Patil"):
    geom = box(BASE_X + dx, BASE_Y, BASE_X + 48 + dx, BASE_Y + 40)
    return make_feature(fid, geom, {"survey_no": survey, "owner_name": owner, "land_use": "Residential"}, "municipal_utility_parcels")


@pytest.fixture(scope="session")
def sample_dataset():
    from app.ingest import load_dataset

    data_dir = Path(__file__).resolve().parents[2] / "data" / "sample"
    return load_dataset(data_dir)


@pytest.fixture(scope="session")
def pipeline_result(sample_dataset):
    from app.harmonize import run_pipeline

    return run_pipeline(sample_dataset)
