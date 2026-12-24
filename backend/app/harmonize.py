"""The harmonisation pipeline: ingest -> extract -> match -> resolve -> log."""
from __future__ import annotations

import datetime as dt
import json
import time
from pathlib import Path
from typing import Any

from shapely.strtree import STRtree

from . import conflicts as conflict_rules
from .extract import extract_buildings
from .geo import UTM43N, norm_survey_no, round_coords, to_wgs84
from .ingest import Dataset
from .matching import (
    AUTO_ACCEPT,
    REVIEW_FLOOR,
    attach_buildings,
    band,
    match_buildings,
    match_parcels,
)


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def _entry(action: str, **kwargs: Any) -> dict:
    return {
        "id": None,
        "ts": _now(),
        "actor": kwargs.pop("actor", "system"),
        "action": action,
        **kwargs,
    }


def _nearest_distance(point, geoms: list, tree) -> float | None:
    if not geoms:
        return None
    try:
        idx, dist = tree.query_nearest(point, return_distance=True)
        idx = int(idx[0]) if hasattr(idx, "__len__") else int(idx)
        return round(float(dist[0] if hasattr(dist, "__len__") else dist), 2)
    except Exception:
        return None


def _control_check(points: list, targets: list) -> dict:
    if not points or not targets:
        return {"points": len(points), "mean_offset_m": None, "max_offset_m": None}
    geoms = [t.geom_utm for t in targets]
    tree = STRtree(geoms)
    ds = [d for p in points if (d := _nearest_distance(p.geom_utm, geoms, tree)) is not None]
    if not ds:
        return {"points": len(points), "mean_offset_m": None, "max_offset_m": None}
    return {
        "points": len(points),
        "mean_offset_m": round(sum(ds) / len(ds), 2),
        "max_offset_m": round(max(ds), 2),
    }


