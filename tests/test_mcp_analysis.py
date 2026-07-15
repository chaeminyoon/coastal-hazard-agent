import json
import subprocess
from pathlib import Path

from coastal_web.mcp_analysis import McpAnalysisService


def test_mcp_analysis_writes_query_result_and_runs_utf8_bridge(tmp_path):
    calls = []

    def runner(command, **kwargs):
        calls.append((command, kwargs))
        output_dir = Path(command[command.index("--output-dir") + 1])
        chart_path = output_dir / "bar_region_score.png"
        chart_path.write_bytes(b"png")
        payload = {
            "chart": "bar",
            "columns": ["region", "score"],
            "reason": "지역별 점수를 비교하기 적합합니다.",
            "output_path": str(chart_path),
            "tool_calls": ["recommend_visualizations", "plot_auto"],
            "tools_available": 60,
        }
        return subprocess.CompletedProcess(command, 0, json.dumps(payload), "")

    service = McpAnalysisService(
        python_path=tmp_path / ".venv-mcp" / "python.exe",
        output_root=tmp_path / "analyses",
        runner=runner,
    )

    result = service.analyze(
        question="지역별 위험 점수를 고급 분석해줘",
        columns=["region", "score"],
        rows=[["수영구", 72.5], ["해운대구", 64.1]],
    )

    command, kwargs = calls[0]
    csv_path = Path(command[command.index("--csv") + 1])
    assert csv_path.read_text(encoding="utf-8-sig").splitlines() == [
        "region,score",
        "수영구,72.5",
        "해운대구,64.1",
    ]
    assert kwargs["encoding"] == "utf-8"
    assert kwargs["env"]["PYTHONIOENCODING"] == "utf-8"
    assert kwargs["capture_output"] is True
    assert result["chart"] == "bar"
    assert result["tool_calls"] == ["recommend_visualizations", "plot_auto"]
    assert result["chart_url"].endswith("/assets/bar_region_score.png")
    assert service.asset(result["analysis_id"], "bar_region_score.png").read_bytes() == b"png"


def test_mcp_analysis_pivots_single_row_numeric_summary_for_charting(tmp_path):
    captured_csv = None

    def runner(command, **kwargs):
        nonlocal captured_csv
        captured_csv = Path(command[command.index("--csv") + 1])
        output_dir = Path(command[command.index("--output-dir") + 1])
        chart_path = output_dir / "bar_metric_value.png"
        chart_path.write_bytes(b"png")
        payload = {
            "chart": "bar",
            "columns": ["metric", "value"],
            "reason": "단일 행 요약값을 지표별로 비교합니다.",
            "output_path": str(chart_path),
            "tool_calls": ["recommend_visualizations", "plot_bar"],
            "tools_available": 60,
        }
        return subprocess.CompletedProcess(command, 0, json.dumps(payload), "")

    service = McpAnalysisService(
        python_path=tmp_path / "python.exe",
        output_root=tmp_path / "analyses",
        runner=runner,
    )

    service.analyze(
        "4,5등급만 분석해줘",
        ["cnt_all", "cnt_45", "pct_45"],
        [[812, 411, 50.6]],
    )

    assert captured_csv is not None
    assert captured_csv.name == "chart_input.csv"
    assert captured_csv.read_text(encoding="utf-8-sig").splitlines() == [
        "metric,value",
        "cnt_all,812",
        "cnt_45,411",
        "pct_45,50.6",
    ]
    original_csv = captured_csv.with_name("duckdb_result.csv")
    assert original_csv.read_text(encoding="utf-8-sig").splitlines() == [
        "cnt_all,cnt_45,pct_45",
        "812,411,50.6",
    ]


def test_mcp_analysis_returns_multiple_chart_assets(tmp_path):
    def runner(command, **kwargs):
        output_dir = Path(command[command.index("--output-dir") + 1])
        bar_path = output_dir / "bar_region_score.png"
        line_path = output_dir / "line_region_score.png"
        bar_path.write_bytes(b"bar")
        line_path.write_bytes(b"line")
        payload = {
            "charts": [
                {"chart": "bar", "columns": ["region", "score"], "reason": "비교", "output_path": str(bar_path)},
                {"chart": "line", "columns": ["region", "score"], "reason": "추세", "output_path": str(line_path)},
            ],
            "tool_calls": ["recommend_visualizations", "plot_auto", "plot_auto"],
            "tools_available": 60,
        }
        return subprocess.CompletedProcess(command, 0, json.dumps(payload), "")

    service = McpAnalysisService(
        python_path=tmp_path / "python.exe",
        output_root=tmp_path / "analyses",
        runner=runner,
    )

    result = service.analyze("여러 그래프로 보여줘", ["region", "score"], [["수영구", 72.5]])

    assert [chart["chart"] for chart in result["charts"]] == ["bar", "line"]
    assert result["charts"][0]["chart_url"].endswith("/assets/bar_region_score.png")
    assert result["charts"][1]["chart_url"].endswith("/assets/line_region_score.png")
    assert result["chart_url"] == result["charts"][0]["chart_url"]


def test_mcp_analysis_rejects_output_outside_run_directory(tmp_path):
    outside = tmp_path / "outside.png"
    outside.write_bytes(b"png")

    def runner(command, **kwargs):
        payload = {"output_path": str(outside), "tool_calls": []}
        return subprocess.CompletedProcess(command, 0, json.dumps(payload), "")

    service = McpAnalysisService(
        python_path=tmp_path / "python.exe",
        output_root=tmp_path / "analyses",
        runner=runner,
    )

    try:
        service.analyze("분석해줘", ["score"], [[72.5]])
    except RuntimeError as error:
        assert "출력 경로" in str(error)
    else:
        raise AssertionError("run directory 밖의 MCP 출력이 허용되었습니다.")
