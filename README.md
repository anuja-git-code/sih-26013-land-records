# BhuSetu — Multi-source Geospatial Harmonisation for Urban Land Records

Prototype for **Smart India Hackathon 2026, problem statement 26013**:
*Automated Integration and Intelligent Harmonization of Multi-source Geospatial Data for
Urban Land Record Management* (Ministry of Rural Development, Dept of Land Resources).

BhuSetu ingests drone footprints, orthophoto, DSM/DTM, ground truth, GNSS, municipal utility
parcels and revenue records, normalises their coordinate reference systems, extracts buildings
from imagery, matches every parcel across sources with a confidence score, resolves conflicts by
explicit rules, and sends only the uncertain cases to an officer. Every change is written to an
audit log.

All data is **synthetic**. No restricted government data, paid API, cloud storage or secret is used.

---

## Run it

### Option A — one command (Docker)

```bash
docker compose up --build
```

Open <http://localhost:8080>.

### Option B — two commands (local, after setup)

Setup once:

```bash
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt
cd frontend && npm install && cd ..
```

Start the two processes in two terminals:

```bash
cd backend && ../.venv/bin/uvicorn app.main:app --reload --port 8000
cd frontend && npm run dev
```

Open <http://localhost:3000>. API docs: <http://localhost:8000/docs>.

The backend also serves `frontend/dist` at port 8000 after `npm run build`.

### Portal pages

The UI has a public home page, a demo sign-in, and six dashboards behind it.

| Route | Page | What it shows |
|---|---|---|
| `#/` | Home | Public overview: why the problem matters, how it works, what the portal gives |
| `#/login` | Sign in | Pick a demo account, or type a name and choose a role |
| `#/dashboard` | Overview | KPI cards, resolution status, open conflicts by type, priority conflicts, latest activity |
| `#/workbench` | Map workbench | Layer toggles, confidence-coloured map, evidence and officer decision panel |
| `#/conflicts` | Conflict queue | Full review desk: queue on the left, evidence on the right |
| `#/sources` | Data sources | Every source, its CRS, feature count, handling, sample defects, file upload |
| `#/audit` | Audit trail | Searchable list of every change |
| `#/reports` | Reports | Integration summary, extraction quality, timing, rule catalogue, GeoJSON export |

Demo accounts: **Ana Sathe** (Department admin), **R. Kulkarni** (Land records officer) and
**Jury guest** (Reviewer, read only). Admin and officer can run harmonisation, upload sources and
decide conflicts. The reviewer can open every page but cannot change records. Sign-in is
client-side only: no password and no user database. A signed-out visitor who opens a protected
page goes to the sign-in page and returns to that page after sign-in.

### Run the backend tests

```bash
cd backend && ../.venv/bin/python -m pytest
```

---

## Screenshots

![Dashboard with harmonised parcels coloured by confidence](docs/dashboard.jpg)

The dashboard: sources on the left, confidence-coloured harmonised parcels on the orthophoto,
and the officer conflict queue on the right.

![Conflict evidence](docs/conflict.jpg)

A geometry-shift conflict. The revenue shape (blue dashed) and municipal shape (purple dashed)
are shown together with the extracted building. The panel shows IoU, centroid shift, attribute
agreement and the attributes from each source.

![Audit trail](docs/audit.jpg)

After approval the audit trail shows the officer, the parcel, the rule, the source change and the
confidence. Auto-resolved items are listed above it.

---

## What the demo does

1. **Home and sign-in** — the public home page explains the problem and the method. Sign in as a
   demo role to open the dashboards.
2. **Dataset loads** — revenue parcels (WGS84), municipal parcels (local engineering grid),
   drone footprints (UTM 43N), GT and GNSS points (WGS84), orthophoto/DSM/DTM rasters.
3. **Run harmonisation** — takes about 100–150 ms for 120 parcels. The overview fills with KPIs.
4. **Map workbench** — toggle each source; harmonised parcels are coloured by confidence
   (green ≥ 0.80, amber 0.60–0.80, red < 0.60). Orthophoto underlays the vector layers.
