# syntax=mirror.gcr.io/docker/dockerfile:1
# Base images come from mirror.gcr.io (Docker Hub official images) to avoid Docker Hub pull rate limits in CI.
FROM mirror.gcr.io/library/python:3.13.18-slim-trixie AS build
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /build
COPY services/api/requirements.txt .
RUN python -m venv /opt/venv && /opt/venv/bin/pip install -r requirements.txt

FROM mirror.gcr.io/library/python:3.13.18-slim-trixie AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PATH=/opt/venv/bin:$PATH \
    VB_STORAGE_DIR=/var/lib/visabridge/storage
RUN groupadd --system --gid 10001 vb && useradd --system --uid 10001 --gid vb --no-create-home --shell /usr/sbin/nologin vb \
    && mkdir -p /var/lib/visabridge/storage && chown -R vb:vb /var/lib/visabridge
COPY --from=build /opt/venv /opt/venv
WORKDIR /app
COPY --chown=root:root services/api/alembic.ini ./
COPY --chown=root:root services/api/migrations ./migrations
COPY --chown=root:root services/api/app ./app
COPY --chown=root:root policies ./policies
ARG RELEASE_VERSION=dev
ARG GIT_COMMIT=unknown
ENV VB_RELEASE_VERSION=$RELEASE_VERSION VB_GIT_COMMIT=$GIT_COMMIT
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health/live',timeout=2).status==200 else 1)"
# uvicorn handles SIGTERM gracefully; worker/scheduler override the command.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--proxy-headers", "--timeout-graceful-shutdown", "20"]