def run_pipeline(dataset: Dataset) -> dict:
    started = time.perf_counter()
    steps: list[dict] = []

    # 1. Feature extraction from ortho + DSM/DTM.
    t0 = time.perf_counter()
    extracted_raw, extraction_stats = extract_buildings(dataset.data_dir)
    steps.append({"step": "feature_extraction", "label": "Ortho + DSM/DTM feature extraction", "ms": round((time.perf_counter() - t0) * 1000)})

    class Extracted:
        def __init__(self, item: dict):
            self.id = item["id"]
            self.geom_utm = item["geometry_utm"]
            self.props = item["props"]
            self.geom_wgs84 = item["geometry_wgs84"]

    extracted = [Extracted(e) for e in extracted_raw]

    revenue = dataset.layer("revenue_parcels").features
    municipal = dataset.layer("municipal_utility_parcels").features
    drone = dataset.layer("drone_footprints").features

    # 2. Spatial matching across sources.
    t0 = time.perf_counter()
    matches = match_parcels(revenue, municipal)
    building_matches, building_match_stats = match_buildings(drone, extracted)
    attachment = attach_buildings(revenue, extracted)
    steps.append({"step": "matching", "label": "Cross-source spatial matching and confidence scoring", "ms": round((time.perf_counter() - t0) * 1000)})

    building_by_id = {e.id: e for e in extracted}
    layer_meta = {k: layer.summary() for k, layer in dataset.layers.items()}

    records: list[dict] = []
    for pf in revenue:
        result = matches.get(pf.id, {})
        best = result.get("best")
        secondary = best.get("secondary_feature") if best else None
        score = float(best["score"]) if best else 0.0
        linked = attachment.get(pf.id, [])
        has_survey = bool(pf.props.get("survey_no"))
        recorded_area = _to_float(pf.props.get("recorded_area_sqm"))
        area = float(pf.geom_utm.area)
        area_diff = abs(recorded_area - area) / max(recorded_area, area) if recorded_area else None

        building_evidence = 0.0
        if linked:
            building_evidence = round(sum(b["share_in_parcel"] for b in linked) / len(linked), 4)
        if secondary is not None:
            confidence = round(0.85 * score + 0.15 * min(1.0, building_evidence), 4)
        else:
            confidence = round(0.30 + 0.10 * min(1.0, building_evidence), 4)

        chosen_geom = pf.geom_utm
        geometry_source = "revenue_parcels"
        geometry_reason = "revenue geometry is the legal record and no rule overrode it"
        if best and best["iou"] >= 0.90:
            chosen_geom = secondary.geom_utm
            geometry_source = "municipal_utility_parcels"
            geometry_reason = f"municipal survey adopted: IoU {best['iou']:.2f} with the revenue parcel"

        conflict_ids: list[str] = []
        records.append(
            {
                "parcel_id": pf.id,
                "primary": pf,
                "secondary": secondary,
                "match": {**(best or {}), "secondary_feature": secondary} if best else None,
                "candidates": result.get("candidates", []),
                "geometry_utm": chosen_geom,
                "geometry_source": geometry_source,
                "geometry_reason": geometry_reason,
                "confidence": confidence,
                "confidence_band": band(confidence),
                "buildings": linked,
                "building_geometries": {b["id"]: building_by_id[b["id"]].geom_wgs84 for b in linked if b["id"] in building_by_id},
                "survey_no": pf.props.get("survey_no") or (secondary.props.get("survey_no") if secondary else ""),
                "owner_name": pf.props.get("owner_name") or (secondary.props.get("owner_name") if secondary else ""),
                "land_use": pf.props.get("land_use") or (secondary.props.get("land_use") if secondary else ""),
                "ward_no": pf.props.get("ward_no") or (secondary.props.get("ward_no") if secondary else ""),
                "area_sqm": round(area, 1),
                "recorded_area_sqm": recorded_area,
                "status": "needs_review",
                "flags": {
                    "low_confidence": secondary is None or score < REVIEW_FLOOR,
                    "missing_survey": not has_survey,
                    "area_diff": area_diff,
                    "ambiguous": bool(best and result.get("ambiguous")),
                },
                "conflict_ids": conflict_ids,
            }
        )

    # 3. Conflict detection.
    t0 = time.perf_counter()
    conflict_list = conflict_rules.detect(records, layer_meta)
    by_parcel: dict[str, list[dict]] = {}
    for c in conflict_list:
        by_parcel.setdefault(c["parcel_id"], []).append(c)
    for record in records:
        items = by_parcel.get(record["parcel_id"], [])
        record["conflict_ids"] = [c["id"] for c in items]
        record["conflict_count"] = len(items)
        human = [c for c in items if c["requires_human"]]
        if human:
            record["status"] = "needs_review"
            record["review_reason"] = human[0]["title"]
        elif record["confidence"] >= AUTO_ACCEPT:
            record["status"] = "auto_approved"
        else:
            record["status"] = "needs_review"
            record["review_reason"] = "confidence below auto-accept threshold"
    steps.append({"step": "conflict_detection", "label": "Conflict detection with explicit rules", "ms": round((time.perf_counter() - t0) * 1000)})

    # 4. Audit trail. Ingest entries already describe a change; stamp them for display.
    audit: list[dict] = []
    for entry in dataset.audit:
        item = dict(entry)
        item.setdefault("ts", _now())
        item.setdefault("actor", "system")
        audit.append(item)
    audit.append(
        _entry(
            "feature_extraction",
            from_source="ortho.tif + dsm.tif + dtm.tif",
            to_source="building_extraction",
            reason=(
                f"nDSM > {extraction_stats['ndsm_threshold_m']} m, vegetation rejected "
                f"({extraction_stats['vegetation_rejected_px']} px), {extraction_stats['footprints']} footprints kept"
            ),
            confidence=0.9,
        )
    )
    for record in records:
        m = record.get("match")
        if m and record.get("secondary") is not None:
            audit.append(
                _entry(
                    "match",
                    parcel_id=record["parcel_id"],
                    from_source=record["secondary"].layer,
                    to_source=record["primary"].layer,
                    field="geometry+attributes",
                    old_value=record["secondary"].id,
                    new_value=record["parcel_id"],
                    reason=(
                        f"IoU {m['iou']:.2f}, centroid {m['centroid_distance_m']:.1f} m, "
                        f"attribute agreement {m['attribute_score']:.2f}; match score {m['score']:.2f}"
                    ),
                    rule="R-01-IOU",
                    confidence=m["score"],
                    actor="matcher",
                )
            )
        if record["geometry_source"] != "revenue_parcels":
            audit.append(
                _entry(
                    "geometry_change",
                    parcel_id=record["parcel_id"],
                    from_source="revenue_parcels",
                    to_source=record["geometry_source"],
                    field="geometry",
                    reason=record["geometry_reason"],
                    rule="R-01-IOU",
                    confidence=record["confidence"],
                )
            )
    for c in conflict_list:
        audit.append(
            _entry(
                "conflict_auto_resolved" if not c["requires_human"] else "conflict_flagged",
                parcel_id=c["parcel_id"],
                from_source=", ".join(e["source"] for e in c["evidence"]),
                to_source="harmonised_cadastral",
                field=c["type"],
                reason=f"{c['rule']}: {c['description']}" + (f" Resolution: {c['auto_note']}." if c["auto_note"] else ""),
                confidence=c["confidence"],
                actor="rules",
                conflict_id=c["id"],
            )
        )
    for idx, entry in enumerate(audit, start=1):
        entry["id"] = f"AL-{idx:05d}"

    elapsed_ms = round((time.perf_counter() - started) * 1000)
    steps.append({"step": "total", "label": "Total harmonisation", "ms": elapsed_ms})

    stats = {
        "parcels": len(records),
        "matched": sum(1 for r in records if r["secondary"] is not None),
        "auto_approved": sum(1 for r in records if r["status"] == "auto_approved"),
        "needs_review": sum(1 for r in records if r["status"] == "needs_review"),
        "approved_by_officer": 0,
        "rejected": 0,
        "mean_confidence": round(sum(r["confidence"] for r in records) / len(records), 3) if records else 0.0,
        "conflicts_open": sum(1 for c in conflict_list if c["requires_human"]),
        "conflicts_auto_resolved": sum(1 for c in conflict_list if not c["requires_human"]),
        "layers_ingested": len(dataset.layers),
        "sources": [dataset.layers[k].label for k in dataset.layers],
        "extraction": extraction_stats,
        "building_validation": building_match_stats,
        "control_check": {
            "gt_vs_extracted": _control_check(dataset.layer("ground_truth_points").features, extracted),
            "gnss_vs_revenue": _control_check(dataset.layer("gnss_control_points").features, revenue),
        },
        "timings": steps,
        "elapsed_ms": elapsed_ms,
        "thresholds": {"auto_accept": AUTO_ACCEPT, "review_floor": REVIEW_FLOOR, "shift_m": conflict_rules.GEOMETRY_SHIFT_M},
    }

    result = {
        "harmonized": records_to_geojson(records),
        "conflicts": conflict_list,
        "audit": audit,
        "stats": stats,
        "records": records,
        "extracted": {
            "type": "FeatureCollection",
            "name": "building_extraction",
            "features": [
                {
                    "type": "Feature",
                    "id": e.id,
                    "geometry": e.geom_wgs84,
                    "properties": {**e.props, "matched_drone_id": building_matches.get(e.id, {}).get("drone_id"), "iou_vs_drone": building_matches.get(e.id, {}).get("iou")},
                }
                for e in extracted
            ],
        },
        "rules": conflict_rules.RULES,
        "layer_meta": layer_meta,
    }
    _persist(dataset, result)
    return result


