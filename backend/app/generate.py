"""Generate the synthetic multi-source demo dataset.

The dataset is deliberately messy and uses three different coordinate reference
systems. Every defect is recorded in metadata.json so the demo can state what the
pipeline had to find.

Run:  python -m app.generate --out ../data/sample
"""
from __future__ import annotations

import argparse
import json
import math
import random
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from PIL import Image
from pyproj import Transformer
from rasterio.features import rasterize
from rasterio.transform import from_origin
from shapely.geometry import Point, box, mapping, Polygon
from shapely.ops import unary_union

from .geo import LOCAL_GRID, UTM43N, WGS84, round_coords, to_wgs84

CENTER_LON, CENTER_LAT = 73.8567, 18.5204
COLS, ROWS = 12, 10
PARCEL_W, PARCEL_H, ROAD = 48.0, 40.0, 6.0
RES = 1.0
SITE_NAME = "Ward 14, Pimpri-Chinchwad (synthetic demo site)"


def _utm_center() -> tuple[float, float]:
    tr = Transformer.from_crs(WGS84, UTM43N, always_xy=True)
    return tr.transform(CENTER_LON, CENTER_LAT)


def _jitter_polygon(x: float, y: float, w: float, h: float, rng: random.Random) -> Polygon:
    pts = [
        (x + rng.uniform(-0.8, 0.8), y + rng.uniform(-0.8, 0.8)),
        (x + w + rng.uniform(-0.8, 0.8), y + rng.uniform(-0.8, 0.8)),
        (x + w + rng.uniform(-0.8, 0.8), y + h + rng.uniform(-0.8, 0.8)),
        (x + rng.uniform(-0.8, 0.8), y + h + rng.uniform(-0.8, 0.8)),
    ]
    return Polygon(pts).buffer(0)


def _feature(geom, props: dict, to_wgs: bool = True) -> dict:
    g = to_wgs84(geom, UTM43N) if to_wgs else geom
    return {
        "type": "Feature",
        "geometry": round_coords(g),
        "properties": props,
    }


def _fc(features: list[dict], crs_label: str, layer: str, extra: dict | None = None) -> dict:
    fc = {
        "type": "FeatureCollection",
        "name": layer,
        "crs": {"type": "name", "properties": {"name": crs_label}},
        "features": features,
    }
    if extra:
        fc.update(extra)
    return fc


OWNER_FIRST = [
    "Ramesh", "Sunita", "Arjun", "Meena", "Vikram", "Pooja", "Sanjay", "Kavita",
    "Anil", "Shalini", "Rahul", "Farida", "Imran", "Neha", "Suresh", "Asha",
    "Deepak", "Ritu", "Mohit", "Lata", "Nitin", "Swati", "Ravi", "Priya",
]
OWNER_LAST = [
    "Patil", "Jadhav", "Shinde", "Deshpande", "Kulkarni", "Shaikh", "Khan",
    "More", "Pawar", "Joshi", "Gaikwad", "Chavan", "Bhosale", "Kamble",
]
SURNAMES_VARIANTS = {"Patil": "Patill", "Jadhav": "Jadhoo", "Kulkarni": "Kulkarni"}