5. **Conflict queue** — open the queue, pick an item. The panel shows the rule, the metrics and
   the evidence from every source. Press **Show on map** to zoom to the parcel in the workbench.
6. **Officer decision** — type a note and approve or reject. For a shift, approval adopts the
   municipal survey geometry; rejection restores the revenue geometry.
7. **Audit trail** — the decision appears with officer name, parcel, rule, old/new source,
   reason, confidence and timestamp. Download the harmonised GeoJSON from the top bar.

### Five-minute jury script

1. Open the app on the public home page. Point out the problem cards and the four-step method.
2. Press **Sign in** and pick **Ana Sathe — Department admin**.
3. On the **Overview**, press **Run harmonisation**. It finishes in about 0.1 s: 120 parcels,
   5 vector sources, 3 rasters. The KPI cards fill: 76 auto-approved, 56 open conflicts,
   13 auto-resolved, mean confidence 0.84.
4. Open **Map workbench** in the left menu. Point out the confidence colours and toggle
   **Municipal utility parcels** and **Drone footprints**.
5. Open **Conflict queue** and pick **CF-0007 — Parcel shifted by 19.6 m**. The evidence panel
   shows both geometries and the metrics.
6. Type a note and press **Approve match**. The parcel takes the municipal survey geometry.
7. Press **Show on map** to see the same evidence in the workbench, or stay on the queue.
8. Open **Audit trail** and read the new entry aloud: officer, parcel, rule,
   `revenue_parcels → municipal_utility_parcels`, confidence.
9. Open **Reports** for extraction quality, CRS handling and the rule catalogue, then press
   **Export GeoJSON**.
10. Sign out and sign in as **Jury guest** to show the read-only role: the run button and the
    approve/reject buttons are gone.

> If the Render free service has gone to sleep, the first page load takes about a minute to wake.

### Rebuild the sample data

```bash
cd backend && ../.venv/bin/python -m app.generate --out ../data/sample
```

The generator uses seed `26013`, so the dataset is identical on every machine.

---

## Architecture

```mermaid
flowchart LR
    subgraph Sources
        A[Drone building footprints<br/>EPSG:32643]
        B[Orthophoto + DSM/DTM<br/>GeoTIFF, EPSG:32643]
        C[Ground truth points<br/>WGS84]
        D[GNSS control points<br/>WGS84]
        E[Municipal utility parcels<br/>local grid]
        F[Revenue parcels + register<br/>WGS84 + CSV]
    end

    subgraph Backend [FastAPI · Python]
        G[Ingest<br/>CRS engine + attribute mapping]
        H[Feature extraction<br/>nDSM + vegetation rejection]
        I[Spatial matcher<br/>IoU · centroid · attributes · area]
        J[Conflict rules<br/>R-01 … R-09]
        K[Audit log + officer decisions]
        L[(Harmonised GeoJSON<br/>+ conflicts + audit files)]
    end

    subgraph UI [React + Leaflet]
        M[Layer toggles · confidence map]
        N[Conflict queue + evidence]
        O[Officer approve / reject]
        P[Audit trail + report]
    end

    A --> G
    B --> G
    C --> G
    D --> G
    E --> G
    F --> G
    G --> H --> I --> J --> K --> L
    L --> M
    M --> N --> O --> K
    L --> P
    O --> K
```

