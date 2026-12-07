"""Deterministic synthetic data demo mode for local coastal-hazard-agent runs."""

from __future__ import annotations

import math
import random
import re
from pathlib import Path
from typing import Any

from .services import (
    SPATIAL_FACTOR_GROUPS,
    QueryService,
    ReportManager,
    SpatialService,
)

DEMO_LAYER = "grid"

_COMPOSITE_GRADE_COLUMNS = (
    "위험성지수_등급",
    "위해성지수_등급",
    "노출성지수_등급",
    "취약성지수(가중)_등급",
    "취약성지수(저감)_등급",
)

_DEMO_REGIONS = (
    ("가상광역시", "해안구", ("해안1동", "해안2동", "항구동", "방파제동")),
    ("가상광역시", "등대구", ("등대동", "백사장동")),
)

_HIGH_EXPOSURE_DONGS = {"항구동", "방파제동"}

_RAW_RANGE_BY_FACTOR: dict[str, tuple[float, float, int]] = {
    "강풍": (14.0, 29.0, 1),
    "강우": (28.0, 96.0, 1),
    "해일": (0.4, 2.8, 2),
    "파랑": (1.1, 4.9, 2),
    "해수면 상승": (2.0, 6.2, 2),
    "인구": (120.0, 2400.0, 0),
    "고령인구": (25.0, 620.0, 0),
    "위험시설물": (1.0, 5.0, 0),
    "급경사지": (1.0, 5.0, 0),
    "침식지역": (1.0, 5.0, 0),
    "대피소": (0.2, 1.8, 2),
    "재난재해관리기금": (15000.0, 95000.0, 0),
    "공무원수": (12.0, 48.0, 1),
    "지역자율방재단": (4.0, 26.0, 1),
    "시민안전보험": (1000000.0, 10000000.0, 0),
}

_DISALLOWED_SQL_RE = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|ATTACH|DETACH|COPY|PRAGMA|REPLACE)\b",
    re.IGNORECASE,
)


def _clamp_grade(value: float) -> int:
    return max(1, min(5, int(round(value))))


def ensure_demo_assets(demo_root: Path) -> tuple[Path, Path]:
    """Generate deterministic 72-cell GeoPackage and Parquet assets if missing."""
    import geopandas as gpd
    import pandas as pd
    from shapely.geometry import box

    demo_root = Path(demo_root)
    demo_root.mkdir(parents=True, exist_ok=True)
    gpkg_path = demo_root / "demo_risk.gpkg"
    parquet_path = demo_root / "demo_grid.parquet"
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
        for factors in SPATIAL_FACTOR_GROUPS.values()
        for factor in factors
    ]
    rows_parquet: list[dict[str, Any]] = []
    geometries: list[Any] = []

    cell_index = 0
    for city, district, dongs in _DEMO_REGIONS:
        for dong in dongs:
            base_bias = 3.6 if dong in _HIGH_EXPOSURE_DONGS else (2.9 if district == "해안구" else 2.2)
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
                overall = _clamp_grade((hazard * 0.35 + exposure * 0.30 + sensitivity * 0.25 + (6 - reduction) * 0.10))

                record: dict[str, Any] = {
                    "FTR_IDN": ftr_id,
                    "SD_NM": city,
                    "SGG_NM": district,
                    "ADM_NM": dong,
                    "위험성지수_등급": overall,
                    "위해성지수_등급": hazard,
                    "노출성지수_등급": exposure,
                    "취약성지수(가중)_등급": sensitivity,
                    "취약성지수(저감)_등급": reduction,
                }

                for factor in all_factors:
                    if factor == "해수면 상승" and cell_index % 5 in {0, 1, 2}:
                        record[f"{factor}_등급"] = pd.NA
                        record[f"{factor}_원자료"] = math.nan
                        continue

                    factor_grade = _clamp_grade(overall + rng.uniform(-1.1, 1.1))
                    record[f"{factor}_등급"] = factor_grade
                    low, high, digits = _RAW_RANGE_BY_FACTOR.get(factor, (500.0, 25000.0, 1))
                    ratio = (factor_grade - 1) / 4.0 + rng.uniform(-0.1, 0.1)
                    ratio = max(0.0, min(1.0, ratio))
                    raw_val = round(low + (high - low) * ratio, digits)
                    if digits == 0:
                        raw_val = float(int(round(raw_val)))
                    record[f"{factor}_원자료"] = raw_val

                rows_parquet.append(record)
                cell_index += 1

    parquet_df = pd.DataFrame(rows_parquet)
    grade_columns = list(_COMPOSITE_GRADE_COLUMNS) + [f"{f}_등급" for f in all_factors]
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
            raise ValueError("빈 SQL 질의입니다.")
        upper = cleaned.lstrip().upper()
        if not (upper.startswith("SELECT") or upper.startswith("WITH")):
            raise ValueError("읽기 전용 SELECT/WITH 질의만 허용됩니다.")
        if _DISALLOWED_SQL_RE.search(cleaned):
            raise ValueError("읽기 전용 질의에 허용되지 않은 키워드가 포함되어 있습니다.")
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
        base = 'Table "grid": synthetic 200m coastal hazard assessment cells (FTR_IDN, SD_NM, SGG_NM, ADM_NM, *_등급, *_원자료).'
        if self._has_selection:
            return base + ' Temp table "selected_grid": currently selected spatial subset.'
        return base

    def close(self) -> None:
        if not self._closed:
            self._closed = True
            self.con.close()


