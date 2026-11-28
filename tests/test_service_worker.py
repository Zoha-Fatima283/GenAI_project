from fastapi.testclient import TestClient

from tests.test_service import CODE, DESC, Harness
from securespec.service.api import create_app


def test_celery_tasks_drive_the_whole_flow_when_run_eagerly(tmp_path, monkeypatch):
    import securespec.service.worker as w
    h = Harness(tmp_path)
    monkeypatch.setattr(w, "get_deps", lambda: h.deps)
    w.celery_app.conf.task_always_eager = True              # run tasks inline: no Redis needed
    try:
        c = TestClient(create_app(h.settings, h.engine, w.CeleryDispatcher()))
        run_id = c.post("/runs", json={"feature_description": DESC, "code": CODE}).json()["id"]
        assert c.get(f"/runs/{run_id}").json()["status"] == "awaiting_confirmation"
        assert c.post(f"/runs/{run_id}/confirm").status_code == 202
        v = c.get(f"/runs/{run_id}").json()
        assert v["status"] == "done" and len(v["results"]) == 2
    finally:
        w.celery_app.conf.task_always_eager = False


def test_tasks_are_registered_acks_late_and_have_time_limits():
    import securespec.service.worker as w
    assert {"securespec.derive_run", "securespec.verify_run"} <= set(w.celery_app.tasks)
    assert w.celery_app.conf.task_acks_late is True and w.celery_app.conf.worker_prefetch_multiplier == 1
    for name in ("securespec.derive_run", "securespec.verify_run"):
        t = w.celery_app.tasks[name]
        assert t.soft_time_limit and t.time_limit and t.time_limit > t.soft_time_limit
