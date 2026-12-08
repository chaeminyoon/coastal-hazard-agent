<div align="center">

<p align="center">
  <a href="README.md">English</a> | <a href="README.ko.md">한국어</a>
</p>

# Coastal Hazard Intelligence Agent

**Map selections become server-enforced SQL tables, and every report sentence traces back to raw geospatial records.**

<p align="center">
  <a href="https://coastal-hazard-demo.onrender.com/"><img src="https://img.shields.io/badge/Live_Demo-Render_(EN)-0EA5E9?logo=render&logoColor=white" alt="Live Demo"></a>
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white" alt="Python 3.12">
  <img src="https://img.shields.io/badge/FastAPI-service-009688?logo=fastapi&logoColor=white" alt="FastAPI">
  <img src="https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=111" alt="React 19">
  <a href="https://github.com/chaeminyoon/coastal-hazard-agent/actions/workflows/ci.yml"><img src="https://github.com/chaeminyoon/coastal-hazard-agent/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/output-Markdown_%2B_HWPX-2563EB" alt="Markdown + HWPX">
</p>

**[Try Live Demo (English · Render Free)](https://coastal-hazard-demo.onrender.com/)** *(free tier sleeps after 15 min idle — cold-starts in ~30–60s)*

[Live Demo](https://coastal-hazard-demo.onrender.com/) · [SQL Grounding](#1-every-number-comes-from-executed-sql) · [Scoped SQL](#2-map-selections-become-a-sql-table) · [Traceability](#3-104-sentence-to-evidence-links) · [Architecture](#architecture) · [Quick Start](#quick-start) · [Validation](#validation)

<img src="docs/assets/spatial-analysis-satellite.jpg" width="92%" alt="443 coastal hazard risk grid cells in Suyeong-gu, Busan overlaid on satellite imagery">

</div>

> **Note on media & live demo:** Screenshots, GIFs, and the sample report PDF below are unedited captures from the live Korean production deployment (Suyeong-gu, Busan: 443 grid cells). The hosted [Render Live Demo](https://coastal-hazard-demo.onrender.com/) runs an **English public demo version** powered by a deterministic 72-cell synthetic dataset (`Bayview`) so anyone can exercise the SQL grounding, GeoPackage Spatial Studio, in-process MCP charts, report generation/revision, and sentence provenance without private datasets or LLM API keys.

Coastal hazard workflows typically split across disconnected tools: statistics tables, GIS grid layers, charting scripts, and word processors. Exporting a high-risk zone from a GIS map into a spreadsheet breaks data provenance the moment figures are copied into a report.

This system keeps the analytical chain intact. Natural-language questions query read-only DuckDB and GeoPackage stores directly; polygons drawn on the map rebind the SQL target table for follow-up queries; and generated report sentences link back to verified statistics, executed SQL, source GPKG columns, and map filters.

**The LLM drafts prose while executed SQL supplies every number.** Draft sentences are checked deterministically against source records before assembly, and any sentence that fails numerical verification is excluded.

## At a Glance

|  |  |  |
|---|---|---|
| **55** API endpoints | **30** risk indicators (5 composite + 25 raw factors) | **7-stage** report pipeline |
| **7,917** LOC backend · **6,258** LOC frontend | DuckDB + GeoPackage read-only analytics | **107** frontend tests + **187** backend unit tests |
| 2 FastAPI replicas · 8 RQ workers · Nginx gateway | Server-enforced `selected_grid` SQL scoping | Markdown · HWPX (Korean gov doc) · Map PNG |

All captures and metrics below were recorded directly from the **2026-08-25 production server** for Suyeong-gu, Busan (443 grid cells), matching the [24-page original Korean report PDF](docs/assets/report-sample/coastal-hazard-report-sample.pdf).

---

## 1. Every Number Comes From Executed SQL

When asked *"Which 5 districts (dong) in Suyeong-gu have the highest high-risk share?"*, the agent pauses to disambiguate the metric definition before running SQL.

![DuckDB data query and SQL evidence](docs/assets/demos/01-data-query.gif)

<div align="center"><sub>Live execution: question → metric definition prompt → answer → raw result table → executed SQL</sub></div>

"High-risk share" has two distinct denominators that reverse the ranking: per-district total cells versus share of all high-risk cells across the municipality. The server presents both formulas with explicit numerators, denominators, and units, and waits for user selection before executing SQL.

Result after choosing per-district share (`high_risk_ratio`):

| District (`ADM_NM`) | `high_risk_count` | `total_count` | `high_risk_pct` |
|---|---:|---:|---:|
| Namcheon 2-dong (`남천2동`) | 12 | 56 | **21.4** |
| Millak-dong (`민락동`) | 28 | 172 | 16.3 |
| Gwangan 2-dong (`광안2동`) | 10 | 66 | 15.2 |
| Namcheon 1-dong (`남천1동`) | 6 | 70 | 8.6 |
| Gwangan 1-dong (`광안1동`) | 0 | 22 | 0 |

Each response card stores the summary, inline chart, raw result table, and executed SQL together.

## 2. Map Selections Become a SQL Table

Drawing a polygon on the map updates more than the UI layer: it changes the SQL relation queried by subsequent questions.

![Custom area selection analysis on the map](docs/assets/demos/09-selection-analysis.gif)

<div align="center"><sub>Live execution: dragged polygon intersects 342 GPKG grid cells (mean grade 3.16; 55 cells in grades 4–5, 16.1%)</sub></div>

Selected grid IDs are registered server-side as a scoped relation `selected_grid`. Subsequent chat queries read `selected_grid` instead of `grid`.

![Server-enforced SQL scoped to selected_grid](docs/assets/demos/13-scoped-sql.gif)

```sql
SELECT "ADM_NM", COUNT(*) AS high_risk_cells       -- live query alias: 고위험_격자수
FROM selected_grid                                  -- server-enforced scope (replaces base `grid`)
WHERE "SD_NM" = '부산광역시'                         -- Busan Metropolitan City
  AND "SGG_NM" = '수영구'                           -- Suyeong-gu
  AND CAST("위험성지수_등급" AS INT) BETWEEN 4 AND 5 -- composite risk grade 4–5
GROUP BY "ADM_NM"
ORDER BY high_risk_cells DESC
LIMIT 1
```

<div align="center"><sub>Live execution: SQL generated and enforced for "Which district has the most high-risk cells in the selected area?"</sub></div>

Rather than relying on prompt instructions ("only look at the selection"), the backend inspects generated SQL and rejects queries targeting out-of-scope tables before execution.

### Diagnosing Why the Selection Is High-Risk

Beyond counting intersecting cells, the server compares factor-level values inside the selection against the district-wide baseline to pinpoint risk drivers.

<img src="docs/assets/selection-drivers.jpg" width="92%" alt="Selection driver attribution card comparing local and district averages">

| Primary Driver | Selected Mean | District Mean | Grade 4–5 Share Gap (Selection − District) |
|---|---:|---:|---:|
| Wave height (`파랑`, Hazard) | 3.9 m | 3.9 m | **+2.3%p** |
| Flooded area (`침수면적`, Sensitivity) | 697.7 m² | 538.63 m² | **+1.5%p** |
| Aquaculture (`양식장`, Exposure) | 924.51 m² | 911.84 m² | +0.3%p |

*Note: The first two columns report raw physical factor means (`m`, `m²`), whereas the gap column measures the difference in Grade 4–5 cell share (`selected_high_risk_pct - district_high_risk_pct`), capturing upper-tail risk concentration even when overall averages are similar.*

In the same card, high-risk shares are decomposed across composite indices (Overall 16.1%, Hazard 10.2%, Exposure 87.1%, Sensitivity 90.9%, Adaptive Capacity 0%), showing that this zone is driven by concentrated exposed assets and sensitivity rather than extreme external forcing.

## 3. 104 Sentence-to-Evidence Links

Running `/보고서작성` triggers an asynchronous 7-stage LangGraph pipeline via Redis/RQ:

```text
ingest → analyze → visualize → narrate → verify → compose → convert
```

![7-stage report generation pipeline](docs/assets/demos/06-report-pipeline.gif)

<div align="center"><sub>Live execution: Suyeong-gu report completed in <b>2m 06s</b> (05:42:13 → 05:44:19), including 20 DuckDB queries, GPKG spatial layers, and HWPX export</sub></div>

Clicking any underlined sentence in the generated report opens its provenance trail:

<img src="docs/assets/sentence-evidence-map.jpg" width="96%" alt="Clicking a report sentence highlights matched statistics, GPKG fields, and map filter">

<div align="center"><sub>Live execution: report sentence → matched stat key → GPKG field → map filter in one view</sub></div>

Trace shown in the capture above:

1. **Report sentence**: *"Grade-3 grid cells account for 375 of the total, or 84.7%"* (`3등급 격자가 375개로 전체의 84.7%를 차지`)
2. **Matched statistic keys**: `위험성등급분포.3.count = 375`, `위험성등급분포.3.pct = 84.7`
3. **Source GPKG fields**: `FTR_IDN`, `SD_NM`, `SGG_NM`, `위험성지수_등급`
4. **View on Map** filters the map directly to Grade 3 (`375 matched · 375 displayed`)

Across this single report, **104 sentence-to-evidence links** were verified, ending with numerical verification status `passed`.

![Report direct editing and sentence provenance](docs/assets/demos/07-report-evidence.gif)

Users can edit Markdown directly or request section rewrites in chat; edits are re-verified against source stats, saved as versioned files (`_v2`, `_v3`), and exported as Markdown or HWPX (Korean government document format).

## 4. Shared State Between Chat and Map

Switching risk indicators updates grid colors, legends, grade counts, and attribute tables in sync.

![Indicator switching and spatial grade filtering](docs/assets/demos/03-spatial-analysis.gif)

<div align="center"><sub>Live execution: Overall Risk → Sensitivity → Sea-Level Rise (only <b>73 of 443</b> cells are assessed; unassessed cells stay explicitly labeled rather than coerced to grade 0)</sub></div>

Additional capabilities (region comparison, Esri satellite basemap switching, Shapefile annotation uploads, MCP chart recommendations, saved analysis scenarios, and map PNG export) are documented in [Feature Details](docs/FEATURES.md).

## Sample Generated Report

24-page Suyeong-gu, Busan coastal hazard assessment generated by the pipeline (Markdown → HWPX → PDF): [coastal-hazard-report-sample.pdf](docs/assets/report-sample/coastal-hazard-report-sample.pdf) *(24-page original Korean report PDF)*.

| Cover | Composite Risk Map | District Risk Ranking |
|:---:|:---:|:---:|
| [![Report cover](docs/assets/report-sample/report-cover.png)](docs/assets/report-sample/report-cover.png) | [![Composite risk map](docs/assets/report-sample/report-risk-map.png)](docs/assets/report-sample/report-risk-map.png) | [![District ranking](docs/assets/report-sample/report-region-analysis.png)](docs/assets/report-sample/report-region-analysis.png) |

## Architecture

```mermaid
flowchart LR
    U[User] --> N[Nginx Gateway]
    N --> API[FastAPI Replicas x2]
    API --> Q[Query Service]
    API --> S[Spatial Service]
    Q --> D[(DuckDB)]
    S --> G[(GeoPackage)]
    S --> SG[selected_grid]
    SG --> Q
    API --> P[(PostgreSQL)]
    API --> R[(Redis / RQ)]
    R --> W[Report Workers x8]
    W --> L[LangGraph Pipeline]
    API --> M[Data-Analyze-MCP]
    D --> UI[React UI]
    G --> UI
    L --> O[Markdown / HWPX]
    M --> C[Recommended Charts]
    O --> UI
    C --> UI
```

Two stateless FastAPI replicas sit behind Nginx and share the same query, spatial, and reporting services. Raw DuckDB and GeoPackage files are accessed strictly read-only. Accounts, sessions, conversations, and analysis history live in PostgreSQL; background report jobs run on Redis/RQ; outputs reside on shared storage.

| Component | Role |
|---|---|
| React 19 · TypeScript · Vite | Conversational workspace, Leaflet spatial studio, report editor |
| FastAPI · Python 3.12 | Auth, query, spatial, history, admin, and report APIs (55 endpoints) |
| DuckDB · GeoPackage | Tabular analytics and spatial grid queries |
| PostgreSQL · Redis/RQ | Persistent state and asynchronous report worker queue |
| LangGraph | Staged report generation, verification, and conversion |
| Data-Analyze-MCP | Scoped statistical analysis and accessibility-checked chart generation |
| Nginx · Docker Compose | Single gateway, horizontal API replicas, and deployment orchestration |

## Quick Start

### Try Locally in 1 Minute (Synthetic Demo Mode)

The private `Coastal-Assessment-Agent` core dataset is excluded from this repository, so you can build the React UI and boot the full stack locally against a deterministic 72-cell synthetic GeoPackage + Parquet grid (`COASTAL_DEMO_MODE=1`):

```bash
cd frontend && npm ci && npm run build && cd ..
pip install -r requirements.demo.txt
python scripts/run_demo.py
```

Or run Uvicorn directly (or build/run the single-container demo image):

```bash
COASTAL_DEMO_MODE=1 uvicorn coastal_web.main:app --app-dir backend --reload

# Single-container Docker demo (UI + API)
docker build -f deploy/Dockerfile.demo -t coastal-hazard-demo .
docker run --rm -p 10000:10000 coastal-hazard-demo
```

#### Free Cloud Deployment on Render ($0, No Credit Card Required)

The hosted demo runs at **[coastal-hazard-demo.onrender.com](https://coastal-hazard-demo.onrender.com/)** via [render.yaml](render.yaml) pointing to [deploy/Dockerfile.demo](deploy/Dockerfile.demo) and lightweight [requirements.demo.txt](requirements.demo.txt) (~335 MB peak RSS under Render's 512 MB budget):

1. In Render, choose **New + -> Blueprint** (or **Web Service**) and connect this GitHub repository.
2. Render builds [deploy/Dockerfile.demo](deploy/Dockerfile.demo) on the **Free** plan ($0, no card required; sleeps after 15 minutes of inactivity and wakes in ~30–60s on the next request).

For **Hugging Face PRO** users who prefer a Docker Space (`2 vCPU / 16 GB RAM`, 48h sleep timeout; creating new Docker Spaces on HF requires PRO):

```bash
HF_TOKEN=<your_write_token> ./scripts/deploy_hf_space.sh <hf_username>/<space_name>
```

What this exercises offline in 100% English across synthetic regions (`Bayview Harbor District` and `Bayview Lighthouse District`):
- Spatial GeoJSON layers including unassessed (`null`) cells on the `sea_level_rise` metric, hotspot/radius analysis, and map PNG export
- Polygon-scoped natural-language SQL queries joining `selected_grid` against the district baseline in DuckDB + in-process MCP analytics charts
- Asynchronous 7-stage report generation with matplotlib map rendering, direct edit / section revision, and live SQL provenance inspection

#### Public Demo vs. Production Architecture

| Capability | Public Live Demo (`COASTAL_DEMO_MODE=1`) | Production Deployment (`compose.service.yml`) |
|---|---|---|
| **Dataset & CRS** | Deterministic 72-cell synthetic grid (`Bayview`, generated by [demo_mode.py](backend/coastal_web/demo_mode.py) into `COASTAL_ARTIFACT_ROOT/demo_data`) | Full Korean national GeoPackage & DuckDB/Parquet caches (`Coastal-Assessment-Agent`) |
| **NL-to-SQL & Revision** | Offline `DemoQueryEngine` + deterministic `demo_ask` / `demo_revise_section` (no external API keys) | Live LLM Text-to-SQL + LangGraph verification & LLM section rewrites |
| **MCP Analytics** | `DemoMcpAnalysisService` (`matplotlib` + `pandas` auto/custom 10-chart renderer) | Dedicated `Data-Analyze-MCP` FastMCP subprocess environment (`.venv-mcp`) |
| **Map Exports** | Live GPKG choropleth PNG + vector/grid backdrop fallback when OSM tiles are unreachable | `contextily` satellite & OpenStreetMap basemap tiles |
| **Report Output & Runtime** | Markdown + `risk_map.png` + interactive provenance on single-container Render Free (512 MB RAM) | Markdown + Korean HWPX conversion queued on PostgreSQL + Redis/RQ + 8 workers |

### Production Setup (Private Analysis Package)

#### Prerequisites

- Docker Engine & Docker Compose
- A separately provisioned `Coastal-Assessment-Agent` analysis package (DuckDB/Parquet caches, GeoPackage grids, and reporting engine, excluded from this public repository for data-governance and size reasons)

```bash
git clone https://github.com/chaeminyoon/coastal-hazard-agent.git
cd coastal-hazard-agent
cp .env.service.example .env.service
# Fill in COASTAL_AGENT_ROOT, Postgres/Redis passwords, and a 32+ char COASTAL_SESSION_SECRET

docker compose --env-file .env.service -f deploy/compose.service.yml up -d --build --scale worker=8

# Create initial admin account
docker compose --env-file .env.service -f deploy/compose.service.yml run --rm api-1 \
  python -m coastal_web.admin_cli admin

curl http://127.0.0.1:8080/health/ready
```

### Local Development

The frontend requires **Node.js 24** (`>=24.14.0`).

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
cd frontend && npm ci && npm run build && cd ..
```

## Validation

| Check | Result | Notes |
|---|---|---|
| GitHub Actions Frontend CI (Node 24) | **107 passed** across 7 files | Includes EN/KO demo mode specs, `tsc --noEmit`, and Vite production build |
| GitHub Actions Backend CI (Python 3.12) | **187 passed, 7 skipped** | Includes `test_demo_mode.py`; private `coastal_agent` engine & optional PostgreSQL integration tests skip cleanly when absent |
| Production container benchmark (2026-08-25) | **184 passed, 1 skipped** (backend) · 2m 06s report run | Measured on live server with full engine & data attached |

```bash
python -m pytest -q tests     # Backend unit & API regression suite
cd frontend && npm test      # Frontend Vitest suite (Node 24)
```

## Operations & Security

- Secrets (`.env*`), source `.xlsx`/`.gpkg` files, user chats, and generated artifacts are excluded from Git.
- PostgreSQL and Redis run on an internal Compose network with no exposed host ports.
- Service containers enforce `read_only`, `cap_drop: ALL`, and `no-new-privileges`.
- Shapefile annotation uploads validate geometry/CRS and cap payloads at 50 MB / 5,000 features.
- Backup and restore scripts require explicit confirmation (`--confirm-restore`) before replacing DB and artifact volumes.

## Project Structure

```text
backend/coastal_web/
  demo_mode.py         Synthetic 72-cell GPKG/Parquet generator, offline SQL, reports & MCP charts
  api.py / services.py FastAPI routers, spatial engine, SQL scoping, provenance & EN/KO localization
frontend/src/          React conversational UI, EN/KO i18n, Leaflet spatial studio, report editor
tests/                 Backend API, auth, queue, spatial & test_demo_mode.py regression suite
docs/                  Feature specifications, live demo GIFs, and sample Korean report PDF
deploy/                Dockerfile, Dockerfile.demo, Compose definitions, and Nginx configuration
render.yaml            Render Free ($0) Docker Blueprint configuration
requirements.demo.txt  Lightweight Python dependency set for the 512 MB demo runtime
migrations/            PostgreSQL Alembic migrations
scripts/               run_demo.py launcher, deploy_hf_space.sh, MCP setup & backup utilities
```

## Related Projects & Documentation

- `Analyze-Report-Agent` *(private reporting engine)*: Core DuckDB/GPKG statistical verification and Markdown/HWPX pipeline
- [Data-Analyze-MCP](https://github.com/chaeminyoon/Data-Analyze-MCP): Natural-language data analysis and accessibility-validated visualization MCP server
- [Feature Details (English)](docs/FEATURES.md) · [기능 구현 상세 (한국어)](docs/FEATURES.ko.md)
- [Sample Report PDF](docs/assets/report-sample/coastal-hazard-report-sample.pdf)

## License

Published for portfolio review; see [LICENSE](LICENSE). All screenshots, GIFs, and report figures reflect live production-server executions rather than mockups.
