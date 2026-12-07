"""Deterministic synthetic data demo mode for local coastal-hazard-agent runs."""

from __future__ import annotations

import math
import os
import random
import re
import uuid
from pathlib import Path
from typing import Any

from .mcp_analysis import (
    CHART_TYPES,
    SAFE_OWNER_ID,
    _chart_analysis,
    _chart_input,
    _validate_chart_spec,
    _write_csv,
)
from .services import (
    SPATIAL_FACTOR_GROUPS_EN,
    SPATIAL_FACTOR_LABELS_EN,
    QueryService,
    ReportManager,
    SpatialService,
)

DEMO_LAYER = "grid"

_COMPOSITE_GRADE_COLUMNS = (
    "risk_index_grade",
    "hazard_index_grade",
    "exposure_index_grade",
    "sensitivity_index_grade",
    "reduction_index_grade",
)

_DEMO_REGIONS = (
    ("Bayview", "Harbor District", ("Harbor 1", "Harbor 2", "Pier", "Breakwater")),
    ("Bayview", "Lighthouse District", ("Lighthouse", "Sandbar")),
)

_HIGH_EXPOSURE_SUBREGIONS = {"Pier", "Breakwater"}

_RAW_RANGE_BY_FACTOR: dict[str, tuple[float, float, int]] = {
    "wind": (14.0, 29.0, 1),
    "rainfall": (28.0, 96.0, 1),
    "storm_surge": (0.4, 2.8, 2),
    "wave_height": (1.1, 4.9, 2),
    "sea_level_rise": (2.0, 6.2, 2),
    "population": (120.0, 2400.0, 0),
    "elderly_population": (25.0, 620.0, 0),
    "hazardous_facilities": (1.0, 5.0, 0),
    "steep_slopes": (1.0, 5.0, 0),
    "erosion_zones": (1.0, 5.0, 0),
    "shelters": (0.2, 1.8, 2),
    "disaster_fund": (15.0, 95.0, 1),
    "public_staff": (12.0, 48.0, 1),
    "volunteers": (4.0, 26.0, 1),
    "safety_insurance": (1000.0, 10000.0, 0),
}

_DISALLOWED_SQL_RE = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|ATTACH|DETACH|COPY|PRAGMA|REPLACE)\b",
    re.IGNORECASE,
)

_FACTOR_KEYWORDS: tuple[tuple[tuple[str, ...], str, str], ...] = (
    (("sea level", "sea_level_rise", "해수면"), "sea_level_rise", "mm/yr"),
    (("wind", "strong wind", "강풍"), "wind", "m/s"),
    (("rain", "rainfall", "heavy rainfall", "강우"), "rainfall", "mm/h"),
    (("surge", "storm surge", "해일"), "storm_surge", "m"),
    (("wave", "wave height", "파랑"), "wave_height", "m"),
    (("elderly", "senior", "고령"), "elderly_population", "people"),
    (("population", "인구"), "population", "people"),
    (("flood", "inundation", "침수"), "flood_area", "m²"),
    (("building", "건물"), "buildings", "m²"),
    (("farmland", "농경지"), "farmland", "m²"),
    (("greenhouse", "시설재배"), "greenhouses", "m²"),
    (("industrial", "산업"), "industrial_sites", "m²"),
    (("road", "도로"), "roads", "m²"),
    (("aquaculture", "양식장"), "aquaculture", "m²"),
    (("port", "harbor", "pier", "항만"), "ports_harbors", "m²"),
    (("hazard facilit", "위험시설"), "hazardous_facilities", "grade"),
    (("basement", "지하"), "basements", "m²"),
    (("erosion", "침식"), "erosion_zones", "grade"),
    (("slope", "steep", "급경사"), "steep_slopes", "grade"),
    (("heritage", "문화재"), "heritage_sites", "m²"),
    (("shelter", "대피소"), "shelters", "cap/person"),
    (("fund", "기금"), "disaster_fund", "USD/person"),
    (("staff", "공무원"), "public_staff", "per 10k"),
    (("volunteer", "방재단"), "volunteers", "per 10k"),
    (("insurance", "보험"), "safety_insurance", "USD"),
)


def _clamp_grade(value: float) -> int:
    return max(1, min(5, int(round(value))))


