"""CRS handling, geometry helpers and attribute normalisation.

All matching and measurement is done in one metric working CRS (UTM 43N) so that
area and distance rules are in metres. Output is always WGS84 (EPSG:4326).
"""
from __future__ import annotations

import difflib
import re
from typing import Any

from pyproj import CRS, Transformer
from shapely.geometry import mapping, shape
from shapely.ops import transform as shp_transform

WGS84 = CRS.from_epsg(4326)
UTM43N = CRS.from_epsg(32643)
# A local engineering grid as commonly used by drone / municipal survey teams.
LOCAL_GRID = CRS.from_proj4(
    "+proj=tmerc +lat_0=18.50 +lon_0=73.80 +k=0.9996 +x_0=400000 +y_0=1000000 "
    "+datum=WGS84 +units=m +no_defs"
)

_DATUM_SHIFT = Transformer.from_crs(WGS84, UTM43N, always_xy=True)
# Simulated legacy local-grid offset (datum/transformation residue).
LOCAL_GRID_OFFSET = (12.4, -7.8)

WORKING_CRS = UTM43N

ALIASES: dict[str, Any] = {
    "EPSG:4326": WGS84,
    "WGS84": WGS84,
    "WGS 84": WGS84,
    "WGS-84": WGS84,
    "CRS84": WGS84,
    "urn:ogc:def:crs:EPSG::4326": WGS84,
    "EPSG:32643": UTM43N,
    "UTM43N": UTM43N,
    "UTM 43N": UTM43N,
    "UTM ZONE 43N": UTM43N,
    "WGS 84 / UTM zone 43N": UTM43N,
    "urn:ogc:def:crs:EPSG::32643": UTM43N,
    "LOCAL_GRID": LOCAL_GRID,
    "LOCAL GRID": LOCAL_GRID,
    "LOCAL": LOCAL_GRID,
}

_TRANSFORMERS: dict[str, Transformer] = {}


def resolve_crs(name: str | None) -> CRS:
    """Turn a CRS label from a file into a pyproj CRS."""
    if not name:
        return WGS84
    key = str(name).strip().upper()
    if key in ALIASES:
        return ALIASES[key]
    return CRS.from_user_input(name)


def transform_geometry(geom, src_crs: CRS, dst_crs: CRS):
    key = f"{src_crs.to_string()}->{dst_crs.to_string()}"
    if key not in _TRANSFORMERS:
        _TRANSFORMERS[key] = Transformer.from_crs(src_crs, dst_crs, always_xy=True)
    tr = _TRANSFORMERS[key]
    return shp_transform(tr.transform, geom)


def to_working(geom, src_crs: CRS):
    """Geometry to the metric working CRS (UTM 43N).

    The local engineering grid carries a small legacy offset. We remove it here so
    every source is in the same survey frame before any matching happens.
    """
    if src_crs == LOCAL_GRID:
        g = transform_geometry(geom, LOCAL_GRID, UTM43N)
        return shp_transform(
            lambda x, y: (x + LOCAL_GRID_OFFSET[0], y + LOCAL_GRID_OFFSET[1]), g
        )
    return transform_geometry(geom, src_crs, UTM43N)


def to_wgs84(geom, src_crs: CRS):
    """Geometry to WGS84 for output and display."""
    g = to_working(geom, src_crs)
    return transform_geometry(g, UTM43N, WGS84)


def round_coords(geom, ndigits: int = 7):
    g = mapping(geom)
    return _round_geom(g, ndigits)


def _round_geom(g: dict, ndigits: int):
    t = g["type"]
    if t == "GeometryCollection":
        return {"type": t, "geometries": [_round_geom(x, ndigits) for x in g["geometries"]]}
    coords = g["coordinates"]

    def rec(c):
        if isinstance(c, (list, tuple)) and c and isinstance(c[0], (int, float)):
            return [round(float(v), ndigits) for v in c]
        return [rec(x) for x in c]

    return {"type": t, "coordinates": rec(coords)}


def area_m2(geom) -> float:
    return float(geom.area)


def centroid_distance(a, b) -> float:
    return float(a.centroid.distance(b.centroid))


def iou(a, b) -> float:
    """Intersection over union, the main geometry agreement measure."""
    if a is None or b is None or a.is_empty or b.is_empty:
        return 0.0
    inter = a.intersection(b).area
    union = a.union(b).area
    return float(inter / union) if union > 0 else 0.0


def overlap_ratio(a, b) -> float:
    """Overlap as a share of the smaller polygon (used for the overlap rule)."""
    if a is None or b is None or a.is_empty or b.is_empty:
        return 0.0
    inter = a.intersection(b).area
    smaller = min(a.area, b.area)
    return float(inter / smaller) if smaller > 0 else 0.0


_WS = re.compile(r"\s+")
_NON_ALNUM = re.compile(r"[^A-Za-z0-9\s]")

# Canonical land-use vocabulary: the intelligent attribute mapping dictionary.
LAND_USE_CANON = {
    "res": "Residential",
    "residential": "Residential",
    "resi": "Residential",
    "com": "Commercial",
    "comm": "Commercial",
    "commercial": "Commercial",
    "mix": "Mixed Use",
    "mixed": "Mixed Use",
    "mixed use": "Mixed Use",
    "ind": "Industrial",
    "industrial": "Industrial",
    "agri": "Agricultural",
    "agricultural": "Agricultural",
    "agriculture": "Agricultural",
    "pub": "Public / Institutional",
    "public": "Public / Institutional",
    "institutional": "Public / Institutional",
}

VOCAB = {
    "title": "Deed of Title",
    "sale deed": "Deed of Title",
    "deed": "Deed of Title",
    "nazri": "Nazri (Government land)",
    "nazul": "Nazri (Government land)",
}


def norm_text(value: Any) -> str:
    if value is None:
        return ""
    s = str(value).strip().lower().replace("&", " and ")
    s = _NON_ALNUM.sub(" ", s)
    return _WS.sub(" ", s).strip()


def canon_land_use(value: Any) -> str:
    key = norm_text(value)
    if not key:
        return ""
    return LAND_USE_CANON.get(key, str(value).strip())


def text_similarity(a: Any, b: Any) -> float:
    """Fuzzy string agreement (0..1) for owner names and record text."""
    na, nb = norm_text(a), norm_text(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    return float(difflib.SequenceMatcher(None, na, nb).ratio())


def norm_survey_no(value: Any) -> str:
    """Survey numbers differ in punctuation and prefixing between departments."""
    s = norm_text(value).replace(" ", "-")
    s = re.sub(r"^(survey|sy|s)no-?", "", s)
    return s.upper()


def parcel_key(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "-", str(value)).strip("-").upper()