```text
repo/
├── data/sample/                 synthetic dataset + metadata.json (defects recorded)
│   └── output/                  harmonized_cadastral.geojson, conflicts.json, audit_log.json, report.json
├── backend/
│   ├── app/generate.py          dataset generator (shapely, pyproj, rasterio, numpy)
│   ├── app/geo.py               CRS transforms, valid CRS aliases, normalisation helpers
│   ├── app/ingest.py            loaders, CRS detection, field aliasing, CSV join
│   ├── app/extract.py           building extraction from ortho + DSM/DTM
│   ├── app/matching.py          weighted confidence scoring + building attachment
│   ├── app/conflicts.py         rules R-01…R-09, evidence bundles, auto-resolution
│   ├── app/harmonize.py         pipeline, audit trail, officer decisions
│   ├── app/store.py             in-process state
│   ├── app/main.py              REST API + static UI
│   └── tests/                   29 tests: matching, conflicts, pipeline, API
└── frontend/src/
    ├── App.jsx                 route guard, data state, role permissions
    ├── router.js               hash router (home, login, six dashboards)
    ├── auth.js                 demo roles and browser session
    ├── portal.css              portal layout and page styles
    ├── pages/                  Home, Login, Overview, Workbench, Conflicts, Sources, Audit, Reports
    ├── components/             shell, map, conflict list, evidence panel, audit trail, report panel
    └── styles.css              base console styles
```

### Processing model

All matching is done in the metric working CRS **EPSG:32643 (UTM 43N)**. Sources arrive in three
different systems:

| Source | CRS | Handling |
|---|---|---|
| Revenue parcels, GT, GNSS | EPSG:4326 | projected to UTM 43N |
| Drone footprints, ortho, DSM/DTM | EPSG:32643 | already metric |
| Municipal utility parcels | local engineering grid (tmerc) | projected, then legacy offset of 12.4 m / −7.8 m removed |

### Confidence score

`score = 0.45 × IoU + 0.20 × exp(−centroid_distance / 25 m) + 0.20 × attribute_agreement + 0.15 × area_ratio`

`attribute_agreement` prefers the survey number; owner-name similarity (fuzzy) is the fallback.
Final parcel confidence adds building evidence: `0.85 × score + 0.15 × building_share`.

Bands: **≥ 0.80** auto-approved, **0.60–0.80** officer check, **< 0.60** low confidence.

### Conflict rules

| Code | Rule | Outcome |
|---|---|---|
| R-01-IOU | IoU ≥ 0.55 or ≥ 65 % overlap of the smaller parcel | candidate match |
| R-02-CENTROID | centroid shift > 10 m | flag; revenue geometry kept, municipal suggested |
| R-03-OVERLAP | parcels overlap > 5 % of the smaller | flag both; never trimmed silently |
| R-04-DUPLICATE | same survey number on two parcels | flag both; register decides |
| R-05-MISSING | no survey number | flag; other sources cannot supply a legal ID |
| R-06-OWNER | owner similarity < 0.60 | auto-merge spelling variant if survey numbers agree, else flag |
| R-07-AREA | recorded vs surveyed area differs > 20 % | flag; ≤ 20 % adopts surveyed area and logs it |
| R-08-CONFIDENCE | score < 0.60 / 0.60–0.80 | review required / officer check |
| R-09-ONE2MANY | two or more candidates ≥ 0.60 | best suggested, officer decides |

Auto-resolved items appear in the **Auto-resolved** filter and in the audit trail. They do not
ask for an officer.

---

## Sample dataset (120 parcels, ~1,300 features, 3 rasters)

The generator injects these defects and records them in `data/sample/metadata.json`:

- 8 shifted revenue parcels (6–14 m)
- 6 overlapping parcel boundaries
- 3 duplicate survey numbers (6 parcels)
- 4 parcels with a missing survey number
- 10 owner-name writing variants
- 5 municipal owner-value conflicts
- 9 unknown or mixed land-use spellings
- 9 recorded-area mismatches
- trees in the DSM that the orthophoto must reject during extraction
- municipal parcels offset in a local grid with a legacy datum offset

### API

