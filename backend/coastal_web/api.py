import asyncio
import json
import re
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, File, HTTPException, Query, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field


class ChatHistoryItem(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=2000)


class AnalysisContextRequest(BaseModel):
    region: str | None = Field(default=None, max_length=100)
    grades: list[Literal["1", "2", "3", "4", "5"]] = Field(
        default_factory=list,
        max_length=5,
    )
    comparison_regions: list[str] = Field(default_factory=list, max_length=5)


class QueryRequest(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    region: str | None = None
    scope: Literal["selected_region", "national"] = "selected_region"
    history: list[ChatHistoryItem] = Field(default_factory=list, max_length=8)
    analysis_context: AnalysisContextRequest | None = None


class ComparisonRequest(BaseModel):
    regions: list[str] = Field(min_length=2, max_length=4)


class McpAnalysisRequest(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    columns: list[str] = Field(min_length=1, max_length=50)
    rows: list[list[Any]] = Field(min_length=1, max_length=2000)


class ReportResultTable(BaseModel):
    columns: list[str] = Field(max_length=50)
    rows: list[list[Any]] = Field(max_length=200)


class SpatialImageReference(BaseModel):
    image_id: str = Field(min_length=1, max_length=150, pattern=r"^[\w가-힣-]+$")
    filename: str = Field(min_length=1, max_length=180)
    caption: str = Field(min_length=1, max_length=300)


class ReportMaterial(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    answer: str = Field(min_length=1, max_length=5000)
    region: str | None = Field(default=None, max_length=100)
    queries: list[str] = Field(default_factory=list, max_length=10)
    results: list[ReportResultTable] = Field(default_factory=list, max_length=10)
    spatial_image: SpatialImageReference | None = None


class SpatialExportRequest(BaseModel):
    region: str = Field(min_length=2, max_length=100)
    metric: str = Field(default="overall", min_length=1, max_length=50)
    grades: list[Literal["1", "2", "3", "4", "5"]] = Field(
        default_factory=list,
        max_length=5,
    )
    focus_names: list[str] = Field(default_factory=list, max_length=50)


class ReportRequest(BaseModel):
    region: str | None = None
    use_llm: bool = True
    use_judge: bool = True
    make_hwpx: bool = True
    materials: list[ReportMaterial] = Field(default_factory=list, max_length=10)


class RevisionRequest(BaseModel):
    section: str = Field(min_length=2, max_length=150)
    instruction: str = Field(min_length=2, max_length=2000)


class ReportContentRequest(BaseModel):
    markdown: str = Field(min_length=1, max_length=500_000)


class ConversationRequest(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    region: str | None = Field(default=None, max_length=100)
    messages: list[dict[str, Any]] = Field(min_length=1, max_length=200)
    analysis_context: AnalysisContextRequest
    materials: list[dict[str, Any]] = Field(default_factory=list, max_length=10)


def _preview_markdown(markdown: str, job_id: str) -> str:
    pattern = r"(!\[[^\]]*\]\()\.\.[\\/]+figures[\\/]+([^\)\\/]+)(\))"
    return re.sub(
        pattern,
        lambda match: (
            f"{match.group(1)}/api/reports/{job_id}/assets/"
            f"{match.group(2)}{match.group(3)}"
        ),
        markdown,
    )


def create_app(
    query_service=None,
    report_manager=None,
    spatial_service=None,
    mcp_service=None,
    history_service=None,
) -> FastAPI:
    if (
        query_service is None
        or report_manager is None
        or spatial_service is None
        or mcp_service is None
        or history_service is None
    ):
        from .history import HistoryService
        from .mcp_analysis import McpAnalysisService
        from .services import QueryService, ReportManager, SpatialService

        query_service = query_service or QueryService()
        report_manager = report_manager or ReportManager()
        spatial_service = spatial_service or SpatialService()
        mcp_service = mcp_service or McpAnalysisService()
        history_service = history_service or HistoryService()
    app = FastAPI(title="연안재해 위험평가 에이전트", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.query_service = query_service
    app.state.report_manager = report_manager
    app.state.spatial_service = spatial_service
    app.state.mcp_service = mcp_service
    app.state.history_service = history_service

    @app.get("/api/regions")
    def regions():
        return app.state.query_service.regions()

    @app.post("/api/queries")
    def query(request: QueryRequest):
        result = app.state.query_service.ask(
            request.question,
            region=request.region,
            scope=request.scope,
            history=[item.model_dump() for item in request.history],
            analysis_context=(
                request.analysis_context.model_dump()
                if request.analysis_context
                else None
            ),
        )
        app.state.history_service.record(
            kind="query",
            title=request.question,
            region=request.region,
            status="completed",
            summary=result.get("answer", ""),
            query_count=len(result.get("queries") or []),
        )
        return result

    @app.post("/api/comparisons")
    def compare(request: ComparisonRequest):
        result = app.state.query_service.compare(request.regions)
        app.state.history_service.record(
            kind="comparison",
            title=f"{' · '.join(request.regions)} 지역 비교",
            region=request.regions[0],
            status="completed",
            summary=result.get("answer", ""),
            query_count=len(result.get("queries") or []),
        )
        return result

    @app.post("/api/mcp/analyze")
    def mcp_analyze(request: McpAnalysisRequest):
        try:
            result = app.state.mcp_service.analyze(
                request.question,
                request.columns,
                request.rows,
            )
            app.state.history_service.record(
                kind="mcp",
                title=request.question,
                region=None,
                status="completed",
                summary=result.get("reason", ""),
                query_count=0,
            )
            return result
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error))
        except RuntimeError as error:
            raise HTTPException(status_code=503, detail=str(error))

    @app.get("/api/mcp/analyses/{analysis_id}/assets/{name}")
    def mcp_analysis_asset(analysis_id: str, name: str):
        path = app.state.mcp_service.asset(analysis_id, name)
        if path is None:
            raise HTTPException(status_code=404, detail="MCP 분석 이미지를 찾을 수 없습니다.")
        return FileResponse(path)

    @app.get("/api/spatial/layer")
    def spatial_layer(region: str = Query(min_length=2, max_length=100)):
        return app.state.spatial_service.metadata(region)

    @app.get("/api/spatial/features")
    def spatial_features(
        region: str = Query(min_length=2, max_length=100),
        grades: str | None = Query(default=None, max_length=20),
        focus: str | None = Query(default=None, max_length=500),
        metric: str = Query(default="overall", min_length=1, max_length=50),
        limit: int = Query(default=2000, ge=1, le=5000),
    ):
        selected_grades = grades.split(",") if grades else None
        focus_names = focus.split(",") if focus else None
        try:
            return app.state.spatial_service.features(
                region,
                selected_grades,
                limit,
                focus_names,
                metric,
            )
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error))

    @app.post("/api/spatial/exports", status_code=status.HTTP_201_CREATED)
    def spatial_export(request: SpatialExportRequest):
        try:
            exported = app.state.spatial_service.export_map(
                request.region,
                request.metric,
                request.grades,
                request.focus_names,
            )
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error))
        image_id = exported["image_id"]
        return {
            **exported,
            "image_url": f"/api/spatial/exports/{image_id}",
            "download_url": f"/api/spatial/exports/{image_id}/download",
        }

    @app.post("/api/spatial/annotations", status_code=status.HTTP_201_CREATED)
    async def spatial_annotation(files: list[UploadFile] = File(...)):
        payload = []
        total_size = 0
        for uploaded in files:
            content = await uploaded.read()
            total_size += len(content)
            if total_size > 50 * 1024 * 1024:
                raise HTTPException(
                    status_code=413,
                    detail="업로드 파일은 합계 50MB 이하여야 합니다.",
                )
            payload.append((uploaded.filename or "", content))
        try:
            return app.state.spatial_service.import_annotation(payload)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error))

    @app.get("/api/spatial/exports/{image_id}")
    def spatial_export_image(image_id: str):
        path = app.state.spatial_service.export_asset(image_id)
        if path is None:
            raise HTTPException(status_code=404, detail="공간분석 이미지를 찾을 수 없습니다.")
        return FileResponse(path)

    @app.get("/api/spatial/exports/{image_id}/download")
    def spatial_export_download(image_id: str):
        path = app.state.spatial_service.export_asset(image_id)
        if path is None:
            raise HTTPException(status_code=404, detail="공간분석 이미지를 찾을 수 없습니다.")
        return FileResponse(path, filename=path.name)

    @app.post("/api/reports", status_code=status.HTTP_202_ACCEPTED)
    def create_report(request: ReportRequest):
        created = app.state.report_manager.create(request.model_dump())
        app.state.history_service.record(
            kind="report",
            title=f"{request.region or '전국'} 보고서 작성",
            region=request.region,
            status="running",
            job_id=created["job_id"],
        )
        return created

    @app.post("/api/reports/{job_id}/revisions")
    def revise_report(job_id: str, request: RevisionRequest):
        try:
            revision = app.state.report_manager.revise(
                job_id,
                request.section,
                request.instruction,
            )
            app.state.history_service.record(
                kind="report_edit",
                title=f"{request.section} 대화 수정",
                region=None,
                status="completed",
                summary=request.instruction,
                job_id=job_id,
            )
            return revision
        except KeyError:
            raise HTTPException(status_code=404, detail="작업을 찾을 수 없습니다.")
        except RuntimeError as error:
            raise HTTPException(status_code=409, detail=str(error))
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error))

    @app.put("/api/reports/{job_id}/content")
    def save_report_content(job_id: str, request: ReportContentRequest):
        try:
            revision = app.state.report_manager.save_content(job_id, request.markdown)
            app.state.history_service.record(
                kind="report_edit",
                title="보고서 직접 편집",
                region=None,
                status="completed",
                summary=f"v{revision['revision'] + 1} 저장",
                job_id=job_id,
            )
            return revision
        except KeyError:
            raise HTTPException(status_code=404, detail="작업을 찾을 수 없습니다.")
        except RuntimeError as error:
            raise HTTPException(status_code=409, detail=str(error))
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error))

    @app.get("/api/reports/{job_id}/content")
    def report_content(job_id: str):
        path = app.state.report_manager.file(job_id, "md")
        if path is None:
            raise HTTPException(status_code=404, detail="편집할 보고서가 없습니다.")
        return {"markdown": path.read_text(encoding="utf-8")}

    @app.get("/api/reports/{job_id}/provenance")
    def report_provenance(job_id: str):
        try:
            return app.state.report_manager.provenance(job_id)
        except KeyError:
            raise HTTPException(status_code=404, detail="작업을 찾을 수 없습니다.")
        except RuntimeError as error:
            raise HTTPException(status_code=409, detail=str(error))

    @app.get("/api/reports/{job_id}/provenance/{evidence_id}")
    def report_provenance_detail(job_id: str, evidence_id: str):
        try:
            return app.state.report_manager.provenance(job_id, evidence_id)
        except KeyError:
            raise HTTPException(status_code=404, detail="문장 근거를 찾을 수 없습니다.")
        except RuntimeError as error:
            raise HTTPException(status_code=409, detail=str(error))

    @app.get("/api/reports/{job_id}")
    def report_status(job_id: str):
        job = app.state.report_manager.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="작업을 찾을 수 없습니다.")
        if job["status"] in {"completed", "failed"}:
            summary = "보고서 작성 완료" if job["status"] == "completed" else "보고서 작성 실패"
            app.state.history_service.update_report(job_id, job["status"], summary)
        return job

    @app.get("/api/history")
    def analysis_history(limit: int = Query(default=100, ge=1, le=200)):
        return app.state.history_service.list(limit)

    @app.get("/api/conversations")
    def conversations(limit: int = Query(default=100, ge=1, le=200)):
        return app.state.history_service.list_conversations(limit)

    @app.get("/api/conversations/{conversation_id}")
    def conversation(conversation_id: str):
        saved = app.state.history_service.get_conversation(conversation_id)
        if saved is None:
            raise HTTPException(status_code=404, detail="대화 세션을 찾을 수 없습니다.")
        return saved

    @app.put("/api/conversations/{conversation_id}")
    def save_conversation(conversation_id: str, request: ConversationRequest):
        try:
            return app.state.history_service.save_conversation(
                conversation_id,
                **request.model_dump(),
            )
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error))

    @app.delete("/api/conversations/{conversation_id}")
    def delete_conversation(conversation_id: str):
        try:
            deleted = app.state.history_service.delete_conversation(conversation_id)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error))
        if not deleted:
            raise HTTPException(status_code=404, detail="대화 세션을 찾을 수 없습니다.")
        return {"id": conversation_id, "deleted": True}

    @app.get("/api/reports/{job_id}/events")
    def report_events(job_id: str, after: int = 0):
        if app.state.report_manager.get(job_id) is None:
            raise HTTPException(status_code=404, detail="작업을 찾을 수 없습니다.")

        async def event_stream():
            cursor = max(0, after)
            while True:
                events = app.state.report_manager.events(job_id)
                for event in events[cursor:]:
                    payload = json.dumps(event, ensure_ascii=False, default=str)
                    yield f"event: {event['type']}\ndata: {payload}\n\n"
                    cursor += 1
                job = app.state.report_manager.get(job_id)
                if job is None or job["status"] in {"completed", "failed"}:
                    break
                await asyncio.sleep(0.2)

        return StreamingResponse(event_stream(), media_type="text/event-stream")

    @app.get("/api/reports/{job_id}/preview")
    def report_preview(job_id: str):
        path = app.state.report_manager.file(job_id, "md")
        if path is None:
            raise HTTPException(status_code=404, detail="미리보기 파일이 없습니다.")
        markdown = path.read_text(encoding="utf-8")
        return {"markdown": _preview_markdown(markdown, job_id)}

    @app.get("/api/reports/{job_id}/download/{kind}")
    def report_download(job_id: str, kind: Literal["md", "hwpx"]):
        path = app.state.report_manager.file(job_id, kind)
        if path is None:
            raise HTTPException(status_code=404, detail="보고서 파일이 없습니다.")
        return FileResponse(path, filename=path.name)

    @app.get("/api/reports/{job_id}/assets/{name}")
    def report_asset(job_id: str, name: str):
        path = app.state.report_manager.asset(job_id, name)
        if path is None:
            raise HTTPException(status_code=404, detail="이미지 파일이 없습니다.")
        return FileResponse(path)

    frontend_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    if (frontend_dist / "index.html").is_file():
        app.mount("/assets", StaticFiles(directory=frontend_dist / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def frontend(path: str):
            if path.startswith("api/"):
                raise HTTPException(status_code=404, detail="API 경로를 찾을 수 없습니다.")
            candidate = (frontend_dist / path).resolve()
            if frontend_dist.resolve() in candidate.parents and candidate.is_file():
                return FileResponse(candidate)
            return FileResponse(frontend_dist / "index.html")

    return app
