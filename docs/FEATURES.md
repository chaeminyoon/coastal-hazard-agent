<p align="left">
  <a href="FEATURES.md">English</a> | <a href="FEATURES.ko.md">한국어</a>
</p>

# Feature Implementation Details

This document explains how each user-facing capability maps to backend endpoints, DuckDB/GeoPackage queries, and provenance tracking.

## Demo Quick Links

| Feature | Live Capture |
|---|---|
| Data Query & SQL Evidence | [View](assets/demos/01-data-query.gif) |
| Region Comparison & Map Sync | [View](assets/demos/02-region-comparison.gif) |
| Indicator & Grade Spatial Analysis | [View](assets/demos/03-spatial-analysis.gif) |
| Satellite Basemap & SHP Annotation | [View](assets/demos/04-shapefile-annotation.gif) |
| MCP Recommended Visualization | [View](assets/demos/05-mcp-analysis.gif) |
| 7-Stage Report Pipeline | [View](assets/demos/06-report-pipeline.gif) |
| Report Editing & Sentence Traceability | [View](assets/demos/07-report-evidence.gif) |
| Session Save & Restore | [View](assets/demos/08-session-history.gif) |
| Custom Polygon Area Analysis | [View](assets/demos/09-selection-analysis.gif) |
| Selection Risk Driver Attribution | [View](assets/demos/10-selection-drivers.gif) |
| Server-Enforced Scoped SQL | [View](assets/demos/13-scoped-sql.gif) |
| Saved Scenarios & Re-execution | [View](assets/demos/11-scenario-save.gif) |
| Map Image Export | [View](assets/demos/12-map-export.gif) |

## 1. Conversational Data Queries

1. User asks a natural-language question scoped to a province/district.
2. Backend combines session region context with prior turns.
3. `POST /api/queries` invokes the read-only DuckDB query engine.
4. Response returns narrative answer, executed SQL, raw result table, query count, and deterministic numerical verification status (`grounded`).

### Metric-Definition Disambiguation

Ambiguous queries like *"districts with the highest high-risk ratio"* pause before running SQL and ask the user to choose between explicit formulas (per-district denominator vs. municipality-wide share). The chosen formula is injected into `analysis_context` and executed directly by the server.

## 2. Region Comparison

`POST /api/comparisons` applies identical indicator and grade definitions across compared regions and renders uniform summary cards with a **View on Map** action that syncs the spatial workspace.

## 3. Indicator-Level GPKG Spatial Analysis

Reads 30 indicator grade columns (5 composite indices + 25 raw hazard/exposure/sensitivity/adaptive-capacity factors) directly from GPKG metadata via `GET /api/spatial/layer` and `GET /api/spatial/features`.

## 4. Real-Time Chat–Map Synchronization

Spatial context extracted from chat responses (province, district, sub-district focus, risk grades, indicator) automatically opens and updates the map panel. Natural-language spatial commands support multi-indicator `AND` filtering, buffer/adjacency queries (`500m`), connected high-risk hotspot clustering, and single-cell risk attribution.

## 5. Satellite Basemap & Shapefile Annotation

Switches seamlessly between OpenStreetMap and Esri World Imagery while preserving active layers and viewport. Accepts `.zip` or multi-file Shapefile bundles (`.shp/.shx/.dbf/.prj/.cpg`) via `POST /api/spatial/annotations`, validates CRS, converts to `EPSG:4326` GeoJSON via Pyogrio, and supports persistent attribute labels.

## 6. Custom Polygon Selection Analysis

![Custom area selection analysis](assets/demos/09-selection-analysis.gif)

`POST /api/spatial/selections` reprojects user-drawn polygons from `EPSG:4326` to the GPKG CRS, computes exact geometric intersections, caps rendered GeoJSON at 5,000 cells (`truncated` flag) while computing exact statistics across all intersected cells, and breaks down grade 4–5 overlap across all composite indices.

## 7. Selection Driver Attribution

![Selection driver attribution](assets/demos/10-selection-drivers.gif)

Joins GPKG `FTR_IDN` against DuckDB `*_원자료` raw columns, compares selection vs. district means across all 25 factors with explicit hardcoded physical units (`mm/h`, `m/s`, `m`, `m²`, etc.), and surfaces the top 5 drivers ranked by high-risk share gap.

## 8. Server-Enforced Scoped SQL (`selected_grid`)

![Server-enforced scoped SQL](assets/demos/13-scoped-sql.gif)

Rather than trusting client-supplied grid IDs, the server recomputes geometry intersections and registers `selected_grid` in DuckDB. SQL validation rejects queries against out-of-scope tables or legacy scope identifiers before execution.

## 9. Saved Scenarios & Re-execution

`GET/POST/DELETE /api/spatial/scenarios` and `POST /api/spatial/scenarios/{id}/run` persist GeoJSON boundaries, indicator filters, and latest outputs per `user_id` (`ON DELETE CASCADE`).

## 10. Map PNG Export

![Map PNG export](assets/demos/12-map-export.gif)

`POST /api/spatial/exports` generates 9 combinations of basemap (`satellite`, `map`, `transparent`) × scope (`region`, `viewport`, `selection`), reprojecting to `EPSG:3857` for basemap alignment.

## 11. MCP Advanced Analytics

Passes only verified DuckDB query result CSVs (never raw databases) to [Data-Analyze-MCP](https://github.com/chaeminyoon/Data-Analyze-MCP) to recommend and render accessibility-validated charts inline.

## 12. Asynchronous 7-Stage Report Pipeline

`POST /api/reports` enqueues Redis/RQ worker jobs executing `ingest → analyze → visualize → narrate → verify → compose → convert`, streaming stage progress over SSE (`GET /api/reports/{job_id}/events`) with cancellation and retry support.

## 13. Sentence-Level Provenance & Map Linking

Decomposes completed Markdown reports sentence-by-sentence, linking numerical claims to statistic paths, executed SQL rows, GPKG column names, and interactive map filters.

## 14. Direct Markdown Editing & Versioning

Manual edits and section-level chat revisions re-run numerical/region verification and store passing edits as immutable revisions (`_v2`, `_v3`, …).

## 15–17. Session History, Material Basket, and A/B Selection Comparison

Persists full conversation + spatial context per user; allows users to curate query tables, MCP charts, and map PNGs into report inputs; and supports side-by-side geometric A/B area comparison.

## 18–20. Multi-User Admin Operations, Data Quality Diagnostics, and Testing

Includes Argon2 auth, admin audit logs, active session revocation, `GET /api/data-quality` schema/missingness diagnostics (explicitly gating unsupported time-series features), and automated backend/frontend regression suites including dedicated `selected_grid` SQL-scoping tests.
