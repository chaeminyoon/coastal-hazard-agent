import importlib.util
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

WEB_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WEB_ROOT / "backend"))

try:
    API_SPEC = importlib.util.find_spec("coastal_web.api")
except ModuleNotFoundError:
    API_SPEC = None
create_app = None
if API_SPEC is not None:
    from coastal_web.api import create_app  # noqa: E402


def test_api_module_exists():
    assert API_SPEC is not None


class FakeQueryService:
    def regions(self):
        return [
            {"name": "부산광역시", "districts": ["수영구", "해운대구"]},
            {"name": "전라남도", "districts": ["여수시"]},
        ]

    def ask(
        self,
        question,
        region=None,
        scope="selected_region",
        history=None,
        analysis_context=None,
    ):
        return {
            "question": question,
            "region": region,
            "history": history,
            "analysis_context": analysis_context,
            "answer": "남천2동의 고위험 비율은 21.4%다.",
            "queries": ["SELECT 21.4 AS high_pct"],
            "results": [
                {"columns": ["지역", "고위험비율"], "rows": [["남천2동", 21.4]]}
            ],
            "grounded": True,
        }

    def compare(self, regions):
        return {
            "regions": regions,
            "summary": [{
                "region": regions[0], "grid_count": 443, "avg_grade": 3.12,
                "high_risk_count": 56, "high_risk_pct": 12.6,
            }],
            "distribution": {regions[0]: [{"grade": "5", "count": 13, "pct": 2.9}]},
            "queries": ["SELECT comparison"],
            "results": [],
            "answer": "수영구의 고위험 비율이 더 높습니다.",
            "grounded": True,
        }


class FakeReportManager:
    def create(self, options):
        assert options["region"] == "부산광역시 수영구"
        return {"job_id": "job-1", "status": "queued"}

    def get(self, job_id):
        if job_id == "job-complete":
            return {
                "job_id": job_id,
                "status": "completed",
                "stage": "convert",
                "progress": 7,
                "result": {},
                "errors": [],
            }
        if job_id != "job-1":
            return None
        return {
            "job_id": job_id,
            "status": "running",
            "stage": "analyze",
            "progress": 2,
            "result": {},
            "errors": [],
        }

    def events(self, job_id):
        if job_id != "job-complete":
            return []
        return [
            {"index": 0, "type": "stage_completed", "stage": "analyze", "data": {}},
            {"index": 1, "type": "job_completed", "stage": "completed", "data": {}},
        ]

    def revise(self, job_id, section, instruction):
        if job_id != "job-complete":
            raise KeyError(job_id)
        return {"revision": 1, "section": section, "instruction": instruction}

    def save_content(self, job_id, markdown):
        if job_id != "job-complete":
            raise KeyError(job_id)
        return {
            "revision": 1,
            "mode": "direct_edit",
            "report_md_path": "report_v2.md",
            "markdown": markdown,
        }

    def provenance(self, job_id, evidence_id=None):
        if job_id != "job-complete":
            raise KeyError(job_id)
        item = {
            "id": "s1",
            "sentence": "평가 대상 격자는 총 443개이다.",
            "grounded": True,
            "stats": [{"path": "데이터개요.총 격자 수", "value": 443}],
            "gpkg_fields": ["FTR_IDN"],
            "queries": [],
        }
        return item if evidence_id else [item]


class FakeSpatialService:
    def metadata(self, region):
        return {
            "id": "risk_grid",
            "name": "연안재해 위험 격자",
            "feature_count": 443,
            "geometry_type": "Polygon",
            "source_crs": "EPSG:5179",
            "grade_counts": {"4": 32, "5": 11},
            "metrics": [{
                "id": "overall", "label": "종합 위험", "group": "종합",
                "grade_column": "위험성지수_등급", "grade_counts": {"4": 32, "5": 11},
            }],
        }

    def features(self, region, grades=None, limit=2000, focus_names=None, metric="overall"):
        return {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [[[129.1, 35.1], [129.2, 35.1], [129.1, 35.1]]],
                    },
                    "properties": {"FTR_IDN": "G1", "위험성지수_등급": "5"},
                }
            ],
            "metadata": {"count": 1, "truncated": False},
        }


