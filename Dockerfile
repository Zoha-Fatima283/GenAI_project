# One image for the API and the Celery worker (laptop deployment). The worker also runs Semgrep.
#
# PENDING: the team's Python version is not final (ZF is checking Semgrep on 3.14). This ARG is the ONLY place
# to change it for the container. Keep CI and the README in step with it.
ARG PYTHON_VERSION=3.14
FROM python:${PYTHON_VERSION}-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY securespec ./securespec
COPY scripts ./scripts

# Run as a normal user. data/ (ASVS files, embedding cache) is mounted at run time, see docker-compose.yml.
RUN useradd --create-home app && mkdir -p /app/data && chown -R app /app
USER app

EXPOSE 8000
CMD ["uvicorn", "securespec.service.main:app", "--host", "0.0.0.0", "--port", "8000"]
