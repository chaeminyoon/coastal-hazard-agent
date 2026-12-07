import json
import sys
import time
from pathlib import Path

from fastapi.testclient import TestClient

WEB_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WEB_ROOT / "backend"))

from coastal_web.api import create_app  # noqa: E402
from coastal_web.config import Settings  # noqa: E402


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
    )
    return TestClient(create_app(settings=settings))


def test_demo_mode_health_and_regions(tmp_path: Path):
    client = _demo_client(tmp_path)

    ready = client.get("/health/ready")
    assert ready.status_code == 200
    assert ready.json()["status"] == "ok"
    assert ready.json()["checks"]["demo_mode"] is True

    regions = client.get("/api/regions")
    assert regions.status_code == 200
    assert regions.json() == [
        {"name": "가상광역시", "districts": ["등대구", "해안구"]},
    ]


def test_demo_mode_spatial_features_and_unassessed_metric(tmp_path: Path):
    client = _demo_client(tmp_path)

    layer = client.get("/api/spatial/layer", params={"region": "가상광역시 해안구"})
    assert layer.status_code == 200
    assert layer.json()["feature_count"] == 48

    features_resp = client.get(
        "/api/spatial/features",
        params={"region": "가상광역시 해안구", "metric": "해수면 상승"},
    )
    assert features_resp.status_code == 200
    features = features_resp.json()["features"]
    assert len(features) == 48

    grades = [feat["properties"].get("해수면 상승_등급") for feat in features]
    assert any(value is None for value in grades)
    assert any(value is not None for value in grades)


def test_demo_mode_selection_and_scoped_sql_query(tmp_path: Path):
    client = _demo_client(tmp_path)

    feat_resp = client.get(
        "/api/spatial/features",
        params={"region": "가상광역시 해안구"},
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
            "region": "가상광역시 해안구",
            "metric": "overall",
            "grades": [],
            "geometry": selection_geometry,
        },
    )
    assert sel_resp.status_code == 200
    assert sel_resp.json()["selected_ftr_ids"]

    query_resp = client.post(
        "/api/queries",
        json={
            "question": "선택한 영역의 위험도를 해안구 전체와 비교해줘",
            "region": "가상광역시 해안구",
            "scope": "selected_region",
            "analysis_context": {
                "region": "가상광역시 해안구",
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


def test_demo_mode_report_pipeline_and_provenance(tmp_path: Path):
    client = _demo_client(tmp_path)

    create_resp = client.post(
        "/api/reports",
        json={
            "region": "가상광역시 해안구",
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
    assert "가상광역시 해안구" in content_resp.json()["markdown"]

    prov_resp = client.get(f"/api/reports/{job_id}/provenance")
    assert prov_resp.status_code == 200
    grounded_entries = [entry for entry in prov_resp.json() if entry["grounded"]]
    assert grounded_entries
    grounded_with_queries = [entry for entry in grounded_entries if entry["queries"]]
    assert grounded_with_queries

    evidence_id = grounded_with_queries[0]["id"]
    detail_resp = client.get(f"/api/reports/{job_id}/provenance/{evidence_id}")
    assert detail_resp.status_code == 200
    detail_queries = detail_resp.json()["queries"]
    assert detail_queries
    assert "columns" in detail_queries[0]
    assert detail_queries[0]["rows"]
    assert "error" not in detail_queries[0]


def test_demo_mode_distinguishes_sea_level_and_ranking_queries(tmp_path: Path):
    client = _demo_client(tmp_path)

    sea_level = client.post(
        "/api/queries",
        json={
            "question": "가상광역시 해안구의 해수면 상승 미평가 격자 현황을 알려줘",
            "region": "가상광역시 해안구",
            "scope": "selected_region",
        },
    )
    assert sea_level.status_code == 200
    assert "미평가" in sea_level.json()["answer"]

    ranking = client.post(
        "/api/queries",
        json={
            "question": "가상광역시 해안구 고위험 읍면동 순위를 비교해줘",
            "region": "가상광역시 해안구",
            "scope": "selected_region",
        },
    )
    assert ranking.status_code == 200
    assert "고위험(4·5등급) 비율이 가장 높은 지역은" in ranking.json()["answer"]


def test_demo_mode_ndjson_query_and_conversation_persist_under_artifact_root(tmp_path: Path):
    client = _demo_client(tmp_path)

    with client.stream(
        "POST",
        "/api/queries",
        headers={"accept": "application/x-ndjson"},
        json={
            "question": "가상광역시 해안구의 해수면 상승 미평가 격자 현황을 알려줘",
            "region": "가상광역시 해안구",
            "scope": "selected_region",
        },
    ) as response:
        lines = [line for line in response.iter_lines() if line]

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/x-ndjson")
    events = [json.loads(line) for line in lines]
    assert events[0]["type"] == "status"
    assert events[-1]["type"] == "result"
    assert events[-1]["data"]["grounded"] is True
    assert "미평가" in events[-1]["data"]["answer"]

    save_resp = client.put(
        "/api/conversations/demo-session-1",
        json={
            "title": "해안구 해수면 상승 데모 세션",
            "region": "가상광역시 해안구",
            "messages": [
                {"role": "user", "content": "해수면 상승 미평가 격자를 알려줘"},
                {"role": "assistant", "content": events[-1]["data"]["answer"]},
            ],
            "analysis_context": {
                "region": "가상광역시 해안구",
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