def ensure_demo_assets(demo_root: Path, locale: str = "en") -> tuple[Path, Path]:
    """Generate deterministic 72-cell English GeoPackage and Parquet assets if missing."""
    del locale
    import geopandas as gpd
    import pandas as pd
    from shapely.geometry import box

    demo_root = Path(demo_root)
    demo_root.mkdir(parents=True, exist_ok=True)
    gpkg_path = demo_root / "demo_risk_en.gpkg"
    parquet_path = demo_root / "demo_grid_en.parquet"
    if (
        gpkg_path.is_file()
        and gpkg_path.stat().st_size > 0
        and parquet_path.is_file()
        and parquet_path.stat().st_size > 0
    ):
        return gpkg_path, parquet_path

    rng = random.Random(42)
    origin_x = 1120000.0
    origin_y = 1680000.0
    cell_size = 200.0
    grid_cols = 12

    all_factors = [
        factor
        for factors in SPATIAL_FACTOR_GROUPS_EN.values()
        for factor in factors
    ]
    rows_parquet: list[dict[str, Any]] = []
    geometries: list[Any] = []

    cell_index = 0
    for city, district, subregions in _DEMO_REGIONS:
        for subregion in subregions:
            base_bias = (
                3.6
                if subregion in _HIGH_EXPOSURE_SUBREGIONS
                else (2.9 if district == "Harbor District" else 2.2)
            )
            for _ in range(12):
                col = cell_index % grid_cols
                row = cell_index // grid_cols
                x0 = origin_x + col * cell_size
                y0 = origin_y + row * cell_size
                geometries.append(box(x0, y0, x0 + cell_size, y0 + cell_size))

                ftr_id = f"DEMO-{cell_index + 1:04d}"
                hazard = _clamp_grade(base_bias + rng.uniform(-1.1, 1.3))
                exposure = _clamp_grade(base_bias + rng.uniform(-1.2, 1.2))
                sensitivity = _clamp_grade(base_bias - 0.2 + rng.uniform(-1.0, 1.2))
                reduction = _clamp_grade(3.8 - (base_bias - 2.5) + rng.uniform(-1.0, 1.0))
                overall = _clamp_grade(
                    hazard * 0.35 + exposure * 0.30 + sensitivity * 0.25 + (6 - reduction) * 0.10
                )

                record: dict[str, Any] = {
                    "FTR_IDN": ftr_id,
                    "SD_NM": city,
                    "SGG_NM": district,
                    "ADM_NM": subregion,
                    "risk_index_grade": overall,
                    "hazard_index_grade": hazard,
                    "exposure_index_grade": exposure,
                    "sensitivity_index_grade": sensitivity,
                    "reduction_index_grade": reduction,
                }

                for factor in all_factors:
                    if factor == "sea_level_rise" and cell_index % 5 in {0, 1, 2}:
                        record[f"{factor}_grade"] = pd.NA
                        record[f"{factor}_raw"] = math.nan
                        continue

                    factor_grade = _clamp_grade(overall + rng.uniform(-1.1, 1.1))
                    record[f"{factor}_grade"] = factor_grade
                    low, high, digits = _RAW_RANGE_BY_FACTOR.get(factor, (500.0, 25000.0, 1))
                    ratio = (factor_grade - 1) / 4.0 + rng.uniform(-0.1, 0.1)
                    ratio = max(0.0, min(1.0, ratio))
                    raw_val = round(low + (high - low) * ratio, digits)
                    if digits == 0:
                        raw_val = float(int(round(raw_val)))
                    record[f"{factor}_raw"] = raw_val

                rows_parquet.append(record)
                cell_index += 1

    parquet_df = pd.DataFrame(rows_parquet)
    grade_columns = list(_COMPOSITE_GRADE_COLUMNS) + [f"{f}_grade" for f in all_factors]
    for col_name in grade_columns:
        parquet_df[col_name] = parquet_df[col_name].astype("Int64")
    parquet_df.to_parquet(parquet_path, index=False)

    gpkg_columns = ["FTR_IDN", "SD_NM", "SGG_NM", "ADM_NM", *grade_columns]
    gpkg_df = parquet_df[gpkg_columns].copy()
    for col_name in grade_columns:
        gpkg_df[col_name] = gpkg_df[col_name].map(
            lambda value: str(int(value)) if pd.notna(value) else None
        )
    gdf = gpd.GeoDataFrame(gpkg_df, geometry=geometries, crs="EPSG:5179")
    gdf.to_file(gpkg_path, layer=DEMO_LAYER, driver="GPKG")

    return gpkg_path, parquet_path


class DemoQueryEngine:
    """In-memory DuckDB query engine backed by synthetic Parquet grid data."""

    def __init__(self, parquet_path: Path | str):
        import duckdb

        self.parquet_path = Path(parquet_path).resolve()
        self.con = duckdb.connect(":memory:")
        escaped = self.parquet_path.as_posix().replace("'", "''")
        self.con.execute(f"CREATE TABLE grid AS SELECT * FROM read_parquet('{escaped}')")
        self._has_selection = False
        self._closed = False

    def register_selection(self, ftr_ids: list[str]) -> int:
        clean_ids = list(dict.fromkeys(str(item).strip() for item in ftr_ids if str(item).strip()))
        self.con.execute("DROP TABLE IF EXISTS _sel_ids")
        self.con.execute("CREATE TEMP TABLE _sel_ids (FTR_IDN VARCHAR)")
        if clean_ids:
            self.con.executemany(
                "INSERT INTO _sel_ids VALUES (?)",
                [(item,) for item in clean_ids],
            )
            self.con.execute(
                'CREATE OR REPLACE TEMP TABLE selected_grid AS '
                'SELECT g.* FROM grid g '
                'INNER JOIN _sel_ids s ON CAST(g."FTR_IDN" AS VARCHAR) = s.FTR_IDN'
            )
        else:
            self.con.execute(
                "CREATE OR REPLACE TEMP TABLE selected_grid AS SELECT * FROM grid WHERE 1 = 0"
            )
        self.con.execute("DROP TABLE IF EXISTS _sel_ids")
        self._has_selection = True
        return len(clean_ids)

    def validate(self, sql: str) -> str:
        cleaned = str(sql).strip().rstrip(";").strip()
        if not cleaned:
            raise ValueError("Empty SQL query.")
        upper = cleaned.lstrip().upper()
        if not (upper.startswith("SELECT") or upper.startswith("WITH")):
            raise ValueError("Only read-only SELECT/WITH queries are allowed.")
        if _DISALLOWED_SQL_RE.search(cleaned):
            raise ValueError("Disallowed SQL keyword in read-only query.")
        return cleaned

    def run(self, sql: str, limit: int = 200) -> tuple[list[str], list[tuple]]:
        cleaned = self.validate(sql)
        cursor = self.con.execute(cleaned)
        columns = [desc[0] for desc in (cursor.description or [])]
        if limit and limit > 0:
            rows = cursor.fetchmany(limit)
        else:
            rows = cursor.fetchall()
        return columns, [tuple(row) for row in rows]

    def schema_doc(self) -> str:
        base = (
            'Table "grid": synthetic 200m coastal hazard assessment cells '
            '(FTR_IDN, SD_NM, SGG_NM, ADM_NM, *_grade, *_raw).'
        )
        if self._has_selection:
            return base + ' Temp table "selected_grid": currently selected spatial subset.'
        return base

    def close(self) -> None:
        if not self._closed:
            self._closed = True
            self.con.close()


def _extract_user_question(prompt: str) -> str:
    en_marker = "\nQuestion: "
    ko_marker = "\n질문: "
    en_idx = prompt.rfind(en_marker)
    ko_idx = prompt.rfind(ko_marker)
    if en_idx >= 0 or ko_idx >= 0:
        if en_idx >= ko_idx:
            return prompt[en_idx + len(en_marker) :].strip()
        return prompt[ko_idx + len(ko_marker) :].strip()
    if "Data explanation guidelines:" in prompt or "데이터 설명 원칙:" in prompt:
        return prompt.rsplit("\n\n", 1)[-1].strip()
    return prompt.strip()


def _detect_demo_region(prompt: str) -> tuple[str, str | None]:
    user_question = _extract_user_question(prompt)
    for text in (user_question, prompt):
        lowered = text.lower()
        if "harbor district" in lowered or "harbor" in lowered:
            return "Bayview", "Harbor District"
        if "lighthouse district" in lowered or "lighthouse" in lowered:
            return "Bayview", "Lighthouse District"
        if "bayview" in lowered:
            return "Bayview", None
    return "Bayview", None


