# Public PSF-Reasoner workbench.
# This demo is an evidence-gated mechanism tool, not a binding-affinity predictor. Confidence is uncalibrated.
# This image serves the FastAPI workbench in src/psf_reasoner/api/.
# It is not cloud/Dockerfile (the optional cloud-compute sidecar).
# Do not bake PSF_ACCESS_TOKEN into the image. Pass it at runtime.

FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PSF_WORKBENCH_MODE=public \
    PSF_REQUIRE_ACCESS_TOKEN=1 \
    PSF_FIXTURES_DIR=/app/examples/data \
    PSF_RATE_LIMIT_PER_MINUTE=60 \
    PORT=8000

WORKDIR /app

RUN useradd --create-home --uid 10001 --shell /usr/sbin/nologin appuser

COPY pyproject.toml README.md ./
COPY src ./src
COPY examples/data/1sdt.cif examples/data/1sdv.cif ./examples/data/

RUN pip install --no-cache-dir . \
    && mkdir -p /app/.psf_uploads \
    && chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

# /health does not require the demo token, so a probe can run without it.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.environ.get('PORT','8000') + '/health')"

# Checks PSF_ACCESS_TOKEN, forces public mode, then runs uvicorn on 0.0.0.0.
ENTRYPOINT ["python", "-m", "psf_reasoner.api.serve"]