class FakeMcpAnalysisService:
    def __init__(self, asset_path=None):
        self.request = None
        self.asset_path = asset_path

    def analyze(self, question, columns, rows):
        self.request = {"question": question, "columns": columns, "rows": rows}
        return {
            "analysis_id": "analysis-1",
            "chart": "bar",
            "columns": columns,
            "reason": "지역별 값을 비교하기 적합합니다.",
            "chart_url": "/api/mcp/analyses/analysis-1/assets/chart.png",
            "tool_calls": ["recommend_visualizations", "plot_auto"],
            "tools_available": 60,
        }

    def asset(self, analysis_id, name):
        if analysis_id == "analysis-1" and name == "chart.png":
            return self.asset_path
        return None


class FakeHistoryService:
    def __init__(self):
        self.entries = []
        self.updated = []
        self.conversations = {}

    def record(self, **entry):
        saved = {"id": f"history-{len(self.entries) + 1}", **entry}
        self.entries.insert(0, saved)
        return saved

    def list(self, limit=100):
        return self.entries[:limit]

    def update_report(self, job_id, status, summary=""):
        self.updated.append({"job_id": job_id, "status": status, "summary": summary})

    def save_conversation(self, conversation_id, **payload):
        saved = {"id": conversation_id, **payload, "created_at": "2026-07-14T10:00:00+00:00", "updated_at": "2026-07-14T10:01:00+00:00"}
        self.conversations[conversation_id] = saved
        return saved

    def list_conversations(self, limit=100):
        return [
            {
                "id": item["id"],
                "title": item["title"],
                "region": item["region"],
                "summary": item["messages"][-1].get("text", ""),
                "message_count": len(item["messages"]),
                "created_at": item["created_at"],
                "updated_at": item["updated_at"],
            }
            for item in self.conversations.values()
        ][:limit]

    def get_conversation(self, conversation_id):
        return self.conversations.get(conversation_id)

    def delete_conversation(self, conversation_id):
        return self.conversations.pop(conversation_id, None) is not None


def _client(report_manager=None, spatial_service=None, mcp_service=None, history_service=None):
    return TestClient(
        create_app(
            query_service=FakeQueryService(),
            report_manager=report_manager or FakeReportManager(),
            spatial_service=spatial_service or FakeSpatialService(),
            mcp_service=mcp_service or FakeMcpAnalysisService(),
            history_service=history_service or FakeHistoryService(),
        )
    )


@pytest.mark.skipif(API_SPEC is None, reason="API module not implemented yet")
def test_regions_endpoint_returns_hierarchy():
    response = _client().get("/api/regions")

    assert response.status_code == 200
    assert response.json()[0] == {
        "name": "부산광역시",
        "districts": ["수영구", "해운대구"],
    }


