"""Ingest every vector source, detect its CRS and normalise attributes.

The result is a ``Dataset`` with all geometries already in the metric working CRS,
so downstream matching never deals with coordinates in different systems.
"""
from __future__ import annotations

import csv
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from shapely.geometry import shape

from .geo import (
    canon_land_use,
    norm_survey_no,
    resolve_crs,
    round_coords,
    to_wgs84,
    to_working,
)

# Field-level aliases used by different departments.
FIELD_ALIASES: dict[str, list[str]] = {
    "survey_no": ["survey_no", "survey_number", "survey no", "khasra_no", "plot_no"],
    "owner_name": ["owner_name", "owner", "land_owner", "holder_name"],
    "land_use": ["land_use", "use_class", "usage", "landuse", "land_use_class"],
    "parcel_id": ["parcel_id", "parcel_code", "ulpin", "property_id"],
    "recorded_area_sqm": ["recorded_area_sqm", "area_sqm", "recorded_area"],
}

VECTOR_LAYERS = [
    {
        "key": "revenue_parcels",
        "label": "Revenue parcels",
        "file": "revenue_parcels.geojson",
        "role": "canonical",
        "crs": "EPSG:4326",
        "id_field": "parcel_id",
        "colour": "#1d4ed8",
    },
    {
        "key": "municipal_utility_parcels",
        "label": "Municipal utility parcels",
        "file": "municipal_utility_parcels.geojson",
        "role": "secondary",
        "crs": "LOCAL_GRID",
        "id_field": "municipal_uid",
        "colour": "#a855f7",
    },
    {
        "key": "drone_footprints",
        "label": "Drone building footprints",
        "file": "drone_footprints.geojson",
        "role": "building",
        "crs": "EPSG:32643",
        "id_field": "footprint_id",
        "colour": "#0f766e",
    },
    {
        "key": "ground_truth_points",
        "label": "Ground truth points",
        "file": "ground_truth_points.geojson",
        "role": "control",
        "crs": "EPSG:4326",
        "id_field": "gt_id",
        "colour": "#b45309",
    },
    {
        "key": "gnss_control_points",
        "label": "GNSS control points",
        "file": "gnss_control_points.geojson",
        "role": "control",
        "crs": "EPSG:4326",
        "id_field": "gnss_id",
        "colour": "#be123c",
    },
]

RASTER_LAYERS = [
    {"key": "ortho", "label": "Orthophoto tile", "file": "ortho.tif"},
    {"key": "dsm", "label": "DSM", "file": "dsm.tif"},
    {"key": "dtm", "label": "DTM", "file": "dtm.tif"},
]


@dataclass
class SourceFeature:
    id: str
    layer: str
    geom_utm: Any
    props: dict
    raw_props: dict
    geom_wgs84: dict

    def public(self) -> dict:
        return {
            "type": "Feature",
            "id": self.id,
            "geometry": self.geom_wgs84,
            "properties": {**self.props, "_layer": self.layer, "_id": self.id},
        }


@dataclass
class Layer:
    key: str
    label: str
    declared_crs: str
    resolved_crs: str
    role: str
    colour: str
    features: list[SourceFeature] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def count(self) -> int:
        return len(self.features)

    def summary(self) -> dict:
        return {
            "key": self.key,
            "label": self.label,
            "role": self.role,
            "colour": self.colour,
            "declared_crs": self.declared_crs,
            "working_crs": "EPSG:32643 (UTM 43N)",
            "count": self.count,
            "errors": self.errors,
        }

    def as_geojson(self) -> dict:
        return {"type": "FeatureCollection", "name": self.key, "features": [f.public() for f in self.features]}


@dataclass
class Dataset:
    key: str
    name: str
    site: str
    data_dir: Path
    metadata: dict
    layers: dict[str, Layer]
    records: list[dict]
    audit: list[dict]
    stats: dict = field(default_factory=dict)

    def layer(self, key: str) -> Layer:
        return self.layers[key]

    def summary(self) -> dict:
        return {
            "key": self.key,
            "name": self.name,
            "site": self.site,
            "parcel_count": self.metadata.get("parcel_count"),
            "record_count": len(self.records),
            "layers": [layer.summary() for layer in self.layers.values()],
            "raster": self.metadata.get("raster"),
            "injected_defects": self.metadata.get("injected_defects", {}),
            "audit": self.audit,
        }


