"""Feature extraction from the orthophoto, DSM and DTM.

Buildings come from the normalised DSM (DSM - DTM). The orthophoto is used to
remove vegetation that also has height (trees), which is exactly the kind of
multi-source fusion the problem statement asks for.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import rasterio
from rasterio.features import shapes
from shapely.geometry import shape

from .geo import UTM43N, round_coords, to_wgs84

NDSM_THRESHOLD_M = 2.2
MIN_BUILDING_AREA_M2 = 18.0
MAX_BUILDING_AREA_M2 = 5000.0
VEGETATION_GREEN_DOMINANCE = 14


def _read_bands(path: Path) -> tuple[np.ndarray, Any]:
    with rasterio.open(path) as src:
        arr = src.read()
        transform = src.transform
    return arr, transform


def extract_buildings(data_dir: Path) -> tuple[list[dict], dict]:
    """Return extracted building footprints (metric CRS) and extraction statistics."""
    data_dir = Path(data_dir)
    dsm, transform = _read_bands(data_dir / "dsm.tif")
    dtm, _ = _read_bands(data_dir / "dtm.tif")
    ortho, _ = _read_bands(data_dir / "ortho.tif")

    ndsm = (dsm[0] - dtm[0]).astype("float32")
    red, green, blue = ortho[0].astype("int16"), ortho[1].astype("int16"), ortho[2].astype("int16")
    # Simple visible-band vegetation index: green clearly above red and blue.
    green_dominance = green - np.maximum(red, blue)
    vegetation = (green_dominance > VEGETATION_GREEN_DOMINANCE) & (ndsm < 6.5)
    height_mask = ndsm >= NDSM_THRESHOLD_M
    building_mask = height_mask & ~vegetation

    polygonised = list(
        shapes(
            building_mask.astype("uint8"),
            mask=building_mask,
            transform=transform,
            connectivity=4,
        )
    )

    features: list[dict] = []
    rejected_small = 0
    rejected_vegetation = int((height_mask & vegetation).sum())
    for geom_raw, _value in polygonised:
        geom = shape(geom_raw)
        if not geom.is_valid:
            geom = geom.buffer(0)
        if geom.is_empty:
            continue
        if geom.area < MIN_BUILDING_AREA_M2:
            rejected_small += 1
            continue
        if geom.area > MAX_BUILDING_AREA_M2:
            continue
        geom = geom.simplify(0.4)
        minx, miny, maxx, maxy = geom.bounds
        window = rasterio.windows.from_bounds(minx, miny, maxx, maxy, transform)
        row0 = max(0, int(window.row_off))
        row1 = min(ndsm.shape[0], int(window.row_off + window.height) + 1)
        col0 = max(0, int(window.col_off))
        col1 = min(ndsm.shape[1], int(window.col_off + window.width) + 1)
        patch = ndsm[row0:row1, col0:col1]
        height = float(np.clip(patch.max(), 0, 80)) if patch.size else 0.0
        height_mean = float(patch[patch >= NDSM_THRESHOLD_M].mean()) if patch.size and (patch >= NDSM_THRESHOLD_M).any() else height
        roof_rgb = [
            int(np.median(ortho[0][row0:row1, col0:col1])),
            int(np.median(ortho[1][row0:row1, col0:col1])),
            int(np.median(ortho[2][row0:row1, col0:col1])),
        ]
        idx = len(features) + 1
        features.append(
            {
                "id": f"EXT-{idx:04d}",
                "geometry_utm": geom,
                "geometry_wgs84": round_coords(to_wgs84(geom, UTM43N)),
                "props": {
                    "height_m": round(height, 2),
                    "mean_height_m": round(height_mean, 2),
                    "area_sqm": round(geom.area, 1),
                    "roof_rgb": roof_rgb,
                    "source": "ortho+dsm+dtm",
                    "method": "ndsm threshold + vegetation rejection",
                },
            }
        )

    stats = {
        "dsm_pixels": int(dsm[0].size),
        "height_candidates": int(height_mask.sum()),
        "vegetation_rejected_px": rejected_vegetation,
        "polygons_rejected_small": rejected_small,
        "footprints": len(features),
        "ndsm_threshold_m": NDSM_THRESHOLD_M,
        "min_area_sqm": MIN_BUILDING_AREA_M2,
        "mean_height_m": round(float(np.mean([f["props"]["height_m"] for f in features])), 2) if features else 0.0,
    }
    return features, stats