def _extract_user_question(prompt: str) -> str:
    marker = "\n질문: "
    if marker in prompt:
        return prompt.rsplit(marker, 1)[-1].strip()
    if "데이터 설명 원칙:" in prompt:
        return prompt.rsplit("\n\n", 1)[-1].strip()
    return prompt


def _detect_demo_region(prompt: str) -> tuple[str, str | None]:
    user_question = _extract_user_question(prompt)
    for text in (user_question, prompt):
        if "해안구" in text:
            return "가상광역시", "해안구"
        if "등대구" in text:
            return "가상광역시", "등대구"
    return "가상광역시", None


def _region_where(city: str, district: str | None) -> str:
    clauses = [f'"SD_NM" = \'{city}\'']
    if district:
        clauses.append(f'"SGG_NM" = \'{district}\'')
    return " AND ".join(clauses)


def demo_ask(prompt: str, engine=None) -> dict[str, Any]:
    """Answer analytical questions offline using real DuckDB SQL on demo data."""
    if engine is None:
        raise ValueError("DemoQueryEngine 인스턴스가 필요합니다.")

    user_question = _extract_user_question(prompt)
    city, district = _detect_demo_region(prompt)
    region_label = f"{city} {district}" if district else city
    where = _region_where(city, district)
    schema = engine.schema_doc() if hasattr(engine, "schema_doc") else ""
    has_selection = "selected_grid" in schema

    if has_selection:
        sel_sql = (
            'SELECT COUNT(*) AS selected_count, '
            'ROUND(AVG(TRY_CAST("위험성지수_등급" AS DOUBLE)), 2) AS avg_grade, '
            'COUNT(*) FILTER (WHERE TRY_CAST("위험성지수_등급" AS INTEGER) IN (4, 5)) AS high_risk_count, '
            'ROUND(COUNT(*) FILTER (WHERE TRY_CAST("위험성지수_등급" AS INTEGER) IN (4, 5)) '
            '* 100.0 / NULLIF(COUNT(*), 0), 1) AS high_risk_pct '
            'FROM selected_grid'
        )
        base_sql = (
            f'SELECT \'{region_label}\' AS region, '
            'COUNT(*) AS region_count, '
            'ROUND(AVG(TRY_CAST("위험성지수_등급" AS DOUBLE)), 2) AS avg_grade, '
            'COUNT(*) FILTER (WHERE TRY_CAST("위험성지수_등급" AS INTEGER) IN (4, 5)) AS high_risk_count, '
            'ROUND(COUNT(*) FILTER (WHERE TRY_CAST("위험성지수_등급" AS INTEGER) IN (4, 5)) '
            '* 100.0 / NULLIF(COUNT(*), 0), 1) AS high_risk_pct '
            f'FROM grid WHERE {where}'
        )
        sel_cols, sel_rows = engine.run(sel_sql, limit=20)
        base_cols, base_rows = engine.run(base_sql, limit=20)
        sel_count, sel_avg, sel_high, sel_pct = sel_rows[0] if sel_rows else (0, None, 0, 0.0)
        _, base_count, base_avg, base_high, base_pct = base_rows[0] if base_rows else (region_label, 0, None, 0, 0.0)
        answer = (
            f"선택 영역 {int(sel_count)}개 격자의 평균 종합 위험등급은 {sel_avg}등급이며 "
            f"고위험(4·5등급)은 {int(sel_high)}개({sel_pct}%)입니다. "
            f"비교 기준인 {region_label} 전체 {int(base_count)}개 격자의 평균 등급은 {base_avg}등급, "
            f"고위험은 {int(base_high)}개({base_pct}%)입니다."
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

    if any(token in user_question for token in ("해수면", "미평가", "결측")):
        sql = (
            'SELECT "ADM_NM" AS region, '
            'COUNT(*) AS grid_count, '
            'COUNT("해수면 상승_등급") AS assessed_count, '
            'COUNT(*) - COUNT("해수면 상승_등급") AS missing_count, '
            'ROUND(AVG("해수면 상승_원자료"), 2) AS avg_sea_level_rise_mm_yr '
            f'FROM grid WHERE {where} '
            'GROUP BY "ADM_NM" ORDER BY missing_count DESC, "ADM_NM"'
        )
        cols, rows = engine.run(sql, limit=50)
        total_grids = sum(int(r[1]) for r in rows)
        total_missing = sum(int(r[3]) for r in rows)
        answer = (
            f"{region_label} 전체 {total_grids}개 격자 중 해수면 상승 요인은 "
            f"{total_missing}개 격자가 미평가(NULL) 상태입니다."
        )
        return {
            "answer": answer,
            "queries": [sql],
            "results": [{"columns": list(cols), "rows": [list(r) for r in rows]}],
            "grounded": True,
        }

    sql = (
        'SELECT "ADM_NM" AS region, '
        'COUNT(*) AS grid_count, '
        'ROUND(AVG(TRY_CAST("위험성지수_등급" AS DOUBLE)), 2) AS avg_grade, '
        'COUNT(*) FILTER (WHERE TRY_CAST("위험성지수_등급" AS INTEGER) IN (4, 5)) AS high_risk_count, '
        'ROUND(COUNT(*) FILTER (WHERE TRY_CAST("위험성지수_등급" AS INTEGER) IN (4, 5)) '
        '* 100.0 / NULLIF(COUNT(*), 0), 1) AS high_risk_pct '
        f'FROM grid WHERE {where} '
        'GROUP BY "ADM_NM" ORDER BY high_risk_pct DESC, "ADM_NM"'
    )
    cols, rows = engine.run(sql, limit=50)
    if rows:
        top = rows[0]
        answer = (
            f"{region_label}에서 고위험(4·5등급) 비율이 가장 높은 지역은 "
            f"{top[0]}({top[4]}%, {int(top[3])}/{int(top[1])}개 격자, 평균 {top[2]}등급)입니다."
        )
    else:
        answer = f"{region_label} 조건에 해당하는 격자가 없습니다."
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
        region = str(initial_state.get("region") or "가상광역시").strip()
        parts = region.split()
        city = parts[0] if parts else "가상광역시"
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
                'COUNT(*) FILTER (WHERE "위험성지수_등급" IS NULL) AS missing_risk_grade '
                f"FROM grid WHERE {where}"
            )
            _, overview_rows = engine.run(overview_sql, limit=10)
            total_count = int(overview_rows[0][0]) if overview_rows else 0
            missing_risk_grade = int(overview_rows[0][1]) if overview_rows else 0

            risk_sql = (
                'SELECT CAST("위험성지수_등급" AS VARCHAR) AS grade, '
                "COUNT(*) AS grade_count, "
                f"ROUND(COUNT(*) * 100.0 / NULLIF({max(total_count, 1)}, 0), 1) AS pct "
                f'FROM grid WHERE {where} AND "위험성지수_등급" IS NOT NULL '
                'GROUP BY "위험성지수_등급" ORDER BY grade'
            )
            _, risk_rows = engine.run(risk_sql, limit=20)
            risk_dist = {
                str(grade): {"count": int(cnt), "pct": float(pct)}
                for grade, cnt, pct in risk_rows
            }

            comp_sql = (
                "SELECT '위해성지수' AS 복합, "
                'CAST("위해성지수_등급" AS VARCHAR) AS grade, '
                "COUNT(*) AS grade_count, "
                f"ROUND(COUNT(*) * 100.0 / NULLIF({max(total_count, 1)}, 0), 1) AS pct "
                f'FROM grid WHERE {where} AND "위해성지수_등급" IS NOT NULL '
                'GROUP BY "위해성지수_등급" ORDER BY grade'
            )
            _, comp_rows = engine.run(comp_sql, limit=20)
            hazard_dist = {
                str(grade): {"count": int(cnt), "pct": float(pct)}
                for _, grade, cnt, pct in comp_rows
            }

            rank_sql = (
                'SELECT "ADM_NM" AS region_name, '
                "COUNT(*) AS grid_count, "
                'COUNT(*) FILTER (WHERE TRY_CAST("위험성지수_등급" AS INTEGER) IN (4, 5)) AS high_count, '
                'ROUND(COUNT(*) FILTER (WHERE TRY_CAST("위험성지수_등급" AS INTEGER) IN (4, 5)) '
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
            "데이터개요": {
                "총 격자 수": total_count,
                "위험성등급 미산정": missing_risk_grade,
            },
            "위험성등급분포": risk_dist,
            "복합지수등급분포": {"위해성지수": hazard_dist},
            "시군구별순위": rank_list,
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
                "figures": [
                    {"title": f"{region_label} 종합 위험등급 분포도", "path": str(fig_path)}
                ]
            }
        }

        high_4 = risk_dist.get("4", {"count": 0, "pct": 0.0})
        high_5 = risk_dist.get("5", {"count": 0, "pct": 0.0})
        top_sub = rank_list[0] if rank_list else {
            "region_name": region_label,
            "grid_count": 0,
            "high_count": 0,
            "high_pct": 0.0,
        }
        narratives = {
            "overview": f"{region_label} 전체 분석 대상 격자는 {total_count}개이며 위험성등급 미산정 격자는 {missing_risk_grade}개입니다.",
            "risk": f"위험성지수 5등급은 {high_5['count']}개({high_5['pct']}%)이며 4등급은 {high_4['count']}개({high_4['pct']}%)입니다.",
            "ranking": f"{top_sub['region_name']}은 {top_sub['grid_count']}개 격자 중 고위험 비율이 {top_sub['high_pct']}%입니다.",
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
        hazard_5 = hazard_dist.get("5", {"count": 0, "pct": 0.0})
        report_lines = [
            f"# {region_label} 연안재해 위험성 평가 보고서 (데모)",
            "",
            "## 1. 데이터 개요",
            "",
            narratives["overview"],
            "",
            "## 2. 위험성지수 등급 분포",
            "",
            narratives["risk"],
            "",
            "## 3. 복합지수 등급 분포",
            "",
            f"위해성지수 5등급 격자는 {hazard_5['count']}개({hazard_5['pct']}%)입니다.",
            "",
            "## 4. 하위 지역별 고위험 순위",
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
    where = f"SD_NM = '{parts[0]}'"
    if len(parts) > 1:
        district = " ".join(parts[1:])
        where += f" AND SGG_NM = '{district}'"
    frame = pyogrio.read_dataframe(gpkg_path, layer=DEMO_LAYER, where=where)
    fig, ax = plt.subplots(figsize=(6, 4))
    if not frame.empty:
        frame.plot(column="위험성지수_등급", legend=True, ax=ax, edgecolor="#334155")
    ax.set_axis_off()
    ax.set_title("Coastal Hazard Risk Grade (Demo)")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=120, bbox_inches="tight")
    plt.close(fig)
    return output_path


def build_demo_services(artifact_root: Path, auto_start: bool = True) -> dict[str, Any]:
    """Build wired demo services backed by synthetic GeoPackage + Parquet assets."""
    artifact_root = Path(artifact_root).resolve()
    artifact_root.mkdir(parents=True, exist_ok=True)
    gpkg_path, parquet_path = ensure_demo_assets(artifact_root / "demo_data")

    def engine_factory() -> DemoQueryEngine:
        return DemoQueryEngine(parquet_path)

    spatial_root = artifact_root / "spatial_maps"
    return {
        "query_service": QueryService(engine_factory=engine_factory, ask_fn=demo_ask),
        "spatial_service": SpatialService(
            gpkg_path=gpkg_path,
            layer=DEMO_LAYER,
            parquet_path=parquet_path,
            export_root=spatial_root,
            annotation_root=artifact_root / "annotations",
            engine_factory=engine_factory,
        ),
        "report_manager": ReportManager(
            graph_factory=lambda: DemoReportGraph(parquet_path=parquet_path, gpkg_path=gpkg_path),
            output_root=artifact_root / "jobs",
            spatial_export_root=spatial_root,
            mcp_output_root=artifact_root / "mcp",
            query_engine_factory=engine_factory,
            auto_start=auto_start,
        ),
    }