def _read_geojson(path: Path) -> tuple[dict, str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    crs_name = ""
    crs = data.get("crs")
    if isinstance(crs, dict):
        crs_name = (crs.get("properties") or {}).get("name", "")
    return data, crs_name


def _canonical_props(props: dict) -> tuple[dict, list[dict]]:
    """Intelligent attribute mapping: alias fields, canonical values, provenance."""
    norm: dict[str, Any] = {}
    changes: list[dict] = []
    lower = {str(k).strip().lower(): v for k, v in props.items()}
    for target, aliases in FIELD_ALIASES.items():
        for alias in aliases:
            if alias in lower and lower[alias] not in (None, ""):
                norm[target] = lower[alias]
                break

    if "survey_no" in norm:
        original = norm["survey_no"]
        norm["survey_no"] = norm_survey_no(original)
        if str(original).strip() != norm["survey_no"]:
            changes.append({"field": "survey_no", "from": original, "to": norm["survey_no"], "reason": "normalised survey number"})

    if "owner_name" in norm:
        original = norm["owner_name"]
        norm["owner_name"] = " ".join(str(original).split())
        if str(original) != norm["owner_name"]:
            changes.append({"field": "owner_name", "from": original, "to": norm["owner_name"], "reason": "trimmed and collapsed spaces"})

    if "land_use" in norm:
        original = norm["land_use"]
        norm["land_use"] = canon_land_use(original)
        if str(original).strip() != norm["land_use"]:
            changes.append({"field": "land_use", "from": original, "to": norm["land_use"], "reason": "mapped to canonical land-use vocabulary"})

    for k, v in lower.items():
        if k not in FIELD_ALIASES and k not in norm:
            norm[k] = v
    return norm, changes


def _load_vector_layer(spec: dict, data_dir: Path, audit: list[dict], metadata_crs: str | None) -> Layer:
    path = data_dir / spec["file"]
    layer = Layer(
        key=spec["key"],
        label=spec["label"],
        declared_crs=spec["crs"],
        resolved_crs="",
        role=spec["role"],
        colour=spec["colour"],
    )
    if not path.exists():
        layer.errors.append(f"missing file {path.name}")
        return layer

    data, file_crs = _read_geojson(path)
    declared = file_crs or metadata_crs or spec["crs"]
    try:
        crs = resolve_crs(declared)
    except Exception as exc:  # pragma: no cover - defensive
        layer.errors.append(f"unreadable CRS {declared!r}: {exc}")
        return layer
    layer.resolved_crs = crs.to_string()
    if metadata_crs and file_crs and resolve_crs(metadata_crs) != crs:
        layer.errors.append(f"CRS mismatch: file says {file_crs}, metadata says {metadata_crs}")

    audit.append(
        {
            "action": "crs_transform",
            "layer": spec["key"],
            "from_source": declared,
            "to_source": "EPSG:32643 (UTM 43N)",
            "reason": "harmonised all sources into one metric survey frame",
            "confidence": 1.0,
        }
    )

    _ingest_features(data, spec, crs, layer, audit)
    return layer


def _ingest_features(data: dict, spec: dict, crs, layer: Layer, audit: list[dict]) -> None:
    for idx, feat in enumerate(data.get("features", [])):
        raw = dict(feat.get("properties") or {})
        geom = shape(feat["geometry"]) if feat.get("geometry") else None
        if geom is None or geom.is_empty:
            layer.errors.append(f"feature {idx} has no geometry")
            continue
        try:
            geom_utm = to_working(geom, crs)
        except Exception as exc:
            layer.errors.append(f"feature {idx} CRS transform failed: {exc}")
            continue
        if not geom_utm.is_valid:
            geom_utm = geom_utm.buffer(0)
        props, changes = _canonical_props(raw)
        fid = str(props.get(spec["id_field"]) or feat.get("id") or f"{spec['key'][:3].upper()}-{idx + 1:04d}")
        for ch in changes:
            audit.append({"action": "attribute_normalise", "layer": spec["key"], "parcel_id": fid, **ch, "confidence": 1.0})
        layer.features.append(
            SourceFeature(
                id=fid,
                layer=spec["key"],
                geom_utm=geom_utm,
                props=props,
                raw_props=raw,
                geom_wgs84=round_coords(to_wgs84(geom, crs)),
            )
        )


def ingest_uploaded_geojson(payload: dict, layer_key: str, audit: list[dict]) -> Layer:
    """Replace one source layer with an uploaded GeoJSON FeatureCollection."""
    spec = next((s for s in VECTOR_LAYERS if s["key"] == layer_key), None)
    if spec is None:
        raise ValueError(f"unknown layer {layer_key!r}")
    crs_member = payload.get("crs")
    declared = (crs_member or {}).get("properties", {}).get("name") if isinstance(crs_member, dict) else ""
    declared = declared or spec["crs"]
    crs = resolve_crs(declared)
    layer = Layer(
        key=spec["key"],
        label=f"{spec['label']} (uploaded)",
        declared_crs=declared,
        resolved_crs=crs.to_string(),
        role=spec["role"],
        colour=spec["colour"],
    )
    audit.append(
        {
            "action": "dataset_upload",
            "layer": spec["key"],
            "from_source": declared,
            "to_source": "EPSG:32643 (UTM 43N)",
            "reason": f"uploaded {len(payload.get('features', []))} features from GeoJSON",
            "confidence": 1.0,
        }
    )
    _ingest_features(payload, spec, crs, layer, audit)
    return layer


def _load_revenue_records(data_dir: Path, parcel_layer: Layer, audit: list[dict]) -> list[dict]:
    path = data_dir / "revenue_records.csv"
    if not path.exists():
        return []
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    by_parcel = {f.id: f for f in parcel_layer.features}
    merged: list[dict] = []
    joins = 0
    for row in rows:
        pid = (row.get("parcel_id") or "").strip()
        rec = {k: (v or "").strip() for k, v in row.items()}
        feature = by_parcel.get(pid)
        if feature is not None:
            joins += 1
            # CSV is the authoritative attribute register; geometry comes from the layer.
            for key in ("survey_no", "owner_name", "land_use", "recorded_area_sqm"):
                if rec.get(key) and feature.props.get(key) in (None, ""):
                    feature.props[key] = rec[key]
            rec["geometry_source"] = "revenue_parcels.geojson"
            rec["_geometry_utm"] = feature.geom_utm
        else:
            rec["geometry_source"] = "none"
            audit.append(
                {
                    "action": "record_unjoined",
                    "layer": "revenue_records",
                    "parcel_id": pid,
                    "reason": "no parcel geometry found for this revenue record",
                    "confidence": 0.0,
                }
            )
        merged.append(rec)
    audit.append(
        {
            "action": "table_join",
            "layer": "revenue_records",
            "from_source": "revenue_records.csv",
            "to_source": "revenue_parcels",
            "reason": f"joined {joins} of {len(rows)} revenue records to parcel geometry by parcel_id",
            "confidence": 1.0 if joins == len(rows) else round(joins / max(1, len(rows)), 2),
        }
    )
    return merged


def load_dataset(data_dir: Path, key: str = "urban_multisource_demo") -> Dataset:
    data_dir = Path(data_dir)
    meta_path = data_dir / "metadata.json"
    metadata = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    audit: list[dict] = []
    layers: dict[str, Layer] = {}
    meta_layers = metadata.get("layers", {})

    for spec in VECTOR_LAYERS:
        meta_crs = (meta_layers.get(spec["key"]) or {}).get("crs")
        layers[spec["key"]] = _load_vector_layer(spec, data_dir, audit, meta_crs)

    records = _load_revenue_records(data_dir, layers["revenue_parcels"], audit)
    return Dataset(
        key=key,
        name=metadata.get("name", key),
        site=metadata.get("site", "Synthetic demo site"),
        data_dir=data_dir,
        metadata=metadata,
        layers=layers,
        records=records,
        audit=audit,
    )
