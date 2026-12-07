import json
import re
import sys
import time
from pathlib import Path

from fastapi.testclient import TestClient

WEB_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WEB_ROOT / "backend"))

from coastal_web.api import create_app  # noqa: E402
from coastal_web.config import Settings  # noqa: E402

_KOREAN_RE = re.compile(r"[가-힣]")


def _assert_no_korean(text: str) -> None:
    assert not _KOREAN_RE.search(text), f"Unexpected Korean text found: {text!r}"


def _demo_client(tmp_path: Path) -> TestClient:
    settings = Settings(
        environment="test",
        agent_root=WEB_ROOT / "missing-agent-root",
        artifact_root=tmp_path,
        database_url=None,
        redis_url=None,
        session_secret=None,
        allowed_origins=("http://localhost:5173",),
        demo_mode=True,
        locale="en",
    )
    return TestClient(create_app(settings=settings))


def test_demo_mode_health_and_regions(tmp_path: Path):
    client = _demo_client(tmp_path)

    ready = client.get("/health/ready")
    assert ready.status_code == 200
    assert ready.json() == {
        "status": "ok",
        "checks": {
            "agent_root": True,
            "artifact_root": True,
            "demo_mode": True,
        },
        "locale": "en",
    }

    regions = client.get("/api/regions")
    assert regions.status_code == 200
    assert regions.json() == [
        {"name": "Bayview", "districts": ["Harbor District", "Lighthouse District"]},
    ]


def test_demo_mode_metrics_definitions_and_english_resolve(tmp_path: Path):
    client = _demo_client(tmp_path)

    defs = client.get("/api/metrics/definitions")
    assert defs.status_code == 200
    assert len(defs.json()) == 4
    _assert_no_korean(json.dumps(defs.json(), ensure_ascii=False))

    resolved = client.post(
        "/api/metrics/resolve",
        json={"question": "Show high-risk ratio by neighborhood"},
    )
    assert resolved.status_code == 200
    assert resolved.json()["ambiguous"] is True
    _assert_no_korean(json.dumps(resolved.json(), ensure_ascii=False))


def test_demo_mode_spatial_features_and_unassessed_metric(tmp_path: Path):
    client = _demo_client(tmp_path)

    layer = client.get("/api/spatial/layer", params={"region": "Bayview Harbor District"})
    assert layer.status_code == 200
    payload = layer.json()
    assert payload["feature_count"] == 48
    assert payload["name"] == "Coastal Hazard Risk Grid"
    metric_ids = [item["id"] for item in payload["metrics"]]
    assert {"overall", "hazard", "exposure", "sensitivity", "reduction", "wind", "sea_level_rise"} <= set(metric_ids)
    _assert_no_korean(json.dumps(payload, ensure_ascii=False))

    features_resp = client.get(
        "/api/spatial/features",
        params={"region": "Bayview Harbor District", "metric": "sea_level_rise"},
    )
    assert features_resp.status_code == 200
    features = features_resp.json()["features"]
    assert len(features) == 48

    grades = [feat["properties"].get("sea_level_rise_grade") for feat in features]
    assert any(value is None for value in grades)
    assert any(value is not None for value in grades)


