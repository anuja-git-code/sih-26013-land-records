"""Spatial matching and confidence scoring.

Matching is geometry-first with attribute agreement as a tie breaker, which is the
same order a careful GIS officer uses: does the shape line up, then does the record
agree. Scores are weighted, so every number in the UI can be explained.
"""
from __future__ import annotations

import math
from typing import Any

from shapely.strtree import STRtree

from .geo import (
    centroid_distance,
    iou,
    norm_survey_no,
    overlap_ratio,
    text_similarity,
)

WEIGHTS = {"overlap": 0.45, "centroid": 0.20, "attribute": 0.20, "area": 0.15}

# Explicit decision thresholds (also shown in the UI).
AUTO_ACCEPT = 0.80
REVIEW_FLOOR = 0.60
MATCH_OVERLAP_FLOOR = 0.15


def attribute_agreement(a: dict, b: dict) -> tuple[float, dict]:
    """Agreement between two records, with the parts kept for evidence."""
    sa, sb = norm_survey_no(a.get("survey_no")), norm_survey_no(b.get("survey_no"))
    survey_component: float | None = None
    if sa and sb:
        survey_component = 1.0 if sa == sb else 0.05
    owner_sim = text_similarity(a.get("owner_name"), b.get("owner_name"))
    land_use_match = None
    if a.get("land_use") and b.get("land_use"):
        land_use_match = 1.0 if str(a["land_use"]).strip().lower() == str(b["land_use"]).strip().lower() else 0.0

    if survey_component is None:
        score = 0.7 * owner_sim
    elif survey_component >= 0.95:
        score = max(survey_component, 0.35 * owner_sim + 0.65 * survey_component)
    else:
        # Different survey numbers: owner agreement can rescue a weak score, but not to 1.
        score = 0.45 * owner_sim
    if land_use_match == 0.0:
        score *= 0.95
    return round(min(1.0, max(0.0, score)), 4), {
        "survey_no_a": sa,
        "survey_no_b": sb,
        "survey_agreement": survey_component,
        "owner_similarity": round(owner_sim, 4),
        "land_use_agreement": land_use_match,
    }


def score_pair(a_geom, b_geom, a_props: dict, b_props: dict) -> dict:
    """Score one candidate pair on 0..1 and return the score parts."""
    iou_value = iou(a_geom, b_geom)
    overlap = overlap_ratio(a_geom, b_geom)
    dist = centroid_distance(a_geom, b_geom)
    centroid_component = math.exp(-dist / 25.0)
    area_ratio = min(a_geom.area, b_geom.area) / max(a_geom.area, b_geom.area) if max(a_geom.area, b_geom.area) else 0.0
    attr_score, attr_detail = attribute_agreement(a_props, b_props)

    score = (
        WEIGHTS["overlap"] * iou_value
        + WEIGHTS["centroid"] * centroid_component
        + WEIGHTS["attribute"] * attr_score
        + WEIGHTS["area"] * area_ratio
    )
    return {
        "score": round(float(min(1.0, max(0.0, score))), 4),
        "iou": round(iou_value, 4),
        "overlap_ratio": round(overlap, 4),
        "centroid_distance_m": round(dist, 2),
        "area_ratio": round(area_ratio, 4),
        "attribute_score": round(attr_score, 4),
        "attribute_detail": attr_detail,
        "components": {
            "overlap": round(WEIGHTS["overlap"] * iou_value, 4),
            "centroid": round(WEIGHTS["centroid"] * centroid_component, 4),
            "attribute": round(WEIGHTS["attribute"] * attr_score, 4),
            "area": round(WEIGHTS["area"] * area_ratio, 4),
        },
    }


def band(score: float) -> str:
    if score >= AUTO_ACCEPT:
        return "high"
    if score >= REVIEW_FLOOR:
        return "medium"
    return "low"