def _region_where(city: str, district: str | None) -> str:
    safe_city = city.replace("'", "''")
    clauses = [f'"SD_NM" = \'{safe_city}\'']
    if district:
        safe_district = district.replace("'", "''")
        clauses.append(f'"SGG_NM" = \'{safe_district}\'')
    return " AND ".join(clauses)


def _match_factor_query(question: str) -> tuple[str, str] | None:
    lowered = question.lower()
    for tokens, slug, unit in _FACTOR_KEYWORDS:
        if any(token in lowered for token in tokens):
            return slug, unit
    return None


def demo_ask(prompt: str, engine=None) -> dict[str, Any]:
    """Answer analytical questions offline using real DuckDB SQL on demo data."""
    if engine is None:
        raise ValueError("DemoQueryEngine instance is required.")

    user_question = _extract_user_question(prompt)
    question_lower = user_question.lower()
    city, district = _detect_demo_region(prompt)
    region_label = f"{city} {district}" if district else city
    where = _region_where(city, district)
    schema = engine.schema_doc() if hasattr(engine, "schema_doc") else ""
    has_selection = "selected_grid" in schema

    if has_selection:
        sel_sql = (
            'SELECT COUNT(*) AS selected_count, '
            'ROUND(AVG(TRY_CAST("risk_index_grade" AS DOUBLE)), 2) AS avg_grade, '
            'COUNT(*) FILTER (WHERE TRY_CAST("risk_index_grade" AS INTEGER) IN (4, 5)) AS high_risk_count, '
            'ROUND(COUNT(*) FILTER (WHERE TRY_CAST("risk_index_grade" AS INTEGER) IN (4, 5)) '
            '* 100.0 / NULLIF(COUNT(*), 0), 1) AS high_risk_pct '
            'FROM selected_grid'
        )
        base_sql = (
            f'SELECT \'{region_label}\' AS region, '
            'COUNT(*) AS region_count, '
            'ROUND(AVG(TRY_CAST("risk_index_grade" AS DOUBLE)), 2) AS avg_grade, '
            'COUNT(*) FILTER (WHERE TRY_CAST("risk_index_grade" AS INTEGER) IN (4, 5)) AS high_risk_count, '
            'ROUND(COUNT(*) FILTER (WHERE TRY_CAST("risk_index_grade" AS INTEGER) IN (4, 5)) '
            '* 100.0 / NULLIF(COUNT(*), 0), 1) AS high_risk_pct '
            f'FROM grid WHERE {where}'
        )
        sel_cols, sel_rows = engine.run(sel_sql, limit=20)
        base_cols, base_rows = engine.run(base_sql, limit=20)
        sel_count, sel_avg, sel_high, sel_pct = sel_rows[0] if sel_rows else (0, None, 0, 0.0)
        _, base_count, base_avg, base_high, base_pct = (
            base_rows[0] if base_rows else (region_label, 0, None, 0, 0.0)
        )
        answer = (
            f"Across the {int(sel_count)} selected grid cells, the mean overall risk grade is "
            f"{sel_avg}, with {int(sel_high)} high-risk (Grade 4–5) cells ({sel_pct}%). "
            f"By comparison, across all {int(base_count)} cells in {region_label}, "
            f"the mean grade is {base_avg}, with {int(base_high)} high-risk cells ({base_pct}%)."
        )
        return {
            "answer": answer,
            "queries": [sel_sql, base_sql],
            "results": [
                {"columns": list(sel_cols), "rows": [list(r) for r in sel_rows]},
                {"columns": list(base_cols), "rows": [list(r) for r in base_rows]},
            ],
            "grounded": True,
        }

    if any(
        token in question_lower
        for token in ("sea level", "sea_level_rise", "unassessed", "missing", "null", "해수면", "미평가", "결측")
    ):
        sql = (
            'SELECT "ADM_NM" AS region, '
            'COUNT(*) AS grid_count, '
            'COUNT("sea_level_rise_grade") AS assessed_count, '
            'COUNT(*) - COUNT("sea_level_rise_grade") AS missing_count, '
            'ROUND(AVG("sea_level_rise_raw"), 2) AS avg_sea_level_rise_mm_yr '
            f'FROM grid WHERE {where} '
            'GROUP BY "ADM_NM" ORDER BY missing_count DESC, "ADM_NM"'
        )
        cols, rows = engine.run(sql, limit=50)
        total_grids = sum(int(r[1]) for r in rows)
        total_missing = sum(int(r[3]) for r in rows)
        missing_pct = round(total_missing * 100.0 / max(total_grids, 1), 1)
        answer = (
            f"Across {total_grids} grid cells in {region_label}, "
            f"{total_missing} cells ({missing_pct}%) are unassessed (NULL) for Sea Level Rise."
        )
        return {
            "answer": answer,
            "queries": [sql],
            "results": [{"columns": list(cols), "rows": [list(r) for r in rows]}],
            "grounded": True,
        }

    is_ranking = any(
        token in question_lower
        for token in ("compare", "rank", "ranking", "high-risk", "high risk", "highest", "neighborhood", "district", "비교", "순위")
    )
    matched_factor = _match_factor_query(user_question)
    if matched_factor and not is_ranking:
        slug, unit = matched_factor
        label = SPATIAL_FACTOR_LABELS_EN.get(slug, slug)
        sql = (
            'SELECT "ADM_NM" AS region, '
            'COUNT(*) AS grid_count, '
            f'ROUND(AVG("{slug}_raw"), 2) AS mean_value, '
            f'ROUND(MAX("{slug}_raw"), 2) AS max_value, '
            f'COUNT(*) FILTER (WHERE TRY_CAST("{slug}_grade" AS INTEGER) IN (4, 5)) AS high_grade_count '
            f'FROM grid WHERE {where} '
            'GROUP BY "ADM_NM" ORDER BY mean_value DESC, "ADM_NM"'
        )
        cols, rows = engine.run(sql, limit=50)
        if rows:
            top = rows[0]
            overall_mean = round(
                sum(float(r[2]) for r in rows if r[2] is not None) / max(len([r for r in rows if r[2] is not None]), 1),
                2,
            )
            answer = (
                f"In {region_label}, {label} averages {overall_mean} {unit} across subregions; "
                f"{top[0]} records the highest mean at {top[2]} {unit} "
                f"(max {top[3]} {unit}, {int(top[4])}/{int(top[1])} cells at Grade 4–5)."
            )
        else:
            answer = f"No grid cells match {region_label}."
        return {
            "answer": answer,
            "queries": [sql],
            "results": [{"columns": list(cols), "rows": [list(r) for r in rows]}],
            "grounded": True,
        }

    if any(token in question_lower for token in ("factor", "driver", "exposure", "hazard", "sensitivity")):
        sql = (
            'SELECT "ADM_NM" AS region, '
            'COUNT(*) AS grid_count, '
            'ROUND(AVG("wind_raw"), 2) AS mean_wind_m_s, '
            'ROUND(AVG("population_raw"), 0) AS mean_population, '
            'ROUND(AVG("elderly_population_raw"), 0) AS mean_elderly, '
            'ROUND(AVG("flood_area_raw"), 1) AS mean_flood_area_m2, '
            'COUNT(*) FILTER (WHERE TRY_CAST("risk_index_grade" AS INTEGER) IN (4, 5)) AS high_risk_count '
            f'FROM grid WHERE {where} '
            'GROUP BY "ADM_NM" ORDER BY high_risk_count DESC, "ADM_NM"'
        )
        cols, rows = engine.run(sql, limit=50)
        if rows:
            top = rows[0]
            answer = (
                f"In {region_label}, {top[0]} shows the strongest risk drivers with {int(top[6])} "
                f"Grade 4–5 cells out of {int(top[1])}, averaging {top[2]} m/s Strong Wind, "
                f"{int(top[3])} Population, and {int(top[4])} Elderly Population."
            )
        else:
            answer = f"No grid cells match {region_label}."
        return {
            "answer": answer,
            "queries": [sql],
            "results": [{"columns": list(cols), "rows": [list(r) for r in rows]}],
            "grounded": True,
        }

    sql = (
        'SELECT "ADM_NM" AS region, '
        'COUNT(*) AS grid_count, '
        'ROUND(AVG(TRY_CAST("risk_index_grade" AS DOUBLE)), 2) AS avg_grade, '
        'COUNT(*) FILTER (WHERE TRY_CAST("risk_index_grade" AS INTEGER) IN (4, 5)) AS high_risk_count, '
        'ROUND(COUNT(*) FILTER (WHERE TRY_CAST("risk_index_grade" AS INTEGER) IN (4, 5)) '
        '* 100.0 / NULLIF(COUNT(*), 0), 1) AS high_risk_pct '
        f'FROM grid WHERE {where} '
        'GROUP BY "ADM_NM" ORDER BY high_risk_pct DESC, "ADM_NM"'
    )
    cols, rows = engine.run(sql, limit=50)
    if rows:
        top = rows[0]
        answer = (
            f"In {region_label}, {top[0]} has the highest high-risk (Grade 4–5) share at "
            f"{top[4]}% ({int(top[3])}/{int(top[1])} cells, mean grade {top[2]})."
        )
    else:
        answer = f"No grid cells match {region_label}."
    return {
        "answer": answer,
        "queries": [sql],
        "results": [{"columns": list(cols), "rows": [list(r) for r in rows]}],
        "grounded": True,
    }


