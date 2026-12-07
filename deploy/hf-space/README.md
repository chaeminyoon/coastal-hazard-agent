---
title: Coastal Hazard Intelligence Agent (Demo)
emoji: 🌊
colorFrom: blue
colorTo: slate
sdk: docker
app_port: 7860
short_description: Interactive geospatial coastal risk SQL + LangGraph demo
---

# Coastal Hazard Intelligence Agent (Synthetic Demo)

This Hugging Face Space runs **Coastal Hazard Intelligence Agent** in offline synthetic demo mode (`COASTAL_DEMO_MODE=1`) (`CPU Basic` 2 vCPU / 16 GB RAM; note creating new Docker Spaces on Hugging Face requires a PRO subscription).

## Synthetic Regions

All analytics and spatial maps run on a deterministic 72-cell GeoPackage + Parquet dataset pre-generated during the container build:

- **`가상광역시 해안구`** (`해안1동`, `해안2동`, `항구동`, `방파제동`) — includes higher-exposure coastal districts and unassessed (`null` / `미평가`) cells on the `해수면 상승` metric.
- **`가상광역시 등대구`** (`등대동`, `백사장동`) — secondary synthetic district for cross-region comparison.

## What to Try

1. **Natural-language DuckDB SQL queries**: Inspect unassessed sea-level rise grids or rank high-risk districts with full executed SQL provenance.
2. **Spatial Studio & `selected_grid`**: Draw polygons on the map to rebind follow-up SQL queries to the selected grid cells.
3. **7-stage report generation**: Run a comprehensive coastal risk report and trace generated sentences back to source statistics and SQL queries.

> Source repository: [chaeminyoon/coastal-hazard-agent](https://github.com/chaeminyoon/coastal-hazard-agent) · See `README.app.md` for full architecture and production deployment docs.
