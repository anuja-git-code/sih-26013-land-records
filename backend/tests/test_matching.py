from __future__ import annotations

import pytest

from app.geo import text_similarity
from app.matching import (
    AUTO_ACCEPT,
    REVIEW_FLOOR,
    attach_buildings,
    attribute_agreement,
    band,
    match_parcels,
    score_pair,
)
from conftest import make_feature, make_municipal, make_revenue
from shapely.geometry import Point, box


def test_identical_parcels_score_near_one():
    rev = make_revenue()
    mun = make_municipal()
    result = score_pair(rev.geom_utm, mun.geom_utm, rev.props, mun.props)
    assert result["iou"] == pytest.approx(1.0)
    assert result["score"] >= 0.99
    assert result["centroid_distance_m"] == pytest.approx(0.0)


def test_shift_lowers_score_and_reports_distance():
    rev = make_revenue()
    mun = make_municipal(dx=12.0)
    result = score_pair(rev.geom_utm, mun.geom_utm, rev.props, mun.props)
    assert result["score"] < 0.99
    assert result["centroid_distance_m"] == pytest.approx(12.0, abs=0.1)
    assert result["iou"] < 1.0


def test_attribute_disagreement_lowers_score():
    rev = make_revenue(survey="PN-0001", owner="Ramesh Patil")
    same = make_municipal(survey="PN-0001", owner="Ramesh Patil")
    different = make_municipal(survey="PN-9999", owner="Sunita Jadhav")
    good = score_pair(rev.geom_utm, same.geom_utm, rev.props, same.props)
    bad = score_pair(rev.geom_utm, different.geom_utm, rev.props, different.props)
    assert good["attribute_score"] > bad["attribute_score"]
    assert good["score"] > bad["score"]


def test_confidence_bands_at_thresholds():
    assert band(AUTO_ACCEPT) == "high"
    assert band(AUTO_ACCEPT - 0.01) == "medium"
    assert band(REVIEW_FLOOR) == "medium"
    assert band(REVIEW_FLOOR - 0.01) == "low"


def test_match_parcels_selects_nearest_candidate():
    primary = [make_revenue("REV-1")]
    near = make_municipal("MUN-NEAR", dx=1.0)
    far = make_municipal("MUN-FAR", dx=30.0)
    results = match_parcels(primary, [far, near])
    best = results["REV-1"]["best"]
    assert best is not None
    assert best["secondary_id"] == "MUN-NEAR"


def test_match_parcels_returns_no_match_when_far_away():
    primary = [make_revenue("REV-1")]
    distant = make_municipal("MUN-FAR", dx=400.0)
    results = match_parcels(primary, [distant])
    assert results["REV-1"]["best"] is None


def test_survey_number_agreement_beats_owner_variant():
    score, detail = attribute_agreement(
        {"survey_no": "PN-0001", "owner_name": "Ramesh Patil"},
        {"survey_no": "PN-0001", "owner_name": "Ramesh Kumar Patil"},
    )
    assert score > 0.6
    assert detail["survey_agreement"] == 1.0
    assert text_similarity("Ramesh Patil", "ramesh  patil") == 1.0


def test_attach_buildings_links_building_to_parcel():
    parcel = make_revenue("REV-1")
    inside = make_feature(
        "EXT-1",
        box(parcel.geom_utm.centroid.x - 5, parcel.geom_utm.centroid.y - 4, parcel.geom_utm.centroid.x + 5, parcel.geom_utm.centroid.y + 4),
        {"height_m": 9.0},
        "building_extraction",
    )
    other = make_revenue("REV-2", dx=500)
    linked = attach_buildings([parcel, other], [inside])
    assert len(linked["REV-1"]) == 1
    assert linked["REV-1"][0]["confidence"] == 1.0
    assert linked["REV-2"] == []


def test_centroid_inside_parcel_rule_uses_contains():
    parcel = make_revenue()
    point = make_feature("P", Point(parcel.geom_utm.centroid.x, parcel.geom_utm.centroid.y), {}, "building_extraction")
    assert parcel.geom_utm.contains(point.geom_utm)