class DemoReportGraph:
    """7-stage offline report graph compatible with ReportManager.run()."""

    def __init__(self, parquet_path: Path | str, gpkg_path: Path | str):
        self.parquet_path = Path(parquet_path).resolve()
        self.gpkg_path = Path(gpkg_path).resolve()

    def stream(self, initial_state: dict[str, Any], stream_mode: str = "updates"):
        del stream_mode
        region = str(initial_state.get("region") or "Bayview").strip()
        parts = region.split()
        city = parts[0] if parts else "Bayview"
        district = " ".join(parts[1:]) if len(parts) > 1 else None
        where = _region_where(city, district)
        region_label = f"{city} {district}" if district else city

        figure_dir = Path(initial_state["figure_dir"])
        report_dir = Path(initial_state["report_dir"])
        figure_dir.mkdir(parents=True, exist_ok=True)
        report_dir.mkdir(parents=True, exist_ok=True)

        yield {"ingest": {"region_label": region_label, "errors": []}}

        engine = DemoQueryEngine(self.parquet_path)
        try:
            overview_sql = (
                "SELECT COUNT(*) AS total_count, "
                'COUNT(*) FILTER (WHERE "risk_index_grade" IS NULL) AS missing_risk_grade '
                f"FROM grid WHERE {where}"
            )
            _, overview_rows = engine.run(overview_sql, limit=10)
            total_count = int(overview_rows[0][0]) if overview_rows else 0
            missing_risk_grade = int(overview_rows[0][1]) if overview_rows else 0

            risk_sql = (
                'SELECT CAST("risk_index_grade" AS VARCHAR) AS grade, '
                "COUNT(*) AS grade_count, "
                f"ROUND(COUNT(*) * 100.0 / NULLIF({max(total_count, 1)}, 0), 1) AS pct "
                f'FROM grid WHERE {where} AND "risk_index_grade" IS NOT NULL '
                'GROUP BY "risk_index_grade" ORDER BY grade'
            )
            _, risk_rows = engine.run(risk_sql, limit=20)
            risk_dist = {
                str(grade): {"count": int(cnt), "pct": float(pct)}
                for grade, cnt, pct in risk_rows
            }

            comp_sql = (
                "SELECT 'Hazard' AS composite, "
                'CAST("hazard_index_grade" AS VARCHAR) AS grade, '
                "COUNT(*) AS grade_count, "
                f"ROUND(COUNT(*) * 100.0 / NULLIF({max(total_count, 1)}, 0), 1) AS pct "
                f'FROM grid WHERE {where} AND "hazard_index_grade" IS NOT NULL '
                'GROUP BY "hazard_index_grade" ORDER BY grade'
            )
            _, comp_rows = engine.run(comp_sql, limit=20)
            hazard_dist = {
                str(grade): {"count": int(cnt), "pct": float(pct)}
                for _, grade, cnt, pct in comp_rows
            }

            rank_sql = (
                'SELECT "ADM_NM" AS region_name, '
                "COUNT(*) AS grid_count, "
                'COUNT(*) FILTER (WHERE TRY_CAST("risk_index_grade" AS INTEGER) IN (4, 5)) AS high_count, '
                'ROUND(COUNT(*) FILTER (WHERE TRY_CAST("risk_index_grade" AS INTEGER) IN (4, 5)) '
                "* 100.0 / NULLIF(COUNT(*), 0), 1) AS high_pct "
                f"FROM grid WHERE {where} "
                'GROUP BY "ADM_NM" ORDER BY high_pct DESC, region_name'
            )
            _, rank_rows = engine.run(rank_sql, limit=50)
            rank_list = [
                {
                    "region_name": str(name),
                    "grid_count": int(g_cnt),
                    "high_count": int(h_cnt),
                    "high_pct": float(h_pct),
                }
                for name, g_cnt, h_cnt, h_pct in rank_rows
            ]

            queries_trace = [
                {"sql": sql, "status": "ok", "row_count": count}
                for sql, count in (
                    (overview_sql, len(overview_rows)),
                    (risk_sql, len(risk_rows)),
                    (comp_sql, len(comp_rows)),
                    (rank_sql, len(rank_rows)),
                )
            ]
        finally:
            engine.close()

        stats = {
            "Data Overview": {
                "Total Grid Cells": total_count,
                "Unassessed Risk Grade": missing_risk_grade,
            },
            "Risk Grade Distribution": risk_dist,
            "Composite Grade Distribution": {"Hazard": hazard_dist},
            "Subregion Ranking": rank_list,
        }
        yield {
            "analyze": {
                "stats": stats,
                "analysis_trace": {"queries": queries_trace},
            }
        }

        fig_path = _render_demo_map(self.gpkg_path, region, figure_dir / "risk_map.png")
        yield {
            "visualize": {
                "figures": {
                    "risk_map": str(fig_path),
                }
            }
        }

        high_4 = risk_dist.get("4", {"count": 0, "pct": 0.0})
        high_5 = risk_dist.get("5", {"count": 0, "pct": 0.0})
        hazard_5 = hazard_dist.get("5", {"count": 0, "pct": 0.0})
        top_sub = rank_list[0] if rank_list else {
            "region_name": region_label,
            "grid_count": 0,
            "high_count": 0,
            "high_pct": 0.0,
        }
        narratives = {
            "overview": (
                f"In {region_label}, there are {total_count} grid cells in total, "
                f"and {missing_risk_grade} cells lack an overall risk grade."
            ),
            "risk": (
                f"Grade 5 accounts for {high_5['count']} cells ({high_5['pct']}%), "
                f"and Grade 4 accounts for {high_4['count']} cells ({high_4['pct']}%)."
            ),
            "composite": (
                f"For the Hazard composite index, Grade 5 accounts for "
                f"{hazard_5['count']} cells ({hazard_5['pct']}%)."
            ),
            "ranking": (
                f"{top_sub['region_name']} has a high-risk share of {top_sub['high_pct']}% "
                f"across {top_sub['grid_count']} grid cells."
            ),
        }
        yield {
            "narrate": {
                "narratives": narratives,
                "narrative_source": "demo_synthetic",
                "narrate_attempts": 1,
            }
        }

        yield {
            "verify": {
                "verify_passed": True,
                "verify_trace": {"mode": "demo_synthetic", "checked": True},
            }
        }

        md_path = report_dir / "report.md"
        report_lines = [
            f"# {region_label} Coastal Hazard Risk Assessment Report (Demo)",
            "",
            "## 1. Data Overview",
            "",
            narratives["overview"],
            "",
            "## 2. Risk Index Grade Distribution",
            "",
            narratives["risk"],
            "",
            "## 3. Composite Index Distribution",
            "",
            narratives["composite"],
            "",
            "## 4. Subregion High-Risk Ranking",
            "",
            narratives["ranking"],
            "",
        ]
        md_path.write_text("\n".join(report_lines), encoding="utf-8")
        yield {"compose": {"report_md_path": str(md_path)}}
        yield {"convert": {"report_hwpx_path": None}}


