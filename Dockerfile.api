# One image for the API and the Celery worker. Semgrep lives in its own virtualenv (/opt/semgrep) so its pinned
# dependencies can never conflict with the service's. The service calls /opt/semgrep/bin/semgrep by absolute path.
ARG PYTHON_VERSION=3.14
FROM python:${PYTHON_VERSION}-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

COPY requirements-semgrep.txt .
RUN python -m venv /opt/semgrep && /opt/semgrep/bin/pip install -r requirements-semgrep.txt

# CPU-only PyTorch first: the default Linux wheel drags in several GB of CUDA libraries that a CPU container never uses.
# sentence-transformers then sees torch as already installed and does not fetch the GPU build.
RUN pip install torch --index-url https://download.pytorch.org/whl/cpu

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY securespec ./securespec
COPY scripts ./scripts
COPY alembic.ini ./alembic.ini
COPY migrations ./migrations
COPY data/asvs_tagged.jsonl ./data/asvs_tagged.jsonl

# Run as a normal user. The rest of data/ (embedding cache) is mounted at run time, see docker-compose.yml.
# /home/app/.cache/huggingface must exist and belong to `app` BEFORE compose mounts the hfcache volume on it: a new named volume
# copies the ownership of the image's directory, otherwise it is created root-owned and the model download fails (PermissionError).
RUN useradd --create-home app && mkdir -p /app/data /home/app/.cache/huggingface && chown -R app /app /home/app
USER app

ENV SEMGREP_BIN=/opt/semgrep/bin/semgrep
EXPOSE 8000
CMD ["uvicorn", "securespec.service.main:app", "--host", "0.0.0.0", "--port", "8000"]
