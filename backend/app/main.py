"""FastAPI backend for the geospatial harmonisation console."""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from fastapi import Body, FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .harmonize import apply_decision, run_pipeline
from .ingest import ingest_uploaded_geojson
from .store import DEFAULT_DATA_DIR, ROOT, store

app = FastAPI(
    title="BhuSetu — Multi-source Geospatial Harmonisation API",
    description="SIH 2026 PS 26013 prototype: automated integration and intelligent harmonisation of urban land records.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

if not (DEFAULT_DATA_DIR / "metadata.json").exists():  # clean clone safety net
    try:
        from .generate import build_dataset

        build_dataset(DEFAULT_DATA_DIR)
    except Exception:  # pragma: no cover
        pass


class LoadRequest(BaseModel):
    dataset: str = "urban_multisource_demo"


class DecisionRequest(BaseModel):
    action: str
    officer: str = "Ana Sathe"
    note: str = ""


def _load_if_needed() -> Any:
    try:
        return store.ensure_dataset()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=f"Dataset not available: {exc}")


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "service": "bhusetu-harmonizer", "version": app.version}


@app.get("/api/status")
def status() -> dict:
    _load_if_needed()
    return store.status()


@app.post("/api/datasets/load")
def load_dataset_endpoint(payload: LoadRequest | None = Body(default=None)) -> dict:
    key = (payload.dataset if payload else "urban_multisource_demo")
    if not DEFAULT_DATA_DIR.exists():
        raise HTTPException(status_code=404, detail="Sample dataset folder missing")
    dataset = store.load(DEFAULT_DATA_DIR, key)
    return dataset.summary()


@app.get("/api/datasets/sample")
def sample_summary() -> dict:
    dataset = _load_if_needed()
    return dataset.summary()


@app.post("/api/datasets/upload")
async def upload_layer(
    layer: str = Query(..., description="Layer key, e.g. revenue_parcels"),
    file: UploadFile = File(...),
) -> dict:
    dataset = _load_if_needed()
    raw = await file.read()
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="File is not valid JSON")
    if payload.get("type") != "FeatureCollection":
        raise HTTPException(status_code=400, detail="File must be a GeoJSON FeatureCollection")
    try:
        new_layer = ingest_uploaded_geojson(payload, layer, dataset.audit)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if not new_layer.features:
        raise HTTPException(status_code=400, detail="No usable geometries found in the file")
    dataset.layers[layer] = new_layer
    store.result = None  # uploaded data must be harmonised again
    return {"layer": layer, "count": new_layer.count, "declared_crs": new_layer.declared_crs, "errors": new_layer.errors}


def _public_result(result: dict) -> dict:
    """Strip heavy internal objects from the API payload."""
    return {
        "harmonized": result["harmonized"],
        "conflicts": result["conflicts"],
        "audit": result["audit"],
        "stats": result["stats"],
        "extracted": result["extracted"],
        "rules": result["rules"],
    }


@app.post("/api/harmonize")
def harmonize() -> dict:
    dataset = _load_if_needed()
    started = time.perf_counter()
    result = run_pipeline(dataset)
    store.set_result(result, result["stats"]["elapsed_ms"])
    payload = _public_result(result)
    payload["run_ms"] = result["stats"]["elapsed_ms"]
    payload["server_ms"] = round((time.perf_counter() - started) * 1000)
    return payload


@app.get("/api/layers")
def layers() -> dict:
    dataset = _load_if_needed()
    result = store.result
    data = {
        "layers": [
            {**layer.summary(), "geojson": layer.as_geojson()}
            for layer in dataset.layers.values()
        ],
        "raster": dataset.metadata.get("raster"),
        "ortho_url": "/api/ortho.png",
    }
    if result:
        data["extracted"] = result["extracted"]
        data["harmonized"] = result["harmonized"]
    return data


@app.get("/api/layers/{key}")
def layer_geojson(key: str) -> dict:
    dataset = _load_if_needed()
    if key in dataset.layers:
        return dataset.layers[key].as_geojson()
    if key == "building_extraction" and store.result:
        return store.result["extracted"]
    if key == "harmonized_cadastral" and store.result:
        return store.result["harmonized"]
    raise HTTPException(status_code=404, detail=f"Unknown layer {key}")


@app.get("/api/ortho.png")
def ortho_png() -> FileResponse:
    path = DEFAULT_DATA_DIR / "ortho_preview.png"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Orthophoto preview missing")
    return FileResponse(path, media_type="image/png", headers={"Cache-Control": "max-age=3600"})


@app.get("/api/harmonized")
def harmonized() -> dict:
    result = store.require_result()
    return result["harmonized"]


@app.get("/api/harmonized.geojson")
def harmonized_download() -> JSONResponse:
    result = store.require_result()
    return JSONResponse(
        result["harmonized"],
        headers={"Content-Disposition": 'attachment; filename="harmonized_cadastral.geojson"'},
    )


@app.get("/api/conflicts")
def conflicts(
    requires_human: bool | None = Query(default=None),
    status: str | None = Query(default=None),
) -> dict:
    result = store.require_result()
    items = result["conflicts"]
    if requires_human is not None:
        items = [c for c in items if c["requires_human"] is requires_human]
    if status:
        items = [c for c in items if c["status"] == status]
    return {"count": len(items), "conflicts": items, "rules": result["rules"]}


@app.get("/api/conflicts/{conflict_id}")
def conflict(conflict_id: str) -> dict:
    result = store.require_result()
    item = next((c for c in result["conflicts"] if c["id"] == conflict_id), None)
    if item is None:
        raise HTTPException(status_code=404, detail="Conflict not found")
    return item


@app.post("/api/conflicts/{conflict_id}/decision")
def decide(conflict_id: str, payload: DecisionRequest) -> dict:
    result = store.require_result()
    try:
        updated = apply_decision(result, conflict_id, payload.action.lower(), payload.officer, payload.note)
    except KeyError:
        raise HTTPException(status_code=404, detail="Conflict not found")
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    store.save(updated)
    item = next(c for c in updated["conflicts"] if c["id"] == conflict_id)
    return {
        "conflict": item,
        "audit_entry": updated["audit"][-1],
        "stats": updated["stats"],
        "parcel": next((f for f in updated["harmonized"]["features"] if f["id"] == item["parcel_id"]), None),
    }


@app.get("/api/audit")
def audit(limit: int = Query(default=300, le=2000), parcel_id: str | None = None) -> dict:
    result = store.require_result()
    entries = result["audit"]
    if parcel_id:
        entries = [e for e in entries if e.get("parcel_id") == parcel_id]
    entries = list(reversed(entries))[:limit]
    return {"count": len(entries), "entries": entries}


@app.get("/api/stats")
def stats() -> dict:
    result = store.require_result()
    return result["stats"]


@app.get("/api/rules")
def rules() -> dict:
    result = store.require_result()
    return {"rules": result["rules"]}


@app.post("/api/reset")
def reset() -> dict:
    store.result = None
    dataset = store.load()
    return dataset.summary()


frontend_dist = ROOT / "frontend" / "dist"
if frontend_dist.exists():
    app.mount("/", StaticFiles(directory=str(frontend_dist), html=True), name="ui")