def _render_demo_map(gpkg_path: Path, region: str, output_path: Path) -> Path:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import pyogrio

    parts = region.split()
    safe_city = (parts[0] if parts else "Bayview").replace("'", "''")
    where = f"SD_NM = '{safe_city}'"
    if len(parts) > 1:
        district = " ".join(parts[1:]).replace("'", "''")
        where += f" AND SGG_NM = '{district}'"
    frame = pyogrio.read_dataframe(gpkg_path, layer=DEMO_LAYER, where=where)
    fig, ax = plt.subplots(figsize=(6, 4))
    if not frame.empty:
        frame.plot(column="risk_index_grade", legend=True, ax=ax, edgecolor="#334155")
    ax.set_axis_off()
    ax.set_title("Coastal Hazard Risk Grade (Demo)")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=120, bbox_inches="tight")
    plt.close(fig)
    return output_path


def demo_revise_section(
    markdown: str,
    section_title: str,
    body: str,
    instruction: str,
    stats: dict[str, Any] | None = None,
    region: str | None = None,
) -> str:
    """Revise a single report section offline using only verified stats."""
    del markdown
    clean_body = re.sub(r"^#{1,6}\s+.*\n*", "", body.strip()).strip()
    stats = stats or {}
    lower_title = section_title.lower()
    lower_inst = instruction.lower()
    region_label = region or "Bayview"
    use_bullets = any(tok in lower_inst for tok in ("bullet", "list", "point", "summarize"))
    concise = any(tok in lower_inst for tok in ("concise", "short", "brief", "tight"))

    if "overview" in lower_title:
        overview = stats.get("Data Overview") or {}
        total = overview.get("Total Grid Cells", 0)
        missing = overview.get("Unassessed Risk Grade", 0)
        if use_bullets:
            return (
                f"- Total assessed grid cells in {region_label}: {total}\n"
                f"- Cells missing an overall risk grade: {missing}"
            )
        if concise:
            return f"{region_label} covers {total} grid cells, with {missing} unassessed cells."
        return (
            f"The {region_label} assessment covers {total} grid cells in total; "
            f"{missing} cells currently lack an overall risk grade."
        )

    if "composite" in lower_title:
        comp = (stats.get("Composite Grade Distribution") or {}).get("Hazard") or {}
        g5 = comp.get("5", {"count": 0, "pct": 0.0})
        g4 = comp.get("4", {"count": 0, "pct": 0.0})
        if use_bullets:
            return (
                f"- Hazard Grade 5: {g5['count']} cells ({g5['pct']}%)\n"
                f"- Hazard Grade 4: {g4['count']} cells ({g4['pct']}%)"
            )
        return (
            f"For the Hazard composite index in {region_label}, Grade 5 comprises "
            f"{g5['count']} cells ({g5['pct']}%) and Grade 4 comprises {g4['count']} cells ({g4['pct']}%)."
        )

    if "risk" in lower_title:
        dist = stats.get("Risk Grade Distribution") or {}
        g5 = dist.get("5", {"count": 0, "pct": 0.0})
        g4 = dist.get("4", {"count": 0, "pct": 0.0})
        if use_bullets:
            return (
                f"- Grade 5 cells: {g5['count']} ({g5['pct']}%)\n"
                f"- Grade 4 cells: {g4['count']} ({g4['pct']}%)"
            )
        if concise:
            return (
                f"High-risk cells in {region_label} include {g5['count']} Grade 5 ({g5['pct']}%) "
                f"and {g4['count']} Grade 4 ({g4['pct']}%) cells."
            )
        return (
            f"Within {region_label}, Grade 5 accounts for {g5['count']} cells ({g5['pct']}%) "
            f"and Grade 4 accounts for {g4['count']} cells ({g4['pct']}%)."
        )

    if "ranking" in lower_title or "subregion" in lower_title:
        ranking = stats.get("Subregion Ranking") or []
        if ranking:
            lines = [
                f"- {item['region_name']}: {item['high_pct']}% high-risk ({item['high_count']}/{item['grid_count']} cells)"
                for item in ranking[:3]
            ]
            if use_bullets or len(ranking) > 1 and not concise:
                return "\n".join(lines)
            top = ranking[0]
            return (
                f"{top['region_name']} leads {region_label} with a {top['high_pct']}% "
                f"high-risk share ({top['high_count']} of {top['grid_count']} cells)."
            )

    if use_bullets and clean_body:
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", clean_body) if s.strip()]
        return "\n".join(f"- {s}" for s in sentences)
    return clean_body or f"Updated {section_title} for {region_label}."


