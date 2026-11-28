"""Entry point:  uvicorn securespec.service.main:app --host 0.0.0.0 --port 8000"""
from securespec.config import settings
from securespec.service import db
from securespec.service.api import create_app
from securespec.service.settings import ServiceSettings
from securespec.service.worker import CeleryDispatcher

app = create_app(ServiceSettings(), db.make_engine(settings.database_url), CeleryDispatcher())