def build_dataset(out_dir: Path, seed: int = 26013) -> dict:
    rng = random.Random(seed)
    np_rng = np.random.default_rng(seed)
    out_dir.mkdir(parents=True, exist_ok=True)

    cx, cy = _utm_center()
    total_w = COLS * (PARCEL_W + ROAD)
    total_h = ROWS * (PARCEL_H + ROAD)
    x0 = cx - total_w / 2
    y0 = cy - total_h / 2

    # ---------------------------------------------------------------- truth ---
    parcels: list[dict] = []
    for r in range(ROWS):
        for c in range(COLS):
            x = x0 + c * (PARCEL_W + ROAD)
            y = y0 + r * (PARCEL_H + ROAD)
            geom = _jitter_polygon(x, y, PARCEL_W, PARCEL_H, rng)
            idx = r * COLS + c
            first = rng.choice(OWNER_FIRST)
            last = rng.choice(OWNER_LAST)
            parcels.append(
                {
                    "idx": idx,
                    "row": r,
                    "col": c,
                    "geom": geom,
                    "survey_no": f"PN-{idx + 1:04d}",
                    "owner": f"{first} {last}",
                    "land_use": rng.choice(
                        ["Residential"] * 8 + ["Commercial"] * 3 + ["Mixed Use", "Public / Institutional"]
                    ),
                    "ward": f"W{14 + (c % 3)}",
                }
            )

    # Defects recorded for the jury panel.
    defects: dict[str, Any] = {
        "shifted_parcels": [],
        "overlapping_parcels": [],
        "duplicate_survey_numbers": [],
        "missing_survey_numbers": [],
        "owner_spelling_variants": [],
        "owner_value_conflicts": [],
        "area_mismatch": [],
        "unmatched_parcels": [],
        "unknown_land_use": [],
    }

    # ------------------------------------------------------------- buildings ---
    buildings: list[dict] = []
    building_geoms: list[Polygon] = []
    tree_geoms: list[Polygon] = []
    for p in parcels:
        if rng.random() < 0.78:
            g = p["geom"]
            minx, miny, maxx, maxy = g.bounds
            inset_l = rng.uniform(5.0, 10.0)
            inset_r = rng.uniform(5.0, 10.0)
            inset_b = rng.uniform(5.0, 9.0)
            inset_t = rng.uniform(5.0, 9.0)
            bw = max(8.0, (maxx - minx) - inset_l - inset_r)
            bh = max(8.0, (maxy - miny) - inset_b - inset_t)
            bx, by = minx + inset_l, miny + inset_b
            height = round(rng.uniform(3.2, 13.5), 1)
            roof = rng.choice(["RCC flat", "RCC flat", "Metal sheet", "Tiled"])
            bg = box(bx, by, bx + bw, by + bh).buffer(0)
            building_geoms.append(bg)
            buildings.append(
                {
                    "geom": bg,
                    "height": height,
                    "parcel_idx": p["idx"],
                    "parcel_survey": p["survey_no"],
                    "roof": roof,
                }
            )
            if rng.random() < 0.13:
                ow, oh = rng.uniform(4.0, 6.5), rng.uniform(4.0, 6.0)
                ox = maxx - inset_r - ow - rng.uniform(0, 3)
                oy = miny + inset_b + rng.uniform(0, 2)
                og = box(ox, oy, ox + ow, oy + oh)
                building_geoms.append(og)
                buildings.append(
                    {
                        "geom": og,
                        "height": round(rng.uniform(2.6, 4.0), 1),
                        "parcel_idx": p["idx"],
                        "parcel_survey": p["survey_no"],
                        "roof": "Metal sheet",
                    }
                )
    # Trees give the ortho/DSM fusion something to reject.
    for _ in range(28):
        px = x0 + rng.uniform(0, total_w)
        py = y0 + rng.uniform(0, total_h)
        rad = rng.uniform(2.0, 4.2)
        tree_geoms.append(Point(px, py).buffer(rad))

    # ------------------------------------------------------- drone footprints ---
    drone_features = []
    for i, b in enumerate(buildings):
        noisy = _jitter_polygon(*b["geom"].bounds, rng)
        noisy = noisy.intersection(b["geom"].buffer(1.6))
        if noisy.is_empty:
            noisy = b["geom"]
        props = {
            "footprint_id": f"DRN-{i + 1:04d}",
            "height_m": b["height"],
            "roof_type": b["roof"],
            "source": "drone_survey_2026",
            "rmse_m": round(rng.uniform(0.10, 0.35), 2),
        }
        drone_features.append(_feature(noisy, props, to_wgs=False))

    # ------------------------------------------------------ municipal parcels ---
    municipal_features = []
    owner_conflict_idx = set(rng.sample(range(len(parcels)), 5))
    for p in parcels:
        g = p["geom"]
        shifted = Polygon(
            [(x + 3.2 + rng.uniform(-1.2, 1.2), y - 2.1 + rng.uniform(-1.2, 1.2)) for x, y in g.exterior.coords]
        ).buffer(0)
        mun_owner = p["owner"]
        if p["idx"] in owner_conflict_idx:
            mun_owner = f"{rng.choice(OWNER_FIRST)} {rng.choice(OWNER_LAST)}"
            defects["owner_value_conflicts"].append({"parcel": p["survey_no"], "revenue_owner": p["owner"], "municipal_owner": mun_owner})
        props = {
            "municipal_uid": f"MUN-{p['idx'] + 1:04d}",
            "survey_no": p["survey_no"] if rng.random() > 0.15 else "",
            "owner_name": mun_owner,
            "use_class": rng.choice(["residential", "RES", "commercial", "mixed", "public"]),
            "ward_no": p["ward"],
            "source": "municipal_gis",
        }
        lg = _local_grid_geometry(shifted)
        municipal_features.append({"type": "Feature", "geometry": lg, "properties": props})

    # -------------------------------------------------------- revenue records ---
    revenue_features = []
    records = []
    shifted_idx = set(rng.sample(range(len(parcels)), 8))
    overlap_idx = set(rng.sample([i for i in range(len(parcels)) if i not in shifted_idx], 6))
    missing_idx = set(rng.sample(range(len(parcels)), 4))
    dup_idx = set(rng.sample(range(len(parcels)), 6))
    variant_idx = set(rng.sample(range(len(parcels)), 10))
    area_mismatch_idx = set(rng.sample(range(len(parcels)), 9))

    dup_pairs: list[tuple[int, int]] = []
    dup_list = sorted(dup_idx)
    for i in range(0, len(dup_list) - 1, 2):
        dup_pairs.append((dup_list[i], dup_list[i + 1]))

    for p in parcels:
        geom = p["geom"]
        survey_no = p["survey_no"]
        owner = p["owner"]
        land_use = p["land_use"]
        ward = p["ward"]

        if p["idx"] in shifted_idx:
            dx, dy = rng.uniform(-14, -6), rng.uniform(-12, 12)
            geom = Polygon([(x + dx, y + dy) for x, y in geom.exterior.coords]).buffer(0)
            defects["shifted_parcels"].append({"parcel": survey_no, "dx_m": round(dx, 1), "dy_m": round(dy, 1)})
        if p["idx"] in overlap_idx:
            geom = geom.buffer(3.6)
            defects["overlapping_parcels"].append({"parcel": survey_no, "buffer_m": 3.6})
        if p["idx"] in missing_idx:
            survey_no = ""
            defects["missing_survey_numbers"].append({"parcel_id": f"REV-{p['idx'] + 1:04d}"})
        if p["idx"] in variant_idx:
            last = owner.split()[-1]
            if last in SURNAMES_VARIANTS:
                owner = owner.replace(last, SURNAMES_VARIANTS[last])
            else:
                owner = owner.replace(".", "") + "  "
            defects["owner_spelling_variants"].append({"parcel": p["survey_no"], "written_as": owner.strip()})
        if p["idx"] in area_mismatch_idx:
            land_use = rng.choice(["res", "RESIDENTIAL", "residential ", "com", "mixed", "public"])
            defects["unknown_land_use"].append({"parcel": p["survey_no"], "value": land_use})
        if p["idx"] in area_mismatch_idx:
            area_recorded = round(geom.area * 1.35, 1)
            defects["area_mismatch"].append({"parcel": survey_no, "recorded_sqm": area_recorded, "geometry_sqm": round(geom.area, 1)})
        else:
            area_recorded = round(geom.area, 1)

        parcel_id = f"REV-{p['idx'] + 1:04d}"
        records.append(
            {
                "parcel_id": parcel_id,
                "survey_no": survey_no,
                "owner_name": owner.strip(),
                "village": "Pimpri",
                "ward_no": ward,
                "land_use": land_use,
                "recorded_area_sqm": area_recorded,
                "mutation_status": rng.choice(["Updated", "Updated", "Pending"]),
                "source_crs": "WGS84",
            }
        )
        revenue_features.append(
            _feature(
                geom,
                {
                    "parcel_id": parcel_id,
                    "survey_no": survey_no,
                    "owner_name": owner.strip(),
                    "land_use": land_use,
                    "ward_no": ward,
                    "recorded_area_sqm": area_recorded,
                    "source": "revenue_record",
                },
            )
        )

    for a, b in dup_pairs:
        same = parcels[a]["survey_no"]
        revenue_features[b]["properties"]["survey_no"] = same
        records[b]["survey_no"] = same
        defects["duplicate_survey_numbers"].append({"survey_no": same, "parcels": [a + 1, b + 1]})

    # --------------------------------------------------------- GT and GNSS ---
    gt_features = []
    for i, b in enumerate(buildings):
        if i % 3 != 0:
            continue
        c = b["geom"].exterior.coords[0]
        pt = Point(c[0] + rng.uniform(-0.4, 0.4), c[1] + rng.uniform(-0.4, 0.4))
        gt_features.append(
            _feature(
                pt,
                {
                    "gt_id": f"GT-{i + 1:03d}",
                    "feature_ref": f"DRN-{i + 1:04d}",
                    "type": "building_corner",
                    "accuracy_m": round(rng.uniform(0.05, 0.25), 2),
                    "checked_by": "field_team_B",
                },
            )
        )

    gnss_features = []
    for i in range(12):
        p = parcels[(i * 11) % len(parcels)]
        c = list(p["geom"].exterior.coords)[0]
        gnss_features.append(
            _feature(
                Point(c[0], c[1]),
                {
                    "gnss_id": f"GCP-{i + 1:02d}",
                    "order": "CORS-GNSS",
                    "accuracy_m": round(rng.uniform(0.01, 0.05), 3),
                    "epoch": "2026-02-11",
                },
            )
        )

    # --------------------------------------------------------------- rasters ---
    margin = 30.0
    minx, miny, maxx, maxy = (
        x0 - margin,
        y0 - margin,
        x0 + total_w + margin,
        y0 + total_h + margin,
    )
    width = int(math.ceil((maxx - minx) / RES))
    height = int(math.ceil((maxy - miny) / RES))
    transform = from_origin(minx, maxy, RES, RES)

    xs = minx + (np.arange(width) + 0.5) * RES
    ys = maxy - (np.arange(height) + 0.5) * RES
    gx, gy = np.meshgrid(xs, ys)

    dtm = (
        560.0
        + 0.012 * (gx - cx)
        + 0.006 * (gy - cy)
        + 0.7 * np.sin(gx / 85.0)
        + 0.45 * np.cos(gy / 65.0)
    ).astype("float32")

    shape_hw = (height, width)
    heights = np.zeros(shape_hw, dtype="float32")
    for b in buildings:
        m = rasterize([(mapping(b["geom"]), 1)], out_shape=shape_hw, transform=transform, fill=0, dtype="uint8")
        heights = np.maximum(heights, m.astype("float32") * b["height"])
    tree_h = np.zeros(shape_hw, dtype="float32")
    for t in tree_geoms:
        buf = t.buffer(0.9)
        m = rasterize([(mapping(buf), 1)], out_shape=shape_hw, transform=transform, fill=0, dtype="uint8")
        tree_h = np.maximum(tree_h, m.astype("float32") * 4.2)
    dsm = (dtm + heights + tree_h + np_rng.normal(0, 0.09, shape_hw)).astype("float32")
    dtm_out = (dtm + np_rng.normal(0, 0.04, shape_hw)).astype("float32")

    profile = dict(driver="GTiff", height=height, width=width, count=1, dtype="float32", crs=UTM43N.to_wkt(), transform=transform)
    with rasterio.open(out_dir / "dsm.tif", "w", **profile) as dst:
        dst.write(dsm, 1)
    with rasterio.open(out_dir / "dtm.tif", "w", **profile) as dst:
        dst.write(dtm_out, 1)

    ortho = np.zeros((3, height, width), dtype="uint8")
    base_green = np_rng.normal(0, 8, shape_hw)
    ortho[0] = np.clip(96 + base_green, 0, 255).astype("uint8")
    ortho[1] = np.clip(112 + base_green, 0, 255).astype("uint8")
    ortho[2] = np.clip(74 + base_green, 0, 255).astype("uint8")
    # roads
    mx = ((gx - x0) % (PARCEL_W + ROAD)) < ROAD
    my = ((gy - y0) % (PARCEL_H + ROAD)) < ROAD
    road = mx | my
    for band, val in enumerate((168, 166, 160)):
        ortho[band][road] = np.clip(val + np_rng.normal(0, 6, shape_hw), 0, 255).astype("uint8")[road]
    # plots: bare soil patches
    for p in parcels:
        if rng.random() < 0.35:
            m = rasterize([(mapping(p["geom"]), 1)], out_shape=shape_hw, transform=transform, fill=0, dtype="uint8").astype(bool)
            n = int(m.sum())
            ortho[0][m] = np.clip(121 + np_rng.normal(0, 7, n), 0, 255).astype("uint8")
            ortho[1][m] = np.clip(112 + np_rng.normal(0, 7, n), 0, 255).astype("uint8")
            ortho[2][m] = np.clip(88 + np_rng.normal(0, 6, n), 0, 255).astype("uint8")
    # roofs
    roof_palette = {
        "RCC flat": (188, 96, 78),
        "Metal sheet": (124, 134, 142),
        "Tiled": (162, 92, 66),
    }
    for b in buildings:
        m = rasterize([(mapping(b["geom"]), 1)], out_shape=shape_hw, transform=transform, fill=0, dtype="uint8").astype(bool)
        col = roof_palette[b["roof"]]
        n = int(m.sum())
        for band in range(3):
            ortho[band][m] = np.clip(col[band] + np_rng.normal(0, 5, n), 0, 255).astype("uint8")
    # trees
    for t in tree_geoms:
        m = rasterize([(mapping(t), 1)], out_shape=shape_hw, transform=transform, fill=0, dtype="uint8").astype(bool)
        n = int(m.sum())
        for band, val in enumerate((46, 88, 44)):
            ortho[band][m] = np.clip(val + np_rng.normal(0, 9, n), 0, 255).astype("uint8")

    with rasterio.open(
        out_dir / "ortho.tif",
        "w",
        driver="GTiff",
        height=height,
        width=width,
        count=3,
        dtype="uint8",
        crs=UTM43N.to_wkt(),
        transform=transform,
    ) as dst:
        dst.write(ortho)

    preview = np.transpose(ortho, (1, 2, 0))
    Image.fromarray(preview, mode="RGB").save(out_dir / "ortho_preview.png", optimize=True)

    # --------------------------------------------------------------- write files ---
    # Revenue layer is written in WGS84 on purpose: records arrive as lat/lon.
    _write_json(
        out_dir / "revenue_parcels.geojson",
        _fc(revenue_features, "EPSG:4326", "revenue_parcels"),
    )
    _write_json(
        out_dir / "municipal_utility_parcels.geojson",
        {"type": "FeatureCollection", "name": "municipal_utility_parcels",
         "crs": {"type": "name", "properties": {"name": "LOCAL_GRID"}},
         "features": municipal_features},
    )
    _write_json(
        out_dir / "drone_footprints.geojson",
        _fc(drone_features, "EPSG:32643", "drone_footprints"),
    )
    _write_json(
        out_dir / "ground_truth_points.geojson",
        _fc(gt_features, "EPSG:4326", "ground_truth_points"),
    )
    _write_json(
        out_dir / "gnss_control_points.geojson",
        _fc(gnss_features, "EPSG:4326", "gnss_control_points"),
    )

    import csv

    with open(out_dir / "revenue_records.csv", "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(records[0].keys()))
        writer.writeheader()
        writer.writerows(records)

    ortho_bounds_wgs = to_wgs84(box(minx, miny, maxx, maxy), UTM43N).bounds
    meta = {
        "name": "urban_multisource_demo",
        "site": SITE_NAME,
        "seed": seed,
        "parcel_count": len(parcels),
        "building_count": len(buildings),
        "injected_defects": {k: len(v) for k, v in defects.items()},
        "defect_detail": defects,
        "layers": {
            "revenue_parcels": {"label": "Revenue parcels", "file": "revenue_parcels.geojson", "crs": "EPSG:4326", "kind": "vector"},
            "revenue_records": {"label": "Revenue register (CSV)", "file": "revenue_records.csv", "crs": "n/a", "kind": "table"},
            "municipal_utility_parcels": {"label": "Municipal utility parcels", "file": "municipal_utility_parcels.geojson", "crs": "LOCAL_GRID", "kind": "vector"},
            "drone_footprints": {"label": "Drone building footprints", "file": "drone_footprints.geojson", "crs": "EPSG:32643", "kind": "vector"},
            "ground_truth_points": {"label": "Ground truth points", "file": "ground_truth_points.geojson", "crs": "EPSG:4326", "kind": "vector"},
            "gnss_control_points": {"label": "GNSS control points", "file": "gnss_control_points.geojson", "crs": "EPSG:4326", "kind": "vector"},
            "ortho": {"label": "Orthophoto tile", "file": "ortho.tif", "crs": "EPSG:32643", "kind": "raster"},
            "dsm": {"label": "DSM", "file": "dsm.tif", "crs": "EPSG:32643", "kind": "raster"},
            "dtm": {"label": "DTM", "file": "dtm.tif", "crs": "EPSG:32643", "kind": "raster"},
        },
        "raster": {
            "width": width,
            "height": height,
            "res_m": RES,
            "bounds_wgs84": list(ortho_bounds_wgs),
            "preview": "ortho_preview.png",
        },
        "notes": "Synthetic data only. No government or restricted records were used.",
    }
    _write_json(out_dir / "metadata.json", meta)
    return meta


def _local_grid_geometry(geom_utm: Polygon):
    """Express a UTM geometry in the local engineering grid (with its legacy offset)."""
    from shapely.ops import transform as shp_transform

    from .geo import LOCAL_GRID_OFFSET, transform_geometry

    # Inverse of the offset that ingest removes.
    shifted = shp_transform(
        lambda x, y: (x - LOCAL_GRID_OFFSET[0], y - LOCAL_GRID_OFFSET[1]), geom_utm
    )
    return round_coords(transform_geometry(shifted, UTM43N, LOCAL_GRID))


def _write_json(path: Path, obj: Any) -> None:
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(Path(__file__).resolve().parents[2] / "data" / "sample"))
    parser.add_argument("--seed", type=int, default=26013)
    args = parser.parse_args()
    meta = build_dataset(Path(args.out), args.seed)
    print(f"Wrote dataset to {args.out}: {meta['parcel_count']} parcels, {meta['building_count']} buildings")


if __name__ == "__main__":
    main()
