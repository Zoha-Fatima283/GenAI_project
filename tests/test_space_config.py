"""The Hugging Face Space files (Dockerfile, start.sh, supervisord, nginx, README header) say what docs/deployment.md says. Offline: no Docker."""
import configparser
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPACE = ROOT / "deploy" / "space"


def test_dockerfile_is_the_space_image_and_holds_no_secret():
    d = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "EXPOSE 7860" in d and "USER user" in d and "useradd -m -u 1000 user" in d
    assert "deploy/space/start.sh" in d
    for secret in ("GEMINI_API_KEY", "SERVICE_API_KEY", "GITHUB_TOKEN", "GITHUB_WEBHOOK_SECRET", "PRIVATE_KEY"):
        assert not re.search(rf"^\s*(ENV|ARG)\s+{secret}\b", d, re.M), secret
    assert "COPY --chown=user .env" not in d and ".env " not in d.replace(".env.example", "")


def test_the_api_image_for_compose_was_renamed_and_compose_and_ci_follow():
    assert (ROOT / "Dockerfile.api").exists()
    assert "dockerfile: Dockerfile.api" in (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert "-f Dockerfile.api" in (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")


def test_supervisord_runs_the_five_processes_and_only_nginx_is_public():
    cp = configparser.RawConfigParser(strict=False)
    cp.read(SPACE / "supervisord.conf", encoding="utf-8")
    programs = {s.split(":", 1)[1]: cp[s] for s in cp.sections() if s.startswith("program:")}
    assert set(programs) == {"redis", "api", "worker", "ui", "nginx"}
    assert "--bind 127.0.0.1" in programs["redis"]["command"]
    assert "--host 127.0.0.1" in programs["api"]["command"] and "securespec.service.main:app" in programs["api"]["command"]
    assert "--server.address=127.0.0.1" in programs["ui"]["command"]
    assert programs["worker"]["command"].startswith("celery -A securespec.service.worker worker")
    assert cp["supervisord"]["nodaemon"] == "true"


def test_nginx_listens_on_7860_and_routes_health_webhook_and_ui():
    n = (SPACE / "nginx.conf").read_text(encoding="utf-8")
    assert "listen 7860;" in n
    assert re.search(r"location = /health \{\s*proxy_pass http://127\.0\.0\.1:8000/health;", n)
    assert re.search(r"location = /webhooks/github \{\s*proxy_pass http://127\.0\.0\.1:8000/webhooks/github;", n)
    assert "proxy_pass http://127.0.0.1:8501;" in n and "Upgrade $http_upgrade" in n
    assert "/tmp/nginx.pid" in n                                  # unprivileged user: no /var/run


def test_start_script_demands_the_secrets_and_never_prints_them():
    s = (SPACE / "start.sh").read_text(encoding="utf-8")
    assert "\r" not in s and s.startswith("#!/bin/sh")
    assert "GEMINI_API_KEY SERVICE_API_KEY" in s and "exit 1" in s
    assert "alembic upgrade head" in s and "exec supervisord" in s
    assert not re.search(r"echo[^\n]*\$\{?(GEMINI_API_KEY|SERVICE_API_KEY)", s)
    assert "DATABASE_URL" in s and "sqlite:///" in s


def test_readme_has_the_space_header():
    r = (ROOT / "README.md").read_text(encoding="utf-8")
    head = r.split("---", 2)[1]
    assert r.startswith("---\n") and "sdk: docker" in head and "app_port: 7860" in head and "title:" in head
