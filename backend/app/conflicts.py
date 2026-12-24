"""Conflict detection and rule-based resolution.

Each rule is explicit, named and returned with the conflict so an officer can see
why the system did what it did. Rules that can be applied safely are auto-resolved
and logged. The rest are queued for human decision.
"""
from __future__ import annotations

from typing import Any

from .geo import overlap_ratio, text_similarity
from .matching import AUTO_ACCEPT, REVIEW_FLOOR

RULES = [
    {
        "code": "R-01-IOU",
        "name": "Geometry agreement",
        "text": "A pair is a match when IoU >= 0.55 or at least 65% of the smaller parcel overlaps.",
        "auto": False,
    },
    {
        "code": "R-02-CENTROID",
        "name": "Shift rule",
        "text": "If matched parcels are more than 10 m apart at the centroid, keep the legal (revenue) geometry and flag the shift for an officer.",
        "auto": False,
    },
    {
        "code": "R-03-OVERLAP",
        "name": "Boundary overlap rule",
        "text": "If two harmonised parcels overlap by more than 5% of the smaller parcel, flag both. Overlap is never trimmed silently.",
        "auto": False,
    },
    {
        "code": "R-04-DUPLICATE",
        "name": "Duplicate identifier rule",
        "text": "The same survey number on two parcels is flagged. The system never guesses which record is correct.",
        "auto": False,
    },
    {
        "code": "R-05-MISSING",
        "name": "Missing attribute rule",
        "text": "A parcel without a survey number is flagged. Other sources cannot supply a legal identifier.",
        "auto": False,
    },
    {
        "code": "R-06-OWNER",
        "name": "Attribute agreement rule",
        "text": "Owner name similarity below 0.60 is flagged. Writing variants are auto-merged only when survey numbers agree.",
        "auto": True,
    },
    {
        "code": "R-07-AREA",
        "name": "Area tolerance rule",
        "text": "An area difference over 20% is flagged. Up to 20% the surveyed area is adopted and the change is logged.",
        "auto": True,
    },
    {
        "code": "R-08-CONFIDENCE",
        "name": "Confidence rule",
        "text": "A match below 0.60 confidence is flagged for review. 0.60-0.80 needs a check. 0.80+ can be auto-approved.",
        "auto": False,
    },
    {
        "code": "R-09-ONE2MANY",
        "name": "Ambiguity rule",
        "text": "If two or more candidates score 0.60 or more, the best is suggested but an officer decides.",
        "auto": False,
    },
]

GEOMETRY_SHIFT_M = 10.0
OVERLAP_PERCENT = 0.05
AREA_TOLERANCE = 0.20
OWNER_FLOOR = 0.60


def _evidence(record: dict, layer_meta: dict[str, dict]) -> list[dict]:
    """The per-source evidence bundle shown next to a conflict on the map."""
    out = []
    primary = record["primary"]
    out.append(
        {
            "source": "revenue_parcels",
            "label": layer_meta.get("revenue_parcels", {}).get("label", "Revenue parcels"),
            "id": primary.id,
            "geometry": primary.geom_wgs84,
            "attributes": {
                "survey_no": primary.props.get("survey_no"),
                "owner_name": primary.props.get("owner_name"),
                "land_use": primary.props.get("land_use"),
                "recorded_area_sqm": primary.props.get("recorded_area_sqm"),
                "ward_no": primary.props.get("ward_no"),
            },
        }
    )
    match = record.get("match") or {}
    secondary = match.get("secondary_feature")
    if secondary is not None:
        out.append(
            {
                "source": "municipal_utility_parcels",
                "label": layer_meta.get("municipal_utility_parcels", {}).get("label", "Municipal utility parcels"),
                "id": secondary.id,
                "geometry": secondary.geom_wgs84,
                "attributes": {
                    "municipal_uid": secondary.id,
                    "survey_no": secondary.props.get("survey_no"),
                    "owner_name": secondary.props.get("owner_name"),
                    "use_class": secondary.props.get("use_class"),
                    "ward_no": secondary.props.get("ward_no"),
                },
            }
        )
    if record["buildings"]:
        top = record["buildings"][0]
        out.append(
            {
                "source": "building_extraction",
                "label": "Extracted buildings (ortho + DSM)",
                "id": top["id"],
                "geometry": record["building_geometries"].get(top["id"]),
                "attributes": {
                    "buildings_in_parcel": len(record["buildings"]),
                    "building_area_sqm": round(sum(b["area_sqm"] for b in record["buildings"]), 1),
                    "tallest_m": max(b.get("height_m") or 0 for b in record["buildings"]),
                    "best_share": top["share_in_parcel"],
                },
            }
        )
    return out


