from __future__ import annotations

from shapely.geometry import box

from app.conflicts import detect
from app.harmonize import apply_decision
from conftest import BASE_X, BASE_Y, make_municipal, make_revenue

LAYER_META = {
    "revenue_parcels": {"label": "Revenue parcels"},
    "municipal_utility_parcels": {"label": "Municipal utility parcels"},
}


def make_record(primary, secondary=None, score=0.9, iou=0.9, distance=1.0, owner_sim=1.0,
                survey_agreement=1.0, flags=None, buildings=None):
    match = None
    if secondary is not None:
        match = {
            "score": score,
            "iou": iou,
            "centroid_distance_m": distance,
            "overlap_ratio": 0.9,
            "area_ratio": 0.9,
            "attribute_score": 0.9,
            "attribute_detail": {"owner_similarity": owner_sim, "survey_agreement": survey_agreement},
            "secondary_feature": secondary,
            "secondary_id": secondary.id,
            "ambiguous": False,
        }
    return {
        "parcel_id": primary.id,
        "primary": primary,
        "secondary": secondary,
        "match": match,
        "geometry_utm": primary.geom_utm,
        "geometry_source": "revenue_parcels",
        "geometry_reason": "legal record",
        "confidence": score,
        "confidence_band": "high" if score >= 0.8 else "medium",
        "buildings": buildings or [],
        "building_geometries": {},
        "survey_no": primary.props.get("survey_no"),
        "owner_name": primary.props.get("owner_name"),
        "land_use": primary.props.get("land_use"),
        "ward_no": "W14",
        "area_sqm": round(primary.geom_utm.area, 1),
        "recorded_area_sqm": None,
        "status": "needs_review",
        "flags": {
            "low_confidence": secondary is None or score < 0.6,
            "missing_survey": not primary.props.get("survey_no"),
            "area_diff": None,
            "ambiguous": False,
            **(flags or {}),
        },
        "conflict_ids": [],
    }


def test_shift_triggers_geometry_conflict():
    rev = make_revenue()
    mun = make_municipal(dx=14.0)
    conflicts = detect([make_record(rev, mun, distance=14.0)], LAYER_META)
    shift = [c for c in conflicts if c["type"] == "geometry_shift"]
    assert len(shift) == 1
    assert shift[0]["requires_human"] is True
    assert shift[0]["suggested_geometry_from"] == "municipal_utility_parcels"
    assert shift[0]["rule"] == "R-02-CENTROID"


def test_small_shift_does_not_trigger():
    rev = make_revenue()
    mun = make_municipal(dx=3.0)
    conflicts = detect([make_record(rev, mun, distance=3.0)], LAYER_META)
    assert not [c for c in conflicts if c["type"] == "geometry_shift"]


def test_duplicate_survey_numbers_flag_both_parcels():
    a = make_revenue("REV-1", survey="PN-0042")
    b = make_revenue("REV-2", dx=60, survey="PN-0042")
    conflicts = detect([make_record(a, make_municipal("M1", survey="PN-0042")),
                        make_record(b, make_municipal("M2", dx=60, survey="PN-0042"))], LAYER_META)
    dup = [c for c in conflicts if c["type"] == "duplicate_identifier"]
    assert {c["parcel_id"] for c in dup} == {"REV-1", "REV-2"}
    assert all(c["requires_human"] for c in dup)


def test_missing_survey_number_is_flagged():
    rev = make_revenue(survey="")
    conflicts = detect([make_record(rev, make_municipal(survey=""))], LAYER_META)
    missing = [c for c in conflicts if c["type"] == "missing_survey_no"]
    assert len(missing) == 1
    assert missing[0]["rule"] == "R-05-MISSING"


def test_boundary_overlap_flagged_for_both_parcels():
    a = make_revenue("REV-1")
    b_geom = box(BASE_X + 40, BASE_Y, BASE_X + 88, BASE_Y + 40)
    from conftest import make_feature

    b = make_feature("REV-2", b_geom, {"survey_no": "PN-0002", "owner_name": "Sunita Jadhav"}, "revenue_parcels")
    conflicts = detect(
        [
            make_record(a, make_municipal()),
            make_record(b, make_municipal("M2", dx=40, survey="PN-0002")),
        ],
        LAYER_META,
    )
    overlap = [c for c in conflicts if c["type"] == "boundary_overlap"]
    assert {c["parcel_id"] for c in overlap} == {"REV-1", "REV-2"}
    assert all(c["requires_human"] for c in overlap)