def _to_float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def records_to_geojson(records: list[dict]) -> dict:
    features = []
    for r in records:
        props = {
            "parcel_id": r["parcel_id"],
            "survey_no": r["survey_no"] or None,
            "owner_name": r["owner_name"] or None,
            "land_use": r["land_use"] or None,
            "ward_no": r["ward_no"] or None,
            "area_sqm": r["area_sqm"],
            "recorded_area_sqm": r["recorded_area_sqm"],
            "geometry_source": r["geometry_source"],
            "confidence": r["confidence"],
            "confidence_band": r["confidence_band"],
            "status": r["status"],
            "match_score": (r["match"] or {}).get("score"),
            "match_iou": (r["match"] or {}).get("iou"),
            "match_distance_m": (r["match"] or {}).get("centroid_distance_m"),
            "matched_source_id": r["secondary"].id if r["secondary"] is not None else None,
            "sources": _sources(r),
            "building_count": len(r["buildings"]),
            "building_area_sqm": round(sum(b["area_sqm"] for b in r["buildings"]), 1),
            "conflict_count": r.get("conflict_count", 0),
            "conflict_ids": r.get("conflict_ids", []),
            "review_reason": r.get("review_reason"),
            "officer_decision": r.get("officer_decision"),
        }
        features.append(
            {
                "type": "Feature",
                "id": r["parcel_id"],
                "geometry": round_coords(to_wgs84(r["geometry_utm"], UTM43N)),
                "properties": props,
            }
        )
    return {"type": "FeatureCollection", "name": "harmonized_cadastral", "features": features}