def _metrics(record: dict) -> dict:
    m = record.get("match") or {}
    return {
        "score": m.get("score"),
        "iou": m.get("iou"),
        "centroid_distance_m": m.get("centroid_distance_m"),
        "overlap_ratio": m.get("overlap_ratio"),
        "area_ratio": m.get("area_ratio"),
        "attribute_score": m.get("attribute_score"),
    }


def detect(records: list[dict], layer_meta: dict[str, dict]) -> list[dict]:
    conflicts: list[dict] = []
    by_survey: dict[str, list[dict]] = {}

    def add(record: dict, ctype: str, severity: str, title: str, description: str, rule: str,
            requires_human: bool, suggested_action: str, suggested_geometry_from: str | None = None,
            extra: dict | None = None, auto_note: str | None = None) -> None:
        conflicts.append(
            {
                "parcel_id": record["parcel_id"],
                "type": ctype,
                "severity": severity,
                "title": title,
                "description": description,
                "rule": rule,
                "requires_human": requires_human,
                "suggested_action": suggested_action,
                "suggested_geometry_from": suggested_geometry_from,
                "confidence": record["confidence"],
                "metrics": _metrics(record),
                "evidence": _evidence(record, layer_meta),
                "auto_note": auto_note,
                "status": "open" if requires_human else "auto_resolved",
                "decision": None,
            }
        )

    for record in records:
        match = record.get("match") or {}
        secondary = match.get("secondary_feature")
        score = float(match.get("score") or 0.0)
        survey = record.get("survey_no") or ""
        name = survey or record["parcel_id"]
        if survey:
            by_survey.setdefault(survey, []).append(record)

        if record["flags"].get("low_confidence"):
            if secondary is None:
                add(
                    record, "unmatched_parcel", "high",
                    f"No municipal match for {name}",
                    "The parcel has no counterpart in the municipal utility layer within the overlap floor. It is kept from the revenue record and sent for review.",
                    "R-08-CONFIDENCE", True, "review",
                )
            else:
                add(
                    record, "low_confidence_match", "high",
                    f"Low confidence match for {name}",
                    f"The best municipal candidate scored {score:.2f}, below the review floor of {REVIEW_FLOOR:.2f}. The geometry and the record do not agree enough to accept automatically.",
                    "R-08-CONFIDENCE", True, "review",
                )
        elif score < AUTO_ACCEPT and secondary is not None:
            add(
                record, "confidence_review", "medium",
                f"Match needs officer check for {name}",
                f"The match scored {score:.2f}. It is above the review floor but below the auto-accept threshold of {AUTO_ACCEPT:.2f}.",
                "R-08-CONFIDENCE", True, "approve",
            )

        if secondary is not None and (match.get("centroid_distance_m") or 0) > GEOMETRY_SHIFT_M:
            add(
                record, "geometry_shift", "high",
                f"Parcel shifted by {match['centroid_distance_m']:.1f} m: {name}",
                "Revenue and municipal geometry disagree beyond the 10 m tolerance. The legal geometry is kept until an officer approves the survey geometry.",
                "R-02-CENTROID", True, "approve", suggested_geometry_from="municipal_utility_parcels",
            )

        if secondary is not None and match.get("ambiguous") and score >= REVIEW_FLOOR:
            add(
                record, "ambiguous_match", "medium",
                f"Several candidates fit {name}",
                "More than one municipal parcel scores above the review floor. The best one is suggested, but the choice needs an officer.",
                "R-09-ONE2MANY", True, "review",
            )

        attr_detail = match.get("attribute_detail") or {}
        if attr_detail.get("owner_similarity") is not None and secondary is not None:
            if attr_detail["owner_similarity"] < OWNER_FLOOR:
                both_surveys_agree = attr_detail.get("survey_agreement") == 1.0
                if both_surveys_agree:
                    add(
                        record, "attribute_mismatch", "low",
                        f"Owner name differs for {name}",
                        "Survey numbers agree, so the legal register value is kept and the municipal spelling is recorded as a variant.",
                        "R-06-OWNER", False, "keep_revenue", auto_note="auto-merged writing variant; revenue value kept",
                    )
                else:
                    add(
                        record, "attribute_mismatch", "medium",
                        f"Owner name disagrees for {name}",
                        "Owner names differ and survey numbers do not confirm the pair. An officer must check the register.",
                        "R-06-OWNER", True, "review",
                    )

        area_diff = record["flags"].get("area_diff")
        if area_diff is not None and area_diff > AREA_TOLERANCE:
            add(
                record, "area_discrepancy", "low",
                f"Recorded area differs by {area_diff:.0%} for {name}",
                "The recorded area and the surveyed geometry differ beyond tolerance. The surveyed area is written to the harmonised layer and the change is logged.",
                "R-07-AREA", False, "adopt_surveyed_area", auto_note="surveyed area adopted",
            )

        if record["flags"].get("missing_survey"):
            add(
                record, "missing_survey_no", "medium",
                f"Survey number missing for {record['parcel_id']}",
                "The revenue register has no survey number for this parcel. Other layers cannot supply a legal identifier, so an officer must add it.",
                "R-05-MISSING", True, "review",
            )

    # Duplicate identifiers.
    for survey, group in by_survey.items():
        if len(group) > 1:
            for record in group:
                others = [r["parcel_id"] for r in group if r["parcel_id"] != record["parcel_id"]]
                add(
                    record, "duplicate_identifier", "high",
                    f"Survey number {survey} is used {len(group)} times",
                    f"Also used by {', '.join(others)}. Duplicate survey numbers must be resolved from the mutation register, not by geometry.",
                    "R-04-DUPLICATE", True, "review",
                )

    # Pairwise boundary overlaps with a spatial pre-filter.
    from shapely.strtree import STRtree

    geoms = [r["geometry_utm"] for r in records]
    if geoms:
        tree = STRtree(geoms)
        seen: set[tuple[str, str]] = set()
        for i, record in enumerate(records):
            for j in tree.query(record["geometry_utm"], predicate="intersects"):
                j = int(j)
                if j <= i:
                    continue
                other = records[j]
                ratio = overlap_ratio(record["geometry_utm"], other["geometry_utm"])
                if ratio <= OVERLAP_PERCENT:
                    continue
                key = tuple(sorted([record["parcel_id"], other["parcel_id"]]))
                if key in seen:
                    continue
                seen.add(key)
                add(
                    record, "boundary_overlap", "high",
                    f"Boundary overlap with {other['parcel_id']} ({ratio:.0%})",
                    f"{record['parcel_id']} and {other['parcel_id']} overlap by {ratio:.0%} of the smaller parcel. Overlap is flagged for both; nothing is trimmed automatically.",
                    "R-03-OVERLAP", True, "review", extra={"other_parcel_id": other["parcel_id"]},
                )
                add(
                    other, "boundary_overlap", "high",
                    f"Boundary overlap with {record['parcel_id']} ({ratio:.0%})",
                    f"{other['parcel_id']} and {record['parcel_id']} overlap by {ratio:.0%} of the smaller parcel. Overlap is flagged for both; nothing is trimmed automatically.",
                    "R-03-OVERLAP", True, "review", extra={"other_parcel_id": record["parcel_id"]},
                )

    conflicts.sort(key=lambda c: (not c["requires_human"], c["parcel_id"], c["type"]))
    for idx, conflict in enumerate(conflicts, start=1):
        conflict["id"] = f"CF-{idx:04d}"
    return conflicts