class DemoMcpAnalysisService:
    """Offline matplotlib-backed replacement for McpAnalysisService in demo mode."""

    def __init__(self, output_root: Path | str | None = None, locale: str = "en"):
        web_root = Path(__file__).resolve().parents[2]
        self.output_root = Path(output_root or web_root / "outputs" / "mcp").resolve()
        self.locale = locale

    def readiness_checks(self) -> dict[str, bool]:
        try:
            self.output_root.mkdir(parents=True, exist_ok=True)
            output_ready = self.output_root.is_dir() and os.access(self.output_root, os.W_OK)
        except OSError:
            output_ready = False
        return {
            "mcp_output_root": output_ready,
            "mcp_runtime": True,
        }

    @staticmethod
    def _aggregate_series(series, agg: str):
        import pandas as pd

        if agg == "sum":
            return series.sum()
        if agg == "count":
            return series.count()
        if agg == "min":
            return series.min()
        if agg == "max":
            return series.max()
        if agg == "median":
            return series.median()
        return series.mean() if pd.api.types.is_numeric_dtype(series) else series.count()

    @staticmethod
    def _render_custom_chart(
        df,
        chart_spec: dict[str, Any],
        output_path: Path,
        title: str,
    ) -> list[str]:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        import numpy as np
        import pandas as pd

        chart = chart_spec["chart"]
        x_col = chart_spec.get("x_column")
        y_col = chart_spec.get("y_column")
        group_col = chart_spec.get("group_column")
        stack_col = chart_spec.get("stack_column")
        agg = chart_spec.get("aggregation", "mean")
        top_n = int(chart_spec.get("top_n", 20) or 20)
        bins = int(chart_spec.get("bins", 10) or 10)
        normalize = bool(chart_spec.get("normalize", False))
        x_label = chart_spec.get("x_label") or x_col or ""
        y_label = chart_spec.get("y_label") or y_col or ""

        fig, ax = plt.subplots(figsize=(7.5, 4.6), dpi=130)
        used_cols: list[str] = []

        if chart == "bar":
            used_cols = [c for c in (x_col, y_col) if c]
            if y_col and y_col in df:
                work = df[[x_col, y_col]].copy()
                work[y_col] = pd.to_numeric(work[y_col], errors="coerce")
                work = work.dropna(subset=[x_col, y_col])
                if not work.empty:
                    grouped = getattr(work.groupby(x_col, sort=False)[y_col], agg if agg in {"mean", "sum", "count", "min", "max", "median"} else "mean")()
                    grouped = grouped.head(top_n)
                    grouped.plot(kind="bar", ax=ax, color="#2563eb", edgecolor="#1e40af")
                ax.set_ylabel(y_label or f"{y_col} ({agg})")
            else:
                counts = df[x_col].dropna().astype(str).value_counts().head(top_n)
                if not counts.empty:
                    counts.plot(kind="bar", ax=ax, color="#2563eb", edgecolor="#1e40af")
                ax.set_ylabel(y_label or "Count")
            ax.set_xlabel(x_label)
            ax.tick_params(axis="x", rotation=25)

        elif chart == "stacked_bar":
            used_cols = [c for c in (x_col, stack_col, y_col) if c]
            if y_col and y_col in df:
                work = df[[x_col, stack_col, y_col]].copy()
                work[y_col] = pd.to_numeric(work[y_col], errors="coerce")
                table = work.pivot_table(
                    index=x_col,
                    columns=stack_col,
                    values=y_col,
                    aggfunc=agg,
                    fill_value=0,
                )
            else:
                table = pd.crosstab(df[x_col], df[stack_col])
            if normalize and not table.empty:
                row_sums = table.sum(axis=1).replace(0, np.nan)
                table = table.div(row_sums, axis=0).fillna(0) * 100.0
            table = table.head(top_n)
            if not table.empty:
                table.plot(kind="bar", stacked=True, ax=ax, colormap="RdYlGn_r")
            ax.set_xlabel(x_label)
            ax.set_ylabel(y_label or ("Share (%)" if normalize else "Count"))
            ax.tick_params(axis="x", rotation=25)

        elif chart in {"line", "area"}:
            used_cols = [c for c in (x_col, y_col, group_col) if c]
            work = df.copy()
            work[y_col] = pd.to_numeric(work[y_col], errors="coerce")
            work = work.dropna(subset=[x_col, y_col])
            if group_col and group_col in work:
                for name, sub in work.groupby(group_col):
                    series = sub.groupby(x_col, sort=False)[y_col].mean().head(top_n)
                    if chart == "area":
                        ax.fill_between(range(len(series)), series.values, alpha=0.35, label=str(name))
                    ax.plot(range(len(series)), series.values, marker="o", label=str(name))
                if not work.empty:
                    ax.legend(frameon=True, fontsize=8)
            else:
                series = work.groupby(x_col, sort=False)[y_col].mean().head(top_n)
                xs = list(range(len(series)))
                if chart == "area" and xs:
                    ax.fill_between(xs, series.values, alpha=0.35, color="#3b82f6")
                if xs:
                    ax.plot(xs, series.values, marker="o", color="#1d4ed8")
                    ax.set_xticks(xs)
                    ax.set_xticklabels([str(v) for v in series.index], rotation=25, ha="right")
            ax.set_xlabel(x_label)
            ax.set_ylabel(y_label)

        elif chart == "scatter":
            used_cols = [c for c in (x_col, y_col, group_col) if c]
            work = df.copy()
            work[x_col] = pd.to_numeric(work[x_col], errors="coerce")
            work[y_col] = pd.to_numeric(work[y_col], errors="coerce")
            work = work.dropna(subset=[x_col, y_col])
            if group_col and group_col in work:
                for name, sub in work.groupby(group_col):
                    ax.scatter(sub[x_col], sub[y_col], alpha=0.75, label=str(name))
                if not work.empty:
                    ax.legend(frameon=True, fontsize=8)
            else:
                ax.scatter(work[x_col], work[y_col], alpha=0.75, color="#2563eb")
            ax.set_xlabel(x_label)
            ax.set_ylabel(y_label)

        elif chart == "histogram":
            used_cols = [x_col]
            vals = pd.to_numeric(df[x_col], errors="coerce").dropna()
            if not vals.empty:
                actual_bins = min(bins, max(1, vals.nunique()))
                ax.hist(vals, bins=actual_bins, color="#2563eb", edgecolor="#ffffff", alpha=0.88)
            ax.set_xlabel(x_label)
            ax.set_ylabel(y_label or "Frequency")

        elif chart in {"boxplot", "violin"}:
            used_cols = [c for c in (x_col, y_col) if c]
            work = df.copy()
            work[y_col] = pd.to_numeric(work[y_col], errors="coerce")
            work = work.dropna(subset=[y_col])
            groups: list[np.ndarray] = []
            labels: list[str] = []
            if x_col and x_col in work:
                for name, sub in list(work.groupby(x_col, sort=False))[:top_n]:
                    arr = sub[y_col].to_numpy(dtype=float)
                    if len(arr):
                        groups.append(arr)
                        labels.append(str(name))
            elif not work.empty:
                groups.append(work[y_col].to_numpy(dtype=float))
                labels.append(y_col)
            if groups:
                if chart == "violin" and all(len(g) >= 2 and np.ptp(g) > 0 for g in groups):
                    ax.violinplot(groups, showmeans=True, showmedians=True)
                else:
                    ax.boxplot(groups, patch_artist=True)
                ax.set_xticks(range(1, len(labels) + 1))
                ax.set_xticklabels(labels, rotation=20, ha="right")
            ax.set_xlabel(x_label)
            ax.set_ylabel(y_label)

        elif chart == "correlation_heatmap":
            cols = [c for c in (chart_spec.get("columns") or []) if c in df]
            used_cols = list(cols)
            num_df = df[cols].apply(pd.to_numeric, errors="coerce")
            corr = num_df.corr().fillna(0.0)
            im = ax.imshow(corr.values, cmap="coolwarm", vmin=-1, vmax=1)
            fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
            ax.set_xticks(range(len(cols)))
            ax.set_yticks(range(len(cols)))
            ax.set_xticklabels(cols, rotation=30, ha="right", fontsize=8)
            ax.set_yticklabels(cols, fontsize=8)
            for i in range(len(cols)):
                for j in range(len(cols)):
                    ax.text(j, i, f"{corr.values[i, j]:.2f}", ha="center", va="center", fontsize=8)

        elif chart == "pivot_heatmap":
            used_cols = [c for c in (x_col, group_col, y_col) if c]
            work = df[[x_col, group_col, y_col]].copy()
            work[y_col] = pd.to_numeric(work[y_col], errors="coerce")
            table = work.pivot_table(
                index=group_col,
                columns=x_col,
                values=y_col,
                aggfunc=agg,
                fill_value=0.0,
            ).iloc[:top_n, :top_n]
            if not table.empty:
                im = ax.imshow(table.values, cmap="YlOrRd", aspect="auto")
                fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
                ax.set_xticks(range(len(table.columns)))
                ax.set_yticks(range(len(table.index)))
                ax.set_xticklabels([str(c) for c in table.columns], rotation=25, ha="right", fontsize=8)
                ax.set_yticklabels([str(r) for r in table.index], fontsize=8)
            ax.set_xlabel(x_label)
            ax.set_ylabel(y_label or group_col)

        ax.set_title(title, fontsize=12, fontweight="bold", pad=10)
        ax.grid(axis="y", linestyle="--", alpha=0.35)
        fig.tight_layout()
        fig.savefig(output_path, dpi=130, bbox_inches="tight")
        plt.close(fig)
        return used_cols

    def analyze(
        self,
        question: str,
        columns: list[str],
        rows: list[list[Any]],
        chart_spec: dict[str, Any] | None = None,
        owner_id: str | None = None,
    ) -> dict:
        import pandas as pd

        if not columns or not rows:
            raise ValueError("MCP analysis requires at least one column and one row.")
        if any(len(row) != len(columns) for row in rows):
            raise ValueError("MCP analysis row lengths do not match columns.")
        if chart_spec is not None:
            chart_spec = _validate_chart_spec(chart_spec, columns)
        if owner_id and not SAFE_OWNER_ID.fullmatch(owner_id):
            raise ValueError("Invalid MCP owner identifier.")

        analysis_id = uuid.uuid4().hex
        owner_root = self.output_root / owner_id if owner_id else self.output_root
        run_dir = (owner_root / analysis_id).resolve()
        try:
            run_dir.mkdir(parents=True, exist_ok=False)
        except OSError as error:
            raise RuntimeError("Could not create MCP analysis output directory.") from error

        csv_path = run_dir / "duckdb_result.csv"
        _write_csv(csv_path, columns, rows)

        chart_columns, chart_rows = (
            (columns, rows)
            if chart_spec is not None
            else _chart_input(columns, rows)
        )
        if chart_columns != columns or chart_rows != rows:
            _write_csv(run_dir / "chart_input.csv", chart_columns, chart_rows)

        df = pd.DataFrame(chart_rows, columns=chart_columns)
        raw_charts: list[dict[str, Any]] = []

        if chart_spec is not None:
            filename = f"{chart_spec['chart']}_chart.png"
            out_path = run_dir / filename
            used_cols = self._render_custom_chart(df, chart_spec, out_path, question)
            raw_charts.append({
                "chart": chart_spec["chart"],
                "columns": used_cols or list(chart_columns),
                "reason": f"Rendered custom {chart_spec['chart']} chart in offline demo mode.",
                "output_path": out_path,
            })
        else:
            numeric_cols = [
                col
                for col in chart_columns
                if any(
                    isinstance(row[chart_columns.index(col)], (int, float))
                    and not isinstance(row[chart_columns.index(col)], bool)
                    for row in chart_rows
                )
            ]
            cat_cols = [col for col in chart_columns if col not in numeric_cols]
            if cat_cols and numeric_cols:
                bar_col = numeric_cols[0]
                bar_path = run_dir / "bar_comparison.png"
                self._render_custom_chart(
                    df,
                    {
                        "chart": "bar",
                        "x_column": cat_cols[0],
                        "y_column": bar_col,
                        "aggregation": "mean",
                    },
                    bar_path,
                    question,
                )
                raw_charts.append({
                    "chart": "bar",
                    "columns": [cat_cols[0], bar_col],
                    "reason": f"Compares mean {bar_col} across {cat_cols[0]}.",
                    "output_path": bar_path,
                })
            if numeric_cols:
                hist_col = next(
                    (c for c in numeric_cols if "grade" not in c.lower()),
                    numeric_cols[0],
                )
                hist_path = run_dir / "distribution_histogram.png"
                self._render_custom_chart(
                    df,
                    {"chart": "histogram", "x_column": hist_col, "bins": 10},
                    hist_path,
                    f"{hist_col} Distribution",
                )
                raw_charts.append({
                    "chart": "histogram",
                    "columns": [hist_col],
                    "reason": f"Shows the distribution of {hist_col}.",
                    "output_path": hist_path,
                })
            if len(numeric_cols) >= 2:
                corr_cols = numeric_cols[:6]
                corr_path = run_dir / "correlation_heatmap.png"
                self._render_custom_chart(
                    df,
                    {"chart": "correlation_heatmap", "columns": corr_cols},
                    corr_path,
                    "Correlation Across Numeric Indicators",
                )
                raw_charts.append({
                    "chart": "correlation_heatmap",
                    "columns": corr_cols,
                    "reason": "Summarizes pairwise correlations across numeric indicators.",
                    "output_path": corr_path,
                })
            if not raw_charts:
                target_col = chart_columns[0]
                fallback_path = run_dir / "bar_counts.png"
                self._render_custom_chart(
                    df,
                    {"chart": "bar", "x_column": target_col},
                    fallback_path,
                    question,
                )
                raw_charts.append({
                    "chart": "bar",
                    "columns": [target_col],
                    "reason": f"Summarizes category counts for {target_col}.",
                    "output_path": fallback_path,
                })

        charts: list[dict[str, Any]] = []
        for raw_chart in raw_charts:
            output_path = Path(raw_chart["output_path"]).resolve()
            chart = {
                "chart": raw_chart["chart"],
                "columns": raw_chart["columns"],
                "reason": raw_chart["reason"],
                "chart_url": f"/api/mcp/analyses/{analysis_id}/assets/{output_path.name}",
                "asset_name": output_path.name,
            }
            chart.update(
                _chart_analysis(chart, chart_columns, chart_rows, locale=self.locale)
            )
            charts.append(chart)

        first = charts[0]
        payload: dict[str, Any] = {
            "analysis_id": analysis_id,
            "charts": charts,
            "tool_calls": [f"demo_plot_{item['chart']}" for item in charts],
            "tools_available": len(CHART_TYPES),
        }
        for key in (
            "chart",
            "columns",
            "reason",
            "chart_url",
            "asset_name",
            "analysis",
            "grounded",
            "evidence",
        ):
            payload[key] = first.get(key)
        return payload

    def asset(
        self,
        analysis_id: str,
        name: str,
        owner_id: str | None = None,
    ) -> Path | None:
        if not analysis_id.isalnum() or Path(name).name != name:
            return None
        if owner_id and not SAFE_OWNER_ID.fullmatch(owner_id):
            return None
        owner_root = self.output_root / owner_id if owner_id else self.output_root
        run_dir = (owner_root / analysis_id).resolve()
        candidate = (run_dir / name).resolve()
        if run_dir not in candidate.parents or not candidate.is_file():
            return None
        return candidate