def test_demo_mode_english_spatial_filter_exports_and_geojson_annotation(tmp_path: Path):
    client = _demo_client(tmp_path)

    filtered = client.post(
        "/api/spatial/filter",
        json={
            "region": "Bayview Harbor District",
            "question": "Show grade 4-5 Strong Wind grid cells",
        },
    )
    assert filtered.status_code == 200
    filter_data = filtered.json()
    assert filter_data["operation"] == "filter"
    assert filter_data["stats"]["feature_count"] > 0
    assert filter_data["conditions"][0]["metric_id"] == "wind"
    assert filter_data["conditions"][0]["grades"] == ["4", "5"]
    _assert_no_korean(json.dumps(filter_data["summary"], ensure_ascii=False))

    for background in ("transparent", "composite", "satellite"):
        export_resp = client.post(
            "/api/spatial/exports",
            json={
                "region": "Bayview Harbor District",
                "metric": "overall",
                "grades": ["4", "5"],
                "background": background,
                "extent": "region",
            },
        )
        assert export_resp.status_code == 201, export_resp.text
        export_json = export_resp.json()
        _assert_no_korean(export_json["caption"])
        asset_resp = client.get(export_json["image_url"])
        assert asset_resp.status_code == 200
        assert asset_resp.content.startswith(b"\x89PNG\r\n\x1a\n")

    geojson_payload = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"name": "Harbor Pier Zone", "zone": "A"},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[
                        [127.0, 35.0],
                        [127.01, 35.0],
                        [127.01, 35.01],
                        [127.0, 35.01],
                        [127.0, 35.0],
                    ]],
                },
            }
        ],
    }
    ann_resp = client.post(
        "/api/spatial/annotations",
        files=[
            (
                "files",
                ("harbor_zone.geojson", json.dumps(geojson_payload).encode("utf-8"), "application/geo+json"),
            )
        ],
    )
    assert ann_resp.status_code == 201, ann_resp.text
    ann_data = ann_resp.json()
    assert ann_data["name"] == "harbor_zone"
    assert ann_data["feature_count"] == 1
    assert ann_data["suggested_label_field"] == "name"


def test_demo_mode_selection_and_scoped_sql_query(tmp_path: Path):
    client = _demo_client(tmp_path)

    feat_resp = client.get(
        "/api/spatial/features",
        params={"region": "Bayview Harbor District"},
    )
    assert feat_resp.status_code == 200
    first_ring = feat_resp.json()["features"][0]["geometry"]["coordinates"][0]
    xs = [point[0] for point in first_ring]
    ys = [point[1] for point in first_ring]
    pad = 0.0005
    selection_geometry = {
        "type": "Polygon",
        "coordinates": [[
            [min(xs) - pad, min(ys) - pad],
            [max(xs) + pad, min(ys) - pad],
            [max(xs) + pad, max(ys) + pad],
            [min(xs) - pad, max(ys) + pad],
            [min(xs) - pad, min(ys) - pad],
        ]],
    }

    sel_resp = client.post(
        "/api/spatial/selections",
        json={
            "region": "Bayview Harbor District",
            "metric": "overall",
            "grades": [],
            "geometry": selection_geometry,
        },
    )
    assert sel_resp.status_code == 200
    assert sel_resp.json()["selected_ftr_ids"]
    _assert_no_korean(sel_resp.json()["summary"])
    _assert_no_korean(sel_resp.json()["analysis"]["narrative"])

    query_resp = client.post(
        "/api/queries",
        json={
            "question": "Compare the selected area risk against the entire Harbor District",
            "region": "Bayview Harbor District",
            "scope": "selected_region",
            "analysis_context": {
                "region": "Bayview Harbor District",
                "selection": {
                    "id": "demo-sel-1",
                    "metric": "overall",
                    "grades": [],
                    "geometry": selection_geometry,
                },
            },
        },
    )
    assert query_resp.status_code == 200
    payload = query_resp.json()
    assert payload["grounded"] is True
    assert payload["scope_valid"] is True
    assert any("selected_grid" in sql for sql in payload["queries"])
    assert any("from grid" in sql.lower() for sql in payload["queries"])
    assert len(payload["results"]) == 2
    assert all(table["rows"] for table in payload["results"])
    _assert_no_korean(payload["answer"])


