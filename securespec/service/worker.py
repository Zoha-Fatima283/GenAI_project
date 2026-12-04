"""Celery worker. Start it with:  celery -A securespec.service.worker worker --loglevel=INFO --concurrency=2

Tasks are thin wrappers around jobs.run_derivation / jobs.run_verification. Results live in PostgreSQL, so Celery
keeps no result backend. acks_late + the status compare-and-set in jobs.py make redelivery safe: a task delivered
twice runs once. Time limits are set per task (every job has time limits, proposal section 4.1)."""
import logging
import types
from functools import lru_cache

from celery import Celery
from sqlalchemy.orm import sessionmaker

from securespec.config import settings as app_settings
from securespec.github_client import GitHubClient, build_token_provider, installation_id_from
from securespec.service import db, jobs
from securespec.service.settings import ServiceSettings

log = logging.getLogger("securespec.service")
svc = ServiceSettings()
from securespec.service.hardening import configure_logging  # noqa: E402

configure_logging((app_settings.gemini_api_key.get_secret_value(), app_settings.github_token.get_secret_value(),
                   svc.service_api_key.get_secret_value(), svc.github_webhook_secret.get_secret_value()))

celery_app = Celery("securespec", broker=app_settings.redis_url)
celery_app.conf.update(
    task_ignore_result=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    broker_connection_timeout=3,
    task_serializer="json",
    accept_content=["json"],
)


@lru_cache(maxsize=1)
def get_deps() -> jobs.Deps:
    """Built once per worker process: database, verifier, GitHub client factory."""
    engine = db.make_engine(app_settings.database_url)
    if svc.auto_create_tables:
        db.Base.metadata.create_all(engine)
    verifier, warning = jobs.load_verifier(svc.verifier)
    creds = types.SimpleNamespace(github_token=app_settings.github_token, github_app_id=svc.github_app_id,
                                  github_private_key_path=svc.github_private_key_path)
    return jobs.Deps(session_factory=sessionmaker(engine, expire_on_commit=False), settings=svc,
                     derive=jobs.default_derive, verifier=verifier, verifier_warning=warning,
                     github_client_factory=lambda: GitHubClient(build_token_provider(creds, installation_id_from(svc.github_installation_id))))


@celery_app.task(name="securespec.derive_run", soft_time_limit=int(svc.derive_timeout_s),
                 time_limit=int(svc.derive_timeout_s) + 30)
def derive_run(run_id: str) -> str:
    return jobs.run_derivation(get_deps(), run_id)


@celery_app.task(name="securespec.verify_run", soft_time_limit=int(svc.run_timeout_s) + 30,
                 time_limit=int(svc.run_timeout_s) + 90)
def verify_run(run_id: str) -> str:
    return jobs.run_verification(get_deps(), run_id)


class CeleryDispatcher:
    """What the API uses to start jobs. If the broker is down this raises and the API answers 503."""
    _RETRY = {"max_retries": 2, "interval_start": 0.2, "interval_step": 0.3}

    def derive(self, run_id: str) -> None:
        derive_run.apply_async(args=[run_id], retry=True, retry_policy=self._RETRY)

    def verify(self, run_id: str) -> None:
        verify_run.apply_async(args=[run_id], retry=True, retry_policy=self._RETRY)
