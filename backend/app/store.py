"""Tiny in-process state store.

A database is not needed for a single-node demo: the pipeline result lives in
memory and is also written to data/output/ so the jury can inspect files.
"""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

from .harmonize import persist_state
from .ingest import Dataset, load_dataset

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = ROOT / "data" / "sample"


class Store:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.dataset: Dataset | None = None
        self.result: dict | None = None
        self.last_run_ms: float | None = None

    def load(self, data_dir: Path | None = None, key: str = "urban_multisource_demo") -> Dataset:
        with self._lock:
            self.dataset = load_dataset(data_dir or DEFAULT_DATA_DIR, key)
            self.result = None
            return self.dataset

    def ensure_dataset(self) -> Dataset:
        with self._lock:
            if self.dataset is None:
                self.load()
            return self.dataset  # type: ignore[return-value]

    def set_result(self, result: dict, elapsed_ms: float | None = None) -> None:
        with self._lock:
            self.result = result
            self.last_run_ms = elapsed_ms

    def require_result(self) -> dict:
        with self._lock:
            if self.result is None:
                raise RuntimeError("No harmonisation result yet. Run POST /api/harmonize first.")
            return self.result

    def reload(self, data_dir: Path | None = None, key: str = "urban_multisource_demo") -> Dataset:
        return self.load(data_dir, key)

    def save(self, result: dict) -> None:
        with self._lock:
            self.result = result
            if self.dataset is not None:
                persist_state(self.dataset, result)

    def status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "dataset_loaded": self.dataset is not None,
                "harmonized": self.result is not None,
                "last_run_ms": self.last_run_ms,
                "dataset": self.dataset.summary() if self.dataset else None,
            }


store = Store()
