import argparse
import asyncio
import csv
import json
import os
import sys
from pathlib import Path
from typing import Any

from mcp import ClientSession, StdioServerParameters, types
from mcp.client.stdio import stdio_client


def _result_data(result: Any) -> dict:
    is_error = getattr(result, "isError", getattr(result, "is_error", False))
    text_parts = [
        item.text for item in result.content if isinstance(item, types.TextContent)
    ]
    if is_error:
        raise RuntimeError("\n".join(text_parts) or "MCP 도구 호출 실패")

    structured = getattr(
        result,
        "structuredContent",
        getattr(result, "structured_content", None),
    )
    if isinstance(structured, dict):
        return structured
    for text in text_parts:
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            return parsed
    raise RuntimeError("MCP 도구가 구조화된 결과를 반환하지 않았습니다.")


def _result_value(result: Any) -> str:
    is_error = getattr(result, "isError", getattr(result, "is_error", False))
    text_parts = [
        item.text for item in result.content if isinstance(item, types.TextContent)
    ]
    if is_error:
        raise RuntimeError("\n".join(text_parts) or "MCP 도구 호출 실패")
    structured = getattr(
        result,
        "structuredContent",
        getattr(result, "structured_content", None),
    )
    if isinstance(structured, dict) and isinstance(structured.get("result"), str):
        return structured["result"]
    for text in text_parts:
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            parsed = text
        if isinstance(parsed, str):
            return parsed
    raise RuntimeError("MCP 도구가 파일 경로를 반환하지 않았습니다.")


def _label_numeric_pair(csv_path: Path) -> tuple[str, str] | None:
    with csv_path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
    if len(reader.fieldnames or []) != 2 or not rows:
        return None
    numeric = []
    for column in reader.fieldnames or []:
        values = [row[column] for row in rows if row[column] not in {"", None}]
        try:
            for value in values:
                float(value)
        except ValueError:
            continue
        if values:
            numeric.append(column)
    if len(numeric) != 1:
        return None
    label = next(column for column in reader.fieldnames or [] if column != numeric[0])
    return label, numeric[0]


async def run(csv_path: Path, output_dir: Path, title: str) -> dict:
    environment = os.environ.copy()
    environment["MCP_OUTPUT_DIR"] = str(output_dir)
    parameters = StdioServerParameters(
        command=sys.executable,
        args=["-m", "data_analysis"],
        env=environment,
    )
    async with stdio_client(parameters) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            listed = await session.list_tools()
            tool_names = {tool.name for tool in listed.tools}
            required = {"recommend_visualizations", "plot_auto"}
            missing = sorted(required - tool_names)
            if missing:
                raise RuntimeError(f"필수 MCP 도구가 없습니다: {', '.join(missing)}")

            recommendation_result = await session.call_tool(
                "recommend_visualizations",
                arguments={"csv_path": str(csv_path), "max_recommendations": 5},
            )
            recommendations = _result_data(recommendation_result)
            charts = []
            tool_calls = ["recommend_visualizations"]
            pair = _label_numeric_pair(csv_path)
            if pair and "plot_bar" in tool_names:
                label, value = pair
                plot_result = await session.call_tool(
                    "plot_bar",
                    arguments={
                        "csv_path": str(csv_path),
                        "column": label,
                        "y_column": value,
                        "interactive": False,
                        "title": title,
                    },
                )
                charts.append({
                    "chart": "bar",
                    "columns": [label, value],
                    "reason": f"{label}별 {value} 값을 직접 비교하는 막대 차트입니다.",
                    "output_path": _result_value(plot_result),
                })
                tool_calls.append("plot_bar")
                if "plot_histogram" in tool_names:
                    histogram_result = await session.call_tool(
                        "plot_histogram",
                        arguments={
                            "csv_path": str(csv_path),
                            "column": value,
                            "title": f"{title} · {value} 분포",
                        },
                    )
                    charts.append({
                        "chart": "histogram",
                        "columns": [value],
                        "reason": f"{value} 값의 분포와 치우침을 확인하는 히스토그램입니다.",
                        "output_path": _result_value(histogram_result),
                    })
                    tool_calls.append("plot_histogram")

            for recommendation in recommendations.get("recommendations", []):
                if len(charts) >= 3:
                    break
                tool_call = recommendation.get("tool_call") or {}
                tool_name = tool_call.get("tool")
                params = tool_call.get("params") or {}
                if not tool_name or tool_name not in tool_names or not tool_name.startswith("plot_"):
                    continue
                columns = recommendation.get("columns", [])
                if len(set(columns)) != len(columns):
                    continue
                if pair and recommendation.get("chart") == "bar" and set(columns).issubset(set(pair)):
                    continue
                signature = (recommendation.get("chart"), tuple(columns))
                if any((chart.get("chart"), tuple(chart.get("columns", []))) == signature for chart in charts):
                    continue
                try:
                    plot_result = await session.call_tool(tool_name, arguments=params)
                    if tool_name == "plot_auto":
                        plotted = _result_data(plot_result)
                        output_path = plotted.get("output_path")
                    else:
                        output_path = _result_value(plot_result)
                    charts.append({
                        "chart": recommendation.get("chart"),
                        "columns": recommendation.get("columns", []),
                        "reason": recommendation.get("reason") or "자동 추천 차트입니다.",
                        "output_path": output_path,
                    })
                    tool_calls.append(tool_name)
                except RuntimeError:
                    continue

            if not charts:
                plot_result = await session.call_tool(
                    "plot_auto",
                    arguments={
                        "csv_path": str(csv_path),
                        "interactive": False,
                        "title": title,
                    },
                )
                plotted = _result_data(plot_result)
                charts.append({
                    "chart": plotted.get("chart"),
                    "columns": plotted.get("columns", []),
                    "reason": plotted.get("reason") or "자동 추천 차트입니다.",
                    "output_path": plotted.get("output_path"),
                })
                tool_calls.append("plot_auto")

    plotted = charts[0]
    return {
        "chart": plotted.get("chart"),
        "columns": plotted.get("columns", []),
        "reason": plotted.get("reason") or "자동 추천 차트입니다.",
        "output_path": plotted.get("output_path"),
        "charts": charts,
        "alternatives": recommendations.get("recommendations", [])[1:4],
        "column_roles": recommendations.get("column_roles", {}),
        "tool_calls": tool_calls,
        "tools_available": len(tool_names),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--title", default="고급 데이터 분석")
    args = parser.parse_args()
    result = asyncio.run(run(args.csv.resolve(), args.output_dir.resolve(), args.title))
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