def test_demo_mode_mcp_analyze_auto_custom_and_asset_fetch(tmp_path: Path):
    client = _demo_client(tmp_path)

    cols_resp = client.get(
        "/api/mcp/grid-columns",
        params={"region": "Bayview Harbor District"},
    )
    assert cols_resp.status_code == 200
    cols = cols_resp.json()["columns"]
    assert "Region" in cols
    assert "Overall Risk (Grade)" in cols
    assert "Strong Wind (m/s)" in cols

    auto_resp = client.post(
        "/api/mcp/analyze",
        json={
            "question": "Analyze wind and overall risk across Harbor District",
            "region": "Bayview Harbor District",
            "columns": ["Region", "Strong Wind (m/s)"],
            "rows": [["Harbor 1", 21.0], ["Breakwater", 26.5]],
        },
    )
    assert auto_resp.status_code == 200, auto_resp.text
    auto_data = auto_resp.json()
    assert auto_data["grounded"] is True
    assert len(auto_data["charts"]) >= 2
    _assert_no_korean(auto_data["analysis"])
    asset_resp = client.get(auto_data["chart_url"])
    assert asset_resp.status_code == 200
    assert asset_resp.content.startswith(b"\x89PNG\r\n\x1a\n")

    custom_resp = client.post(
        "/api/mcp/analyze",
        json={
            "question": "Compare mean Strong Wind by neighborhood",
            "region": "Bayview Harbor District",
            "columns": ["Region", "Strong Wind (m/s)"],
            "rows": [
                ["Harbor 1", 19.2],
                ["Harbor 2", 21.4],
                ["Pier", 24.8],
                ["Breakwater", 26.1],
            ],
            "chart_spec": {
                "chart": "bar",
                "x_column": "Region",
                "y_column": "Strong Wind (m/s)",
                "aggregation": "mean",
            },
        },
    )
    assert custom_resp.status_code == 200, custom_resp.text
    custom_data = custom_resp.json()
    assert custom_data["chart"] == "bar"
    custom_asset = client.get(custom_data["chart_url"])
    assert custom_asset.status_code == 200
    assert custom_asset.content.startswith(b"\x89PNG\r\n\x1a\n")


def test_demo_mode_report_pipeline_provenance_edit_and_revision(tmp_path: Path):
    client = _demo_client(tmp_path)

    create_resp = client.post(
        "/api/reports",
        json={
            "region": "Bayview Harbor District",
            "use_llm": False,
            "use_judge": False,
            "make_hwpx": False,
        },
    )
    assert create_resp.status_code == 202
    job_id = create_resp.json()["job_id"]

    job = None
    deadline = time.monotonic() + 30.0
    while time.monotonic() < deadline:
        status_resp = client.get(f"/api/reports/{job_id}")
        assert status_resp.status_code == 200
        job = status_resp.json()
        if job["status"] in {"completed", "failed"}:
            break
        time.sleep(0.05)

    assert job is not None
    assert job["status"] == "completed", job.get("errors")
    assert isinstance(job["result"]["figures"], dict)
    assert Path(job["result"]["figures"]["risk_map"]).is_file()
    asset_resp = client.get(f"/api/reports/{job_id}/assets/risk_map.png")
    assert asset_resp.status_code == 200

    content_resp = client.get(f"/api/reports/{job_id}/content")
    assert content_resp.status_code == 200
    markdown = content_resp.json()["markdown"]
    assert "Bayview Harbor District" in markdown
    _assert_no_korean(markdown)

    prov_resp = client.get(f"/api/reports/{job_id}/provenance")
    assert prov_resp.status_code == 200
    prov_entries = prov_resp.json()
    _assert_no_korean(json.dumps(prov_entries, ensure_ascii=False))
    grounded_entries = [entry for entry in prov_entries if entry["grounded"]]
    assert grounded_entries
    grounded_with_queries = [entry for entry in grounded_entries if entry["queries"]]
    assert grounded_with_queries
    assert any(entry["gpkg_fields"] for entry in grounded_with_queries)

    evidence_id = grounded_with_queries[0]["id"]
    detail_resp = client.get(f"/api/reports/{job_id}/provenance/{evidence_id}")
    assert detail_resp.status_code == 200
    detail_queries = detail_resp.json()["queries"]
    assert detail_queries
    assert "columns" in detail_queries[0]
    assert detail_queries[0]["rows"]
    assert "error" not in detail_queries[0]
    _assert_no_korean(json.dumps(detail_resp.json(), ensure_ascii=False))

    revise_resp = client.post(
        f"/api/reports/{job_id}/revisions",
        json={
            "section": "Data Overview",
            "instruction": "Summarize as concise bullet points.",
        },
    )
    assert revise_resp.status_code == 200, revise_resp.text
    assert revise_resp.json()["revision"] == 1

    updated_md = client.get(f"/api/reports/{job_id}/content").json()["markdown"]
    assert "- Total assessed grid cells" in updated_md
    _assert_no_korean(updated_md)

    direct_resp = client.put(
        f"/api/reports/{job_id}/content",
        json={"markdown": updated_md + "\nVerified editorial summary for Bayview Harbor District.\n"},
    )
    assert direct_resp.status_code == 200, direct_resp.text
    assert direct_resp.json()["revision"] == 2
    assert "Verified editorial summary" in client.get(f"/api/reports/{job_id}/content").json()["markdown"]

    bad_resp = client.put(
        f"/api/reports/{job_id}/content",
        json={"markdown": updated_md + "\nUnsupported metric count is 999999.\n"},
    )
    assert bad_resp.status_code == 400