def match_parcels(primary: list, secondary: list) -> dict[str, dict]:
    """Match every primary parcel to the best secondary parcel.

    ``primary`` and ``secondary`` are lists of objects with ``id``/``geom_utm``/``props``
    (SourceFeature). Returns one result per primary id.
    """
    if not secondary:
        return {}
    geoms = [f.geom_utm for f in secondary]
    tree = STRtree(geoms)
    results: dict[str, dict] = {}

    for pf in primary:
        candidates: list[dict] = []
        for idx in tree.query(pf.geom_utm, predicate="intersects"):
            sf = secondary[int(idx)]
            area_ratio = min(pf.geom_utm.area, sf.geom_utm.area) / max(pf.geom_utm.area, sf.geom_utm.area)
            if area_ratio < 0.2:
                continue
            scored = score_pair(pf.geom_utm, sf.geom_utm, pf.props, sf.props)
            if scored["overlap_ratio"] < MATCH_OVERLAP_FLOOR:
                continue
            scored.update({"secondary_id": sf.id, "secondary_feature": sf})
            candidates.append(scored)
        candidates.sort(key=lambda c: c["score"], reverse=True)
        best = candidates[0] if candidates else None
        results[pf.id] = {
            "primary_id": pf.id,
            "best": best,
            "candidates": candidates[:4],
            "ambiguous": len([c for c in candidates if c["score"] >= REVIEW_FLOOR]) > 1,
        }
    return results


def match_buildings(drone: list, extracted: list) -> tuple[dict[str, dict], dict]:
    """Validate extracted footprints against drone footprints (IoU based)."""
    if not extracted or not drone:
        return {}, {"matched": 0, "mean_iou": 0.0, "drone_count": len(drone), "extracted_count": len(extracted)}
    tree = STRtree([d.geom_utm for d in drone])
    out: dict[str, dict] = {}
    ious: list[float] = []
    for ex in extracted:
        best = None
        for idx in tree.query(ex.geom_utm, predicate="intersects"):
            d = drone[int(idx)]
            value = iou(ex.geom_utm, d.geom_utm)
            if best is None or value > best["iou"]:
                best = {"drone_id": d.id, "iou": round(value, 4), "drone_height_m": d.props.get("height_m")}
        out[ex.id] = best or {"drone_id": None, "iou": 0.0}
        if best and best["iou"] >= 0.5:
            ious.append(best["iou"])
    stats = {
        "matched": len(ious),
        "mean_iou": round(sum(ious) / len(ious), 4) if ious else 0.0,
        "drone_count": len(drone),
        "extracted_count": len(extracted),
        "height_agreement": _height_agreement(out, drone, extracted),
    }
    return out, stats


def _height_agreement(matches: dict[str, dict], drone: list, extracted: list) -> float:
    by_id = {d.id: d for d in drone}
    diffs = []
    for ex in extracted:
        m = matches.get(ex.id)
        if not m or m["iou"] < 0.5:
            continue
        d = by_id.get(m["drone_id"])
        if d and d.props.get("height_m"):
            diffs.append(abs(float(d.props["height_m"]) - float(ex.props["height_m"])))
    if not diffs:
        return 0.0
    mean_diff = sum(diffs) / len(diffs)
    return round(max(0.0, 1.0 - mean_diff / 5.0), 4)


def attach_buildings(parcels: list, buildings: list) -> dict[str, list[dict]]:
    """Link each building to the parcel that contains it, else to the best overlap."""
    if not buildings:
        return {}
    tree = STRtree([b.geom_utm for b in buildings])
    out: dict[str, list[dict]] = {}
    for p in parcels:
        linked = []
        for idx in tree.query(p.geom_utm, predicate="intersects"):
            b = buildings[int(idx)]
            contains = p.geom_utm.contains(b.geom_utm.centroid)
            shared = p.geom_utm.intersection(b.geom_utm).area
            share = shared / b.geom_utm.area if b.geom_utm.area else 0.0
            if not contains and share < 0.4:
                continue
            linked.append(
                {
                    "id": b.id,
                    "area_sqm": round(b.geom_utm.area, 1),
                    "share_in_parcel": round(float(share), 3),
                    "confidence": 1.0 if contains else round(float(share), 3),
                    "height_m": b.props.get("height_m"),
                }
            )
        linked.sort(key=lambda x: x["area_sqm"], reverse=True)
        out[p.id] = linked
    return out