def test_owner_mismatch_with_matching_survey_is_auto_resolved():
    rev = make_revenue(owner="Ramesh Patil")
    mun = make_municipal(owner="Sunita Jadhav")
    conflicts = detect([make_record(rev, mun, owner_sim=0.1)], LAYER_META)
    attr = [c for c in conflicts if c["type"] == "attribute_mismatch"]
    assert len(attr) == 1
    assert attr[0]["requires_human"] is False
    assert attr[0]["status"] == "auto_resolved"


def test_low_confidence_match_needs_officer():
    rev = make_revenue()
    mun = make_municipal(dx=20)
    conflicts = detect([make_record(rev, mun, score=0.35, distance=20)], LAYER_META)
    low = [c for c in conflicts if c["type"] == "low_confidence_match"]
    assert len(low) == 1
    assert low[0]["requires_human"] is True


def test_approving_shift_adopts_municipal_geometry_and_logs():
    rev = make_revenue()
    mun = make_municipal(dx=14.0)
    record = make_record(rev, mun, distance=14.0)
    conflicts = detect([record], LAYER_META)
    result = {"records": [record], "conflicts": conflicts, "audit": [], "stats": {"approved_by_officer": 0, "rejected": 0, "conflicts_open": len(conflicts)}, "harmonized": {"type": "FeatureCollection", "features": []}}
    shift = next(c for c in conflicts if c["type"] == "geometry_shift")

    updated = apply_decision(result, shift["id"], "approve", "Ana Sathe", "field check ok")
    record = updated["records"][0]
    assert record["geometry_source"] == "municipal_utility_parcels"
    assert record["status"] == "approved_by_officer"
    entry = updated["audit"][-1]
    assert entry["action"] == "officer_approve"
    assert entry["actor"] == "Ana Sathe"
    assert entry["rule"] == "R-02-CENTROID"
    assert entry["field"] == "geometry"
    assert updated["conflicts"][0]["status"] == "approved"


def test_rejecting_restores_revenue_geometry_and_logs():
    rev = make_revenue()
    mun = make_municipal(dx=14.0)
    record = make_record(rev, mun, distance=14.0)
    conflicts = detect([record], LAYER_META)
    record["geometry_utm"] = mun.geom_utm
    record["geometry_source"] = "municipal_utility_parcels"
    result = {"records": [record], "conflicts": conflicts, "audit": [], "stats": {"approved_by_officer": 0, "rejected": 0, "conflicts_open": len(conflicts)}, "harmonized": {"type": "FeatureCollection", "features": []}}
    shift = next(c for c in conflicts if c["type"] == "geometry_shift")

    updated = apply_decision(result, shift["id"], "reject", "Ana Sathe", "survey pending")
    record = updated["records"][0]
    assert record["geometry_source"] == "revenue_parcels"
    assert record["geometry_utm"].equals(rev.geom_utm)
    assert updated["audit"][-1]["action"] == "officer_reject"
    assert updated["conflicts"][0]["status"] == "rejected"


def test_decided_conflict_cannot_be_decided_again():
    rev = make_revenue()
    mun = make_municipal(dx=14.0)
    record = make_record(rev, mun, distance=14.0)
    conflicts = detect([record], LAYER_META)
    result = {"records": [record], "conflicts": conflicts, "audit": [], "stats": {"approved_by_officer": 0, "rejected": 0, "conflicts_open": len(conflicts)}, "harmonized": {"type": "FeatureCollection", "features": []}}
    shift = next(c for c in conflicts if c["type"] == "geometry_shift")
    apply_decision(result, shift["id"], "reject", "Ana Sathe")
    try:
        apply_decision(result, shift["id"], "approve", "Ana Sathe")
    except ValueError as exc:
        assert "already" in str(exc)
    else:
        raise AssertionError("second decision should fail")