def test_demo_mode_distinguishes_sea_level_and_ranking_queries(tmp_path: Path):
    client = _demo_client(tmp_path)

    sea_level = client.post(
        "/api/queries",
        json={
            "question": "How many grid cells have unassessed Sea Level Rise in Bayview Harbor District?",
            "region": "Bayview Harbor District",
            "scope": "selected_region",
        },
    )
    assert sea_level.status_code == 200
    sea_answer = sea_level.json()["answer"]
    assert "unassessed" in sea_answer.lower()
    _assert_no_korean(sea_answer)

    ranking = client.post(
        "/api/queries",
        json={
            "question": "Rank high-risk neighborhoods in Bayview Harbor District",
            "region": "Bayview Harbor District",
            "scope": "selected_region",
        },
    )
    assert ranking.status_code == 200
    rank_answer = ranking.json()["answer"]
    assert "highest high-risk" in rank_answer.lower()
    _assert_no_korean(rank_answer)


def test_demo_mode_ndjson_query_and_conversation_persist_under_artifact_root(tmp_path: Path):
    client = _demo_client(tmp_path)

    with client.stream(
        "POST",
        "/api/queries",
        headers={"accept": "application/x-ndjson"},
        json={
            "question": "Show unassessed Sea Level Rise cells in Bayview Harbor District",
            "region": "Bayview Harbor District",
            "scope": "selected_region",
        },
    ) as response:
        lines = [line for line in response.iter_lines() if line]

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/x-ndjson")
    events = [json.loads(line) for line in lines]
    assert events[0]["type"] == "status"
    _assert_no_korean(events[0]["message"])
    assert events[-1]["type"] == "result"
    assert events[-1]["data"]["grounded"] is True
    assert "unassessed" in events[-1]["data"]["answer"].lower()
    _assert_no_korean(events[-1]["data"]["answer"])

    save_resp = client.put(
        "/api/conversations/demo-session-1",
        json={
            "title": "Harbor District Sea Level Rise Demo",
            "region": "Bayview Harbor District",
            "messages": [
                {"role": "user", "content": "Show unassessed Sea Level Rise cells"},
                {"role": "assistant", "content": events[-1]["data"]["answer"]},
            ],
            "analysis_context": {
                "region": "Bayview Harbor District",
                "grades": [],
                "comparison_regions": [],
            },
            "materials": [],
        },
    )
    assert save_resp.status_code == 200
    assert client.get("/api/conversations").json()[0]["id"] == "demo-session-1"
    assert (tmp_path / "history.json").is_file()
    assert (tmp_path / "conversations.json").is_file()