def build_demo_services(
    artifact_root: Path,
    auto_start: bool = True,
    locale: str = "en",
) -> dict[str, Any]:
    """Build wired demo services backed by synthetic GeoPackage + Parquet assets."""
    artifact_root = Path(artifact_root).resolve()
    artifact_root.mkdir(parents=True, exist_ok=True)
    gpkg_path, parquet_path = ensure_demo_assets(artifact_root / "demo_data", locale=locale)

    def engine_factory() -> DemoQueryEngine:
        return DemoQueryEngine(parquet_path)

    spatial_root = artifact_root / "spatial_maps"
    mcp_root = artifact_root / "mcp"
    return {
        "query_service": QueryService(
            engine_factory=engine_factory,
            ask_fn=demo_ask,
            locale=locale,
        ),
        "spatial_service": SpatialService(
            gpkg_path=gpkg_path,
            layer=DEMO_LAYER,
            parquet_path=parquet_path,
            export_root=spatial_root,
            annotation_root=artifact_root / "annotations",
            engine_factory=engine_factory,
            locale=locale,
        ),
        "report_manager": ReportManager(
            graph_factory=lambda: DemoReportGraph(parquet_path=parquet_path, gpkg_path=gpkg_path),
            output_root=artifact_root / "jobs",
            spatial_export_root=spatial_root,
            mcp_output_root=mcp_root,
            revision_fn=demo_revise_section,
            query_engine_factory=engine_factory,
            auto_start=auto_start,
            locale=locale,
        ),
        "mcp_service": DemoMcpAnalysisService(
            output_root=mcp_root,
            locale=locale,
        ),
    }
