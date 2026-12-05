# Hugging Face Space (Docker SDK): ONE container with Redis, the API, the Celery worker, the Streamlit interface and an nginx front on port 7860.
# supervisord runs them. Secrets are NOT in this file: they arrive as environment variables (Space secrets). See docs/deployment.md.
# The compose setup for a laptop or a VM uses Dockerfile.api and Dockerfile.ui instead.
ARG PYTHON_VERSION=3.14
FROM python:${PYTHON_VERSION}-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1

RUN apt-get update \
 && apt-get install -y --no-install-recommends redis-server nginx supervisor curl \
 && rm -rf /var/lib/apt/lists/*

# Spaces run the container as user id 1000.
RUN useradd -m -u 1000 user && mkdir -p /opt/semgrep /home/user/app/data /tmp/nginx && chown -R user /opt/semgrep /home/user /tmp/nginx
USER user
ENV HOME=/home/user PATH=/home/user/.local/bin:$PATH HF_HOME=/home/user/.cache/huggingface
WORKDIR /home/user/app

# Semgrep in its own virtualenv: its pinned dependencies conflict with the service's.
COPY --chown=user requirements-semgrep.txt .
RUN python -m venv /opt/semgrep && /opt/semgrep/bin/pip install -r requirements-semgrep.txt

# CPU-only PyTorch first (the default Linux wheel pulls several GB of CUDA libraries a CPU Space never uses).
RUN pip install --user torch --index-url https://download.pytorch.org/whl/cpu
COPY --chown=user requirements.txt requirements-ui.txt ./
RUN pip install --user -r requirements.txt -r requirements-ui.txt

COPY --chown=user securespec ./securespec
COPY --chown=user alembic.ini ./alembic.ini
COPY --chown=user migrations ./migrations
COPY --chown=user .streamlit ./.streamlit
COPY --chown=user data/asvs_tagged.jsonl ./data/asvs_tagged.jsonl
COPY --chown=user deploy/space ./deploy/space
RUN sed -i 's/\r$//' deploy/space/start.sh && chmod +x deploy/space/start.sh

# Download the embedding model and build the ASVS embedding cache now, so the first request does not wait for it.
RUN python -c "from securespec.derive import default_retriever; default_retriever()._doc_matrix()"

ENV SEMGREP_BIN=/opt/semgrep/bin/semgrep \
    ENVIRONMENT=production AUTO_CREATE_TABLES=false TRUST_PROXY_HEADERS=true \
    REDIS_URL=redis://127.0.0.1:6379/0 SHIPIT_API_URL=http://127.0.0.1:8000 \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false

EXPOSE 7860
HEALTHCHECK --interval=30s --timeout=5s --start-period=120s --retries=3 CMD curl -fsS http://127.0.0.1:7860/health || exit 1
CMD ["/home/user/app/deploy/space/start.sh"]
