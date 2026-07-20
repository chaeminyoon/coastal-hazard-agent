from pathlib import Path

from coastal_web.database import create_database_engine, metadata
from coastal_web.repositories import ReportJobRepository, UserRepository


class WorkerGraph:
    def stream(self, state, stream_mode="updates"):
        assert stream_mode == "updates"
        yield {"ingest": {"stats": {"grid_count": 443}}}
        report = Path(state["report_dir"]) / "report.md"
        report.write_text("# 보고서", encoding="utf-8")
        yield {"compose": {"report_md_path": str(report)}}


def _repository():
    engine = create_database_engine("sqlite+pysqlite:///:memory:")
    metadata.create_all(engine)
    user = UserRepository(engine).create("worker-user", "hash")
    return ReportJobRepository(engine), user


def test_report_worker_persists_engine_progress(tmp_path):
    from coastal_web.report_queue import ReportWorker
    from coastal_web.services import ReportManager

    jobs, user = _repository()
    jobs.create(
        user["id"],
        "job-1",
        region="부산광역시 수영구",
        options={"region": "부산광역시 수영구", "make_hwpx": False},
        materials=[],
    )
    worker = ReportWorker(
        jobs,
        output_root=tmp_path / "jobs",
        spatial_export_root=tmp_path / "maps",
        manager_factory=lambda **options: ReportManager(
            graph_factory=WorkerGraph,
            **options,
        ),
    )

    worker.run("job-1")
    restored = jobs.get(user["id"], "job-1")

    assert restored["status"] == "completed"
    assert restored["progress"] == 7
    assert restored["result"]["stats"]["grid_count"] == 443
    assert Path(restored["result"]["report_md_path"]).is_file()


def test_report_queue_uses_report_id_as_rq_job_id():
    from coastal_web.report_queue import ReportQueue

    calls = []

    class FakeQueue:
        def enqueue(self, function, *args, **kwargs):
            calls.append((function, args, kwargs))
            return type("Job", (), {"id": kwargs["job_id"]})()

    queue = ReportQueue(queue=FakeQueue())

    queued = queue.enqueue(
        "job-1",
    )

    assert queued == {"job_id": "job-1", "status": "queued"}
    assert calls[0][2]["job_id"] == "job-1"
    assert calls[0][1] == ("job-1",)
    assert "postgresql://" not in repr(calls[0])


def test_report_dispatcher_persists_before_enqueueing():
    from coastal_web.report_queue import ReportDispatcher

    jobs, user = _repository()

    class FakeQueue:
        def __init__(self):
            self.enqueued = []

        def enqueue(self, job_id, **options):
            self.enqueued.append((job_id, options))
            return {"job_id": job_id, "status": "queued"}

    queue = FakeQueue()
    dispatcher = ReportDispatcher(
        jobs,
        queue,
    )

    created = dispatcher.submit(
        user["id"],
        {
            "region": "부산광역시 수영구",
            "use_llm": True,
            "materials": [{"question": "위험지역은?", "answer": "남천동"}],
        },
    )

    assert jobs.get(user["id"], created["job_id"])["status"] == "queued"
    assert jobs.materials(created["job_id"])[0]["answer"] == "남천동"
    assert queue.enqueued[0][0] == created["job_id"]


def test_report_dispatcher_marks_job_failed_when_enqueue_fails():
    from coastal_web.report_queue import ReportDispatcher

    jobs, user = _repository()

    class FailingQueue:
        job_id = None

        def enqueue(self, job_id):
            self.job_id = job_id
            raise ConnectionError("redis unavailable")

    queue = FailingQueue()
    dispatcher = ReportDispatcher(jobs, queue)

    try:
        dispatcher.submit(user["id"], {"region": None, "materials": []})
    except ConnectionError:
        pass
    else:
        raise AssertionError("queue failure should be propagated")

    saved = jobs.get(user["id"], queue.job_id)
    assert saved["status"] == "failed"
    assert saved["errors"] == ["redis unavailable"]


def test_report_dispatcher_cancels_and_retries_owner_job():
    from coastal_web.report_queue import ReportDispatcher

    jobs, user = _repository()

    class FakeQueue:
        def __init__(self):
            self.cancelled = []
            self.enqueued = []

        def enqueue(self, job_id, **options):
            self.enqueued.append(job_id)
            return {"job_id": job_id, "status": "queued"}

        def cancel(self, job_id):
            self.cancelled.append(job_id)
            return True

    queue = FakeQueue()
    dispatcher = ReportDispatcher(
        jobs,
        queue,
    )
    created = dispatcher.submit(user["id"], {"region": None, "materials": []})

    assert dispatcher.cancel(user["id"], created["job_id"]) is True
    assert queue.cancelled == [created["job_id"]]
    jobs.update(
        created["job_id"],
        status="cancelled",
        stage=None,
        progress=0,
        result={},
        errors=[],
    )
    retried = dispatcher.retry(user["id"], created["job_id"])

    assert retried["job_id"] != created["job_id"]
    assert jobs.get(user["id"], retried["job_id"])["status"] == "queued"


def test_report_dispatcher_persists_api_side_report_edits():
    from coastal_web.report_queue import ReportDispatcher

    jobs, user = _repository()
    jobs.create(user["id"], "job-1", region=None, options={}, materials=[])
    dispatcher = ReportDispatcher(jobs, queue=object())

    dispatcher.persist({
        "job_id": "job-1",
        "status": "completed",
        "stage": "convert",
        "progress": 7,
        "result": {"report_md_path": "/artifacts/report_v2.md", "revision_count": 1},
        "errors": [],
    })

    restored = jobs.get(user["id"], "job-1")
    assert restored["result"]["revision_count"] == 1
