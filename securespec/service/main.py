"""Entry point:  uvicorn securespec.service.main:app --host 0.0.0.0 --port 8000"""
from securespec.config import settings
from securespec.service import db
from securespec.service.api import create_app
from securespec.service.hardening import configure_logging
from securespec.service.jobs import make_github_client_factory
from securespec.service.settings import ServiceSettings
from securespec.service.worker import CeleryDispatcher

_svc = ServiceSettings()
configure_logging((settings.gemini_api_key.get_secret_value(), settings.github_token.get_secret_value(),
                   _svc.service_api_key.get_secret_value(), _svc.github_webhook_secret.get_secret_value()))
app = create_app(_svc, db.make_engine(settings.database_url), CeleryDispatcher(),
                 github_client_factory=make_github_client_factory(settings, _svc))
