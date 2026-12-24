from __future__ import annotations


def test_all_sources_are_ingested_with_crs_metadata(sample_dataset):
    assert set(sample_dataset.layers) == {
        "revenue_parcels",
        "municipal_utility_parcels",
        "drone_footprints",
        "ground_truth_points",
        "gnss_control_points",
    }
    assert sample_dataset.layer("revenue_parcels").count == 120
    assert sample_dataset.layer("municipal_utility_parcels").count == 120
    crs_values = {layer.declared_crs for layer in sample_dataset.layers.values()}
    assert len(crs_values) >= 3  # WGS84, UTM and the local grid are all present
    assert any(entry["action"] == "crs_transform" for entry in sample_dataset.audit)


def test_crs_normalisation_aligns_the_local_grid(pipeline_result):
    records = pipeline_result["records"]
    distances = [r["match"]["centroid_distance_m"] for r in records if r["match"]]
    assert distances
    # The local grid carries a legacy offset; after normalisation it must be small.
    assert sorted(distances)[len(distances) // 2] < 10
    assert max(distances) < 30


def test_pipeline_matches_most_parcels_and_flags_some(pipeline_result):
    stats = pipeline_result["stats"]
    assert stats["parcels"] == 120
    assert stats["matched"] >= 110
    assert stats["conflicts_open"] > 0
    assert stats["auto_approved"] > 0
    assert stats["elapsed_ms"] < 15_000


def test_harmonized_output_is_well_formed(pipeline_result):
    fc = pipeline_result["harmonized"]
    assert fc["type"] == "FeatureCollection"
    ids = [f["properties"]["parcel_id"] for f in fc["features"]]
    assert len(ids) == len(set(ids))
    for feature in fc["features"]:
        props = feature["properties"]
        assert 0 <= props["confidence"] <= 1
        assert props["geometry_source"] in ("revenue_parcels", "municipal_utility_parcels")
        assert props["status"] in ("auto_approved", "needs_review", "approved_by_officer", "rejected")
        lon, lat = feature["geometry"]["coordinates"][0][0]
        assert 73.0 < lon < 75.0 and 18.0 < lat < 19.5


def test_evidence_contains_every_available_source(pipeline_result):
    conflict = next(c for c in pipeline_result["conflicts"] if c["requires_human"])
    sources = {item["source"] for item in conflict["evidence"]}
    assert "revenue_parcels" in sources
    assert "municipal_utility_parcels" in sources


def test_audit_trail_records_every_stage(pipeline_result):
    actions = {entry["action"] for entry in pipeline_result["audit"]}
    assert {"crs_transform", "feature_extraction", "match", "conflict_flagged"} <= actions
    for entry in pipeline_result["audit"]:
        assert entry["id"].startswith("AL-")
        assert entry["reason"]


def test_extraction_uses_ortho_to_reject_vegetation(pipeline_result):
    extraction = pipeline_result["stats"]["extraction"]
    assert extraction["footprints"] > 80
    assert extraction["vegetation_rejected_px"] > 0
    validation = pipeline_result["stats"]["building_validation"]
    assert validation["matched"] > 60
    assert validation["mean_iou"] > 0.6