| Method | Path | Use |
|---|---|---|
| GET | `/api/health` | liveness |
| GET | `/api/status` | dataset + run state |
| POST | `/api/datasets/load` | load (or reload) the sample dataset |
| POST | `/api/datasets/upload?layer=…` | replace one source with an uploaded GeoJSON |
| POST | `/api/harmonize` | run the full pipeline |
| GET | `/api/layers` | all source layers + extracted + harmonised as GeoJSON |
| GET | `/api/harmonized` | harmonised cadastral layer |
| GET | `/api/conflicts?requires_human=true` | conflict queue |
| GET | `/api/conflicts/{id}` | one conflict with evidence |
| POST | `/api/conflicts/{id}/decision` | `{"action":"approve","officer":"…","note":"…"}` |
| GET | `/api/audit` | audit trail, newest first |
| GET | `/api/stats` | run metrics and timings |
| GET | `/api/rules` | rule catalogue |

---

## Problem statement → feature map

Wording from the PS 26013 statement, and where this prototype implements it:

| Problem statement wording | In this prototype |
|---|---|
| "Drone imagery / building footprint datasets" | `drone_footprints.geojson`, ingested and matched to extracted buildings |
| "Orthorectified Imagery (ORI), DSM/DTM datasets" | `ortho.tif`, `dsm.tif`, `dtm.tif`; nDSM extraction with vegetation rejection (`extract.py`) |
| "Ground Truthing (GT) datasets, GNSS/CORS survey data" | GT and GNSS point layers, plus residual checks against extracted buildings and parcel corners |
| "Municipal GIS layers, utility network data" | municipal utility parcel layer in a local grid |
| "Revenue records / existing cadastral maps" | `revenue_records.csv` joined to `revenue_parcels.geojson` |
| "Geo-referencing and coordinate transformation engine" | `geo.py`: CRS aliases, pyproj transforms, legacy-offset removal, metric working frame |
| "Intelligent attribute mapping" | `ingest.py`: field aliases, survey-number normalisation, canonical land-use vocabulary, owner-name cleanup |
| "AI/ML-based spatial matching algorithms" | weighted spatial + attribute matcher with per-match confidence (`matching.py`) |
| "Automated topology correction" | invalid geometries repaired, duplicates detected, overlaps flagged, no silent trimming |
| "Confidence scoring for integrated outputs" | score formula, confidence bands on every parcel, used for map colouring |
| "Spatial conflict resolution framework" | rule catalogue R-01…R-09, auto-resolution where safe, human queue otherwise |
| "Change detection mechanisms" | ortho/DSM extraction compared with drone footprints (IoU) and prior records; deviations become conflicts and audit entries |
| "Reduce manual GIS integration efforts" | one click replaces manual joins; 120 parcels in ~0.1 s |
| "Improve accuracy and consistency of urban land records" | one harmonised layer, canonical attributes, surveyed areas, evidence per decision |
| "Enable inter-departmental spatial data exchange" | all sources + harmonised output served as GeoJSON over a REST API; GeoJSON download |
| "Accelerate cadastral finalization processes" | auto-approval of high-confidence matches, officer queue only for exceptions |
| "Standardized digital land governance" | audit log with actor, rule, source, reason, confidence for every change |

---

## Tests

```bash
cd backend && ../.venv/bin/python -m pytest
```

- `test_matching.py` — score behaviour, thresholds, candidate selection, building attachment.
- `test_conflicts.py` — shift, overlap, duplicate ID, missing survey number, owner rules,
  auto-resolution, approve/reject effects and double-decision guard.
- `test_pipeline.py` — all sources ingested, CRS alignment, output schema, evidence completeness,
  audit stages, extraction quality.
- `test_api.py` — end-to-end API flow including an officer approval and its audit entry.

## Limitations (honest scope)

- Rasters are small synthetic tiles; no tiling or GPU inference is included.
- The matcher is rule-weighted spatial analytics, not a trained ML model. It is explainable by design.
- State is in memory (plus files in `data/output/`); there is no multi-user database.
- OSM basemap tiles need internet. All project layers still render from the backend without them.
- Sign-in is a demo role pick. The name and role live in the browser session; the API has no
  authentication and no user database. A real deployment needs government SSO and server-side
  role checks.
