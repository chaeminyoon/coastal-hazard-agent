from __future__ import annotations

_DEFINITIONS = (
    {
        "id": "high_risk_ratio",
        "label": "고위험 비율",
        "description": "각 집단 안에서 4·5등급 격자가 차지하는 비율",
        "numerator": "해당 집단의 4·5등급 격자 수",
        "denominator": "해당 집단의 전체 유효 격자 수",
        "unit": "%",
        "sql": (
            'COUNT(*) FILTER (WHERE TRY_CAST("위험성지수_등급" AS INTEGER) IN (4, 5)) '
            '* 100.0 / NULLIF(COUNT(*), 0)'
        ),
    },
    {
        "id": "high_risk_share",
        "label": "전체 고위험 구성비",
        "description": "상위 지역의 모든 고위험 격자 중 각 집단이 차지하는 비중",
        "numerator": "해당 집단의 4·5등급 격자 수",
        "denominator": "상위 지역 전체의 4·5등급 격자 수",
        "unit": "%",
        "sql": (
            "집단별 고위험 격자 수 * 100.0 / "
            "NULLIF(SUM(집단별 고위험 격자 수) OVER (), 0)"
        ),
    },
    {
        "id": "average_risk_grade",
        "label": "평균 위험도",
        "description": "유효한 종합 위험 등급의 산술평균",
        "numerator": "유효한 위험성지수 등급의 합",
        "denominator": "위험성지수 등급이 있는 격자 수",
        "unit": "등급",
        "sql": 'AVG(TRY_CAST("위험성지수_등급" AS DOUBLE))',
    },
    {
        "id": "high_risk_concentration",
        "label": "고위험 집중도",
        "description": "하위 집단의 고위험 비율이 상위 지역 평균의 몇 배인지 나타내는 값",
        "numerator": "해당 집단의 고위험 비율",
        "denominator": "상위 지역 전체의 고위험 비율",
        "unit": "배",
        "sql": "집단 고위험 비율 / NULLIF(상위 지역 고위험 비율, 0)",
    },
)


_DEFINITIONS_EN = (
    {
        "id": "high_risk_ratio",
        "label": "High-Risk Ratio",
        "description": "Share of Grade 4–5 grid cells within each group",
        "numerator": "Count of Grade 4–5 cells in the group",
        "denominator": "Total valid cells in the group",
        "unit": "%",
        "sql": (
            'COUNT(*) FILTER (WHERE TRY_CAST("risk_index_grade" AS INTEGER) IN (4, 5)) '
            "* 100.0 / NULLIF(COUNT(*), 0)"
        ),
    },
    {
        "id": "high_risk_share",
        "label": "Share of Total High-Risk Cells",
        "description": "Proportion of all high-risk cells in the parent region belonging to each group",
        "numerator": "Count of Grade 4–5 cells in the group",
        "denominator": "Total Grade 4–5 cells across the parent region",
        "unit": "%",
        "sql": (
            "group_high_risk_count * 100.0 / "
            "NULLIF(SUM(group_high_risk_count) OVER (), 0)"
        ),
    },
    {
        "id": "average_risk_grade",
        "label": "Average Risk Grade",
        "description": "Arithmetic mean of valid overall risk index grades",
        "numerator": "Sum of valid overall risk index grades",
        "denominator": "Count of cells with a valid risk index grade",
        "unit": "grade",
        "sql": 'AVG(TRY_CAST("risk_index_grade" AS DOUBLE))',
    },
    {
        "id": "high_risk_concentration",
        "label": "High-Risk Concentration",
        "description": "Ratio of a subgroup's high-risk share to the parent region's overall high-risk ratio",
        "numerator": "Subgroup high-risk ratio",
        "denominator": "Parent region high-risk ratio",
        "unit": "x",
        "sql": "group_high_risk_ratio / NULLIF(parent_high_risk_ratio, 0)",
    },
)


def metric_definitions(locale: str = "ko") -> list[dict]:
    items = _DEFINITIONS_EN if locale == "en" else _DEFINITIONS
    return [dict(item) for item in items]


def metric_definition(metric_id: str, locale: str = "ko") -> dict | None:
    items = _DEFINITIONS_EN if locale == "en" else _DEFINITIONS
    return next((dict(item) for item in items if item["id"] == metric_id), None)


def resolve_metric_question(question: str, locale: str = "ko") -> dict:
    raw = str(question)
    compact = "".join(raw.split())
    lowered = " ".join(raw.lower().split())
    definitions = {item["id"]: item for item in metric_definitions(locale=locale)}

    if "고위험" in compact and any(
        token in compact for token in ("구성비", "차지하는비중", "전체고위험중")
    ):
        return {
            "ambiguous": False,
            "selected_metric_id": "high_risk_share",
            "choices": [],
        }
    if "고위험" in compact and "비율" in compact:
        if any(token in compact for token in ("전체격자대비", "자체대비", "해당지역전체")):
            return {
                "ambiguous": False,
                "selected_metric_id": "high_risk_ratio",
                "choices": [],
            }
        if any(token in compact for token in ("읍면동", "동별", "지역별", "시군구별")):
            return {
                "ambiguous": True,
                "selected_metric_id": None,
                "question": (
                    "Which definition of high-risk ratio should be used?"
                    if locale == "en"
                    else "어떤 기준의 고위험 비율을 계산할까요?"
                ),
                "choices": [
                    definitions["high_risk_ratio"],
                    definitions["high_risk_share"],
                ],
            }
        return {
            "ambiguous": False,
            "selected_metric_id": "high_risk_ratio",
            "choices": [],
        }

    has_high_risk = "high-risk" in lowered or "high risk" in lowered
    if has_high_risk and any(
        token in lowered
        for token in (
            "share of total",
            "share of all",
            "proportion of all",
            "composition",
            "among all high-risk",
            "among all high risk",
        )
    ):
        return {
            "ambiguous": False,
            "selected_metric_id": "high_risk_share",
            "choices": [],
        }
    if has_high_risk and any(
        token in lowered for token in ("ratio", "rate", "percentage", "share", "proportion")
    ):
        if any(
            token in lowered
            for token in ("within each", "total cells in", "own cells", "within group", "total grid cells")
        ):
            return {
                "ambiguous": False,
                "selected_metric_id": "high_risk_ratio",
                "choices": [],
            }
        if any(
            token in lowered
            for token in (
                "by neighborhood",
                "by district",
                "by subregion",
                "subregions",
                "neighborhoods",
                "districts",
                "per district",
                "per neighborhood",
            )
        ):
            return {
                "ambiguous": True,
                "selected_metric_id": None,
                "question": (
                    "Which definition of high-risk ratio should be used?"
                    if locale == "en"
                    else "어떤 기준의 고위험 비율을 계산할까요?"
                ),
                "choices": [
                    definitions["high_risk_ratio"],
                    definitions["high_risk_share"],
                ],
            }
        return {
            "ambiguous": False,
            "selected_metric_id": "high_risk_ratio",
            "choices": [],
        }

    return {"ambiguous": False, "selected_metric_id": None, "choices": []}