def _sources(record: dict) -> list[str]:
    src = ["revenue_parcels"]
    if record["secondary"] is not None:
        src.append("municipal_utility_parcels")
    if record["buildings"]:
        src.append("ortho+dsm+dtm")
    return src


def apply_decision(result: dict, conflict_id: str, action: str, officer: str, note: str = "") -> dict:
    """Officer approves or rejects one suggested match. Always writes an audit entry."""
    conflict = next((c for c in result["conflicts"] if c["id"] == conflict_id), None)
    if conflict is None:
        raise KeyError(conflict_id)
    if action not in ("approve", "reject"):
        raise ValueError("action must be approve or reject")
    if not conflict["requires_human"]:
        raise ValueError("conflict was auto-resolved and needs no officer decision")
    if conflict["status"] != "open":
        raise ValueError(f"conflict is already {conflict['status']}")

    record = next((r for r in result["records"] if r["parcel_id"] == conflict["parcel_id"]), None)
    if record is None:
        raise KeyError(conflict["parcel_id"])

    old_geometry_source = record["geometry_source"]
    field = "match"
    old_value = record["parcel_id"]
    new_value = record["secondary"].id if record["secondary"] is not None else None
    reason = f"officer {action}d suggestion for {conflict['type']}"

    if action == "approve":
        conflict["status"] = "approved"
        record["status"] = "approved_by_officer"
        record["officer_decision"] = "approved"
        if conflict["suggested_geometry_from"] == "municipal_utility_parcels" and record["secondary"] is not None:
            record["geometry_utm"] = record["secondary"].geom_utm
            record["geometry_source"] = "municipal_utility_parcels"
            field = "geometry"
            reason += "; adopted municipal survey geometry"
        for other in result["conflicts"]:
            if other["parcel_id"] == record["parcel_id"] and other["id"] != conflict_id and other["status"] == "open":
                pass  # other conflicts stay open on purpose
    else:
        conflict["status"] = "rejected"
        record["status"] = "rejected"
        record["officer_decision"] = "rejected"
        # Rejection always restores the legal revenue geometry.
        if record["secondary"] is not None and record["geometry_source"] != "revenue_parcels":
            record["geometry_utm"] = record["primary"].geom_utm
            record["geometry_source"] = "revenue_parcels"
        new_value = None
        reason = f"officer rejected suggestion for {conflict['type']}; revenue record kept"

    conflict["decision"] = {"action": action, "officer": officer, "note": note, "ts": _now()}

    entry = _entry(
        f"officer_{action}",
        actor=officer,
        parcel_id=record["parcel_id"],
        from_source=old_geometry_source if field == "geometry" else (record["secondary"].layer if record["secondary"] else "revenue_parcels"),
        to_source=record["geometry_source"],
        field=field,
        old_value=old_value,
        new_value=new_value,
        reason=reason + (f" | note: {note}" if note else ""),
        rule=conflict["rule"],
        confidence=record["confidence"],
        conflict_id=conflict_id,
    )
    entry["id"] = f"AL-{len(result['audit']) + 1:05d}"
    result["audit"].append(entry)

    # Refresh derived outputs.
    result["harmonized"] = records_to_geojson(result["records"])
    result["stats"]["approved_by_officer"] = sum(1 for r in result["records"] if r["status"] == "approved_by_officer")
    result["stats"]["rejected"] = sum(1 for r in result["records"] if r["status"] == "rejected")
    result["stats"]["needs_review"] = sum(1 for r in result["records"] if r["status"] == "needs_review")
    result["stats"]["auto_approved"] = sum(1 for r in result["records"] if r["status"] == "auto_approved")
    result["stats"]["conflicts_open"] = sum(1 for c in result["conflicts"] if c["status"] == "open")
    return result


def _persist(dataset: Dataset, result: dict) -> None:
    out = dataset.data_dir.parent / "output"
    out.mkdir(parents=True, exist_ok=True)
    try:
        (out / "harmonized_cadastral.geojson").write_text(json.dumps(result["harmonized"]), encoding="utf-8")
        (out / "conflicts.json").write_text(json.dumps(result["conflicts"], indent=1), encoding="utf-8")
        (out / "audit_log.json").write_text(json.dumps(result["audit"], indent=1), encoding="utf-8")
        (out / "report.json").write_text(json.dumps(result["stats"], indent=1), encoding="utf-8")
    except OSError:
        pass


def persist_state(dataset: Dataset, result: dict) -> None:
    _persist(dataset, result)