@pytest.mark.skipif(API_SPEC is None, reason="API module not implemented yet")
def test_query_endpoint_returns_grounded_answer_and_result_table():
    response = _client().post(
        "/api/queries",
        json={
            "region": "부산광역시 수영구",
            "scope": "selected_region",
            "question": "고위험 비율이 가장 높은 읍면동은?",
            "history": [
                {"role": "user", "content": "4·5등급 현황을 알려줘"},
                {"role": "assistant", "content": "고위험 격자를 조회했습니다."},
            ],
            "analysis_context": {
                "region": "부산광역시 수영구",
                "grades": ["5"],
                "comparison_regions": ["부산광역시 해운대구"],
            },
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["grounded"] is True
    assert body["results"][0]["rows"] == [["남천2동", 21.4]]
    assert body["queries"] == ["SELECT 21.4 AS high_pct"]
    assert body["history"][0]["content"] == "4·5등급 현황을 알려줘"
    assert body["analysis_context"]["grades"] == ["5"]


def test_query_is_recorded_and_returned_by_analysis_history_endpoint():
    history = FakeHistoryService()
    client = _client(history_service=history)

    client.post(
        "/api/queries",
        json={
            "region": "부산광역시 수영구",
            "scope": "selected_region",
            "question": "고위험 비율이 가장 높은 지역은?",
        },
    )
    response = client.get("/api/history")

    assert response.status_code == 200
    assert response.json()[0] == {
        "id": "history-1",
        "kind": "query",
        "title": "고위험 비율이 가장 높은 지역은?",
        "region": "부산광역시 수영구",
        "status": "completed",
        "summary": "남천2동의 고위험 비율은 21.4%다.",
        "query_count": 1,
    }


def test_conversation_endpoints_save_list_and_restore_full_session():
    client = _client(history_service=FakeHistoryService())
    payload = {
        "title": "수영구 고위험 지역을 알려줘",
        "region": "부산광역시 수영구",
        "messages": [
            {"id": "m1", "role": "user", "kind": "text", "text": "수영구 고위험 지역을 알려줘"},
            {"id": "m2", "role": "assistant", "kind": "text", "text": "남천2동이 가장 높습니다."},
        ],
        "analysis_context": {"region": "부산광역시 수영구", "grades": ["5"], "comparison_regions": []},
        "materials": [],
    }

    saved = client.put("/api/conversations/session-1", json=payload)
    listed = client.get("/api/conversations")
    restored = client.get("/api/conversations/session-1")

    assert saved.status_code == 200
    assert listed.json()[0]["message_count"] == 2
    assert restored.json()["messages"] == payload["messages"]
    assert restored.json()["analysis_context"]["grades"] == ["5"]


def test_conversation_endpoint_deletes_saved_session():
    client = _client(history_service=FakeHistoryService())
    payload = {
        "title": "수영구 고위험 지역",
        "region": "부산광역시 수영구",
        "messages": [{"id": "m1", "role": "user", "kind": "text", "text": "질문"}],
        "analysis_context": {"region": "부산광역시 수영구", "grades": [], "comparison_regions": []},
        "materials": [],
    }
    client.put("/api/conversations/session-1", json=payload)

    deleted = client.delete("/api/conversations/session-1")
    missing = client.get("/api/conversations/session-1")

    assert deleted.status_code == 200
    assert deleted.json() == {"id": "session-1", "deleted": True}
    assert missing.status_code == 404


def test_spatial_endpoints_return_layer_metadata_and_filtered_geojson():
    client = _client()

    layer = client.get(
        "/api/spatial/layer",
        params={"region": "부산광역시 수영구"},
    )
    features = client.get(
        "/api/spatial/features",
        params={"region": "부산광역시 수영구", "grades": "4,5"},
    )

    assert layer.status_code == 200
    assert layer.json()["feature_count"] == 443
    assert features.status_code == 200
    assert features.json()["type"] == "FeatureCollection"
    assert features.json()["features"][0]["properties"]["위험성지수_등급"] == "5"


def test_spatial_features_endpoint_passes_sentence_focus_names():
    class FocusSpatialService(FakeSpatialService):
        def __init__(self):
            self.focus_names = None

        def features(self, region, grades=None, limit=2000, focus_names=None, metric="overall"):
            self.focus_names = focus_names
            return super().features(region, grades, limit, focus_names, metric)

    service = FocusSpatialService()
    response = _client(spatial_service=service).get(
        "/api/spatial/features",
        params={"region": "부산광역시 수영구", "focus": "남천2동,민락동"},
    )

    assert response.status_code == 200
    assert service.focus_names == ["남천2동", "민락동"]


def test_spatial_features_endpoint_passes_selected_factor_metric():
    class MetricSpatialService(FakeSpatialService):
        def __init__(self):
            self.metric = None

        def features(self, region, grades=None, limit=2000, focus_names=None, metric="overall"):
            self.metric = metric
            return super().features(region, grades, limit, focus_names, metric)

    service = MetricSpatialService()
    response = _client(spatial_service=service).get(
        "/api/spatial/features",
        params={"region": "부산광역시 수영구", "grades": "4", "metric": "강풍"},
    )

    assert response.status_code == 200
    assert service.metric == "강풍"


def test_spatial_export_endpoint_creates_and_serves_a_png(tmp_path):
    image = tmp_path / "map-1.png"
    image.write_bytes(b"png-image")

    class ExportSpatialService(FakeSpatialService):
        def __init__(self):
            self.request = None

        def export_map(self, region, metric="overall", grades=None, focus_names=None):
            self.request = {
                "region": region,
                "metric": metric,
                "grades": grades,
                "focus_names": focus_names,
            }
            return {
                "image_id": "map-1",
                "filename": "부산광역시_수영구_파랑_4등급.png",
                "caption": "부산광역시 수영구 파랑 4등급 공간분석",
                "region": region,
                "metric": metric,
                "grades": grades,
                "feature_count": 32,
            }

        def export_asset(self, image_id):
            return image if image_id == "map-1" else None

    service = ExportSpatialService()
    client = _client(spatial_service=service)
    created = client.post("/api/spatial/exports", json={
        "region": "부산광역시 수영구",
        "metric": "파랑",
        "grades": ["4"],
        "focus_names": ["남천1동"],
    })
    downloaded = client.get("/api/spatial/exports/map-1/download")

    assert created.status_code == 201
    assert created.json()["image_url"] == "/api/spatial/exports/map-1"
    assert created.json()["download_url"] == "/api/spatial/exports/map-1/download"
    assert service.request == {
        "region": "부산광역시 수영구",
        "metric": "파랑",
        "grades": ["4"],
        "focus_names": ["남천1동"],
    }
    assert downloaded.status_code == 200
    assert downloaded.content == b"png-image"


def test_spatial_annotation_endpoint_passes_uploaded_shapefile_parts():
    class AnnotationSpatialService(FakeSpatialService):
        def __init__(self):
            self.files = None

        def import_annotation(self, files):
            self.files = files
            return {
                "id": "layer-1",
                "name": "district",
                "feature_count": 1,
                "geometry_type": "Polygon",
                "source_crs": "EPSG:5179",
                "display_crs": "EPSG:4326",
                "columns": ["지역명"],
                "suggested_label_field": "지역명",
                "geojson": {"type": "FeatureCollection", "features": []},
            }

    service = AnnotationSpatialService()
    response = _client(spatial_service=service).post(
        "/api/spatial/annotations",
        files=[
            ("files", ("district.shp", b"shp", "application/octet-stream")),
            ("files", ("district.dbf", b"dbf", "application/octet-stream")),
            ("files", ("district.prj", b"prj", "text/plain")),
        ],
    )

    assert response.status_code == 201
    assert service.files == [
        ("district.shp", b"shp"),
        ("district.dbf", b"dbf"),
        ("district.prj", b"prj"),
    ]


def test_comparison_endpoint_returns_deterministic_duckdb_result():
    response = _client().post(
        "/api/comparisons",
        json={"regions": ["부산광역시 수영구", "부산광역시 해운대구"]},
    )

    assert response.status_code == 200
    assert response.json()["grounded"] is True
    assert response.json()["summary"][0]["high_risk_pct"] == 12.6


def test_mcp_analysis_endpoint_delegates_duckdb_result_table():
    service = FakeMcpAnalysisService()
    response = _client(mcp_service=service).post(
        "/api/mcp/analyze",
        json={
            "question": "지역별 위험도를 고급 분석해줘",
            "columns": ["지역", "위험도"],
            "rows": [["수영구", 72.5], ["해운대구", 64.1]],
        },
    )

    assert response.status_code == 200
    assert response.json()["tools_available"] == 60
    assert service.request["columns"] == ["지역", "위험도"]


def test_mcp_analysis_asset_endpoint_serves_generated_chart(tmp_path):
    chart = tmp_path / "chart.png"
    chart.write_bytes(b"png")
    response = _client(mcp_service=FakeMcpAnalysisService(chart)).get(
        "/api/mcp/analyses/analysis-1/assets/chart.png"
    )

    assert response.status_code == 200
    assert response.content == b"png"


@pytest.mark.skipif(API_SPEC is None, reason="API module not implemented yet")
def test_report_endpoint_creates_job_and_exposes_status():
    client = _client()
    created = client.post(
        "/api/reports",
        json={
            "region": "부산광역시 수영구",
            "use_llm": True,
            "use_judge": True,
            "make_hwpx": True,
        },
    )

    assert created.status_code == 202
    assert created.json() == {"job_id": "job-1", "status": "queued"}

    status = client.get("/api/reports/job-1")
    assert status.status_code == 200
    assert status.json()["stage"] == "analyze"


@pytest.mark.skipif(API_SPEC is None, reason="API module not implemented yet")
def test_unknown_job_returns_404():
    response = _client().get("/api/reports/missing")

    assert response.status_code == 404


def test_report_revision_endpoint_rewrites_one_section():
    response = _client().post(
        "/api/reports/job-complete/revisions",
        json={"section": "정책 제언", "instruction": "간결하게 수정해줘"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "revision": 1,
        "section": "정책 제언",
        "instruction": "간결하게 수정해줘",
    }


def test_report_content_endpoint_saves_direct_markdown_edit():
    response = _client().put(
        "/api/reports/job-complete/content",
        json={"markdown": "# 보고서\n\n웹에서 직접 수정한 본문"},
    )

    assert response.status_code == 200
    assert response.json()["mode"] == "direct_edit"
    assert response.json()["markdown"] == "# 보고서\n\n웹에서 직접 수정한 본문"


def test_report_provenance_endpoints_return_sentence_evidence():
    client = _client()

    index = client.get("/api/reports/job-complete/provenance")
    detail = client.get("/api/reports/job-complete/provenance/s1")

    assert index.status_code == 200
    assert index.json()[0]["sentence"] == "평가 대상 격자는 총 443개이다."
    assert detail.status_code == 200
    assert detail.json()["stats"][0]["path"] == "데이터개요.총 격자 수"


def test_report_events_stream_as_server_sent_events():
    response = _client().get("/api/reports/job-complete/events")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert 'event: stage_completed' in response.text
    assert '"stage": "analyze"' in response.text
    assert 'event: job_completed' in response.text


def test_report_preview_and_download_use_job_files(tmp_path):
    class FileManager(FakeReportManager):
        def __init__(self):
            self.md = tmp_path / "report.md"
            self.hwpx = tmp_path / "report.hwpx"
            self.md.write_text(
                "# 수영구 보고서\n\n![위험도](..\\figures\\risk_map.png)",
                encoding="utf-8",
            )
            self.hwpx.write_bytes(b"hwpx")

        def file(self, job_id, kind):
            if job_id != "job-complete":
                return None
            return {"md": self.md, "hwpx": self.hwpx}.get(kind)

    client = _client(FileManager())

    preview = client.get("/api/reports/job-complete/preview")
    content = client.get("/api/reports/job-complete/content")
    download = client.get("/api/reports/job-complete/download/hwpx")

    assert preview.status_code == 200
    assert preview.json() == {
        "markdown": (
            "# 수영구 보고서\n\n"
            "![위험도](/api/reports/job-complete/assets/risk_map.png)"
        )
    }
    assert content.status_code == 200
    assert content.json() == {
        "markdown": "# 수영구 보고서\n\n![위험도](..\\figures\\risk_map.png)"
    }
    assert download.status_code == 200
    assert download.content == b"hwpx"
    assert "attachment" in download.headers["content-disposition"]


def test_built_frontend_is_served_from_root():
    response = _client().get("/")

    assert response.status_code == 200
    assert "연안 인텔리전스 스튜디오" in response.text
