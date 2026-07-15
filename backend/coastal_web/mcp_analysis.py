import csv
import json
import os
import subprocess
import uuid
from pathlib import Path
from typing import Any, Callable


def _chart_input(
    columns: list[str],
    rows: list[list[Any]],
) -> tuple[list[str], list[list[Any]]]:
    if len(rows) != 1:
        return columns, rows
    numeric_indexes = [
        index
        for index, value in enumerate(rows[0])
        if isinstance(value, (int, float)) and not isinstance(value, bool)
    ]
    if len(numeric_indexes) < 2:
        return columns, rows
    return ["metric", "value"], [
        [columns[index], rows[0][index]] for index in numeric_indexes
    ]


def _write_csv(path: Path, columns: list[str], rows: list[list[Any]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(columns)
        writer.writerows(rows)


class McpAnalysisService:
    def __init__(
        self,
        python_path: Path | str | None = None,
        output_root: Path | str | None = None,
        runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
    ):
        web_root = Path(__file__).resolve().parents[2]
        self.python_path = Path(
            python_path or web_root / ".venv-mcp" / "Scripts" / "python.exe"
        )
        self.bridge_path = Path(__file__).with_name("mcp_bridge.py")
        self.output_root = Path(output_root or web_root / "outputs" / "mcp").resolve()
        self.runner = runner

    def analyze(
        self,
        question: str,
        columns: list[str],
        rows: list[list[Any]],
    ) -> dict:
        if not columns or not rows:
            raise ValueError("MCP 분석에는 열과 행이 하나 이상 필요합니다.")
        if any(len(row) != len(columns) for row in rows):
            raise ValueError("MCP 분석 데이터의 열과 행 길이가 일치하지 않습니다.")

        analysis_id = uuid.uuid4().hex
        run_dir = (self.output_root / analysis_id).resolve()
        run_dir.mkdir(parents=True, exist_ok=False)
        csv_path = run_dir / "duckdb_result.csv"
        _write_csv(csv_path, columns, rows)

        chart_columns, chart_rows = _chart_input(columns, rows)
        chart_csv_path = csv_path
        if chart_columns != columns or chart_rows != rows:
            chart_csv_path = run_dir / "chart_input.csv"
            _write_csv(chart_csv_path, chart_columns, chart_rows)

        command = [
            str(self.python_path),
            str(self.bridge_path),
            "--csv",
            str(chart_csv_path),
            "--output-dir",
            str(run_dir),
            "--title",
            question,
        ]
        try:
            completed = self.runner(
                command,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env={**os.environ, "PYTHONIOENCODING": "utf-8"},
                timeout=180,
                check=False,
            )
        except OSError as error:
            raise RuntimeError(
                "MCP 전용 환경을 실행할 수 없습니다. scripts/setup_mcp.ps1을 먼저 실행하세요."
            ) from error
        except subprocess.TimeoutExpired as error:
            raise RuntimeError("MCP 고급 분석이 180초 안에 완료되지 않았습니다.") from error

        if completed.returncode != 0:
            detail = (completed.stderr or completed.stdout or "알 수 없는 오류").strip()
            raise RuntimeError(f"MCP 고급 분석 실패: {detail[-1200:]}")

        try:
            payload = json.loads(completed.stdout.strip().splitlines()[-1])
        except (IndexError, json.JSONDecodeError) as error:
            raise RuntimeError("MCP 응답을 JSON으로 해석할 수 없습니다.") from error

        raw_charts = payload.get("charts")
        if not isinstance(raw_charts, list) or not raw_charts:
            raw_charts = [{
                "chart": payload.get("chart"),
                "columns": payload.get("columns", []),
                "reason": payload.get("reason", ""),
                "output_path": payload.get("output_path", ""),
            }]

        charts = []
        for raw_chart in raw_charts:
            output_path = Path(raw_chart.get("output_path", "")).resolve()
            if run_dir not in output_path.parents or not output_path.is_file():
                raise RuntimeError("MCP 출력 경로가 분석 작업 폴더 밖에 있거나 파일이 없습니다.")
            chart = dict(raw_chart)
            chart["chart_url"] = (
                f"/api/mcp/analyses/{analysis_id}/assets/{output_path.name}"
            )
            chart.pop("output_path", None)
            charts.append(chart)

        first_chart = charts[0]
        payload["analysis_id"] = analysis_id
        payload["charts"] = charts
        for key in ("chart", "columns", "reason", "chart_url"):
            payload[key] = first_chart.get(key)
        payload.pop("output_path", None)
        return payload

    def asset(self, analysis_id: str, name: str) -> Path | None:
        if not analysis_id.isalnum() or Path(name).name != name:
            return None
        run_dir = (self.output_root / analysis_id).resolve()
        candidate = (run_dir / name).resolve()
        if run_dir not in candidate.parents or not candidate.is_file():
            return None
        return candidate
