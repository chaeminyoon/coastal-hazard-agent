from __future__ import annotations

import re
from typing import Any


GRADE_COLORS = ["#22a06b", "#86b94c", "#f3c84b", "#f48a42", "#df4054"]
_NON_ADDITIVE_MEASURE = re.compile(
    r"(mm/h|m/s|mm/yr|%|등급|비율|평균|지수|rate|ratio|pct|score|grade)",
    re.IGNORECASE,
)


def normalize_plot_parameters(
    parameters: dict[str, Any],
    columns: list[str],
) -> dict[str, Any]:
    normalized = dict(parameters)
    if normalized.get("agg") != "sum":
        return normalized

    selected = [
        str(normalized[field])
        for field in ("y_column", "column", "value_column")
        if normalized.get(field)
    ] or [str(column) for column in columns]
    if any(_NON_ADDITIVE_MEASURE.search(column) for column in selected):
        normalized["agg"] = "mean"
    return normalized
