# syntax=docker/dockerfile:1
#
# Builds without internet when the inputs were prepared on this PC (update.bat does it):
#   - frontend/dist        screens built on Windows from frontend/node_modules
#   - vendor/wheels        Python packages from scripts/vendor_wheels.py (checked by hash)
# Missing or out-of-date inputs are downloaded instead (needs internet).

# --- 1. The React screens ---
FROM node:24-alpine AS frontend
WORKDIR /src
COPY frontend/ ./
RUN if [ -f dist/index.html ]; then \
      echo "Using the screens built on this PC (frontend/dist)"; \
    else \
      npm ci --no-audit --no-fund && npm run build; \
    fi

# --- 2. Python app that serves the API and the built screens ---
FROM python:3.13-slim AS app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    FRONTEND_DIST=/app/frontend_dist \
    TZ=Asia/Kolkata

# LibreOffice makes the PDFs (needs internet the first time). Carlito has Calibri's letter widths,
# so bills lay out the same as in Excel.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libreoffice-calc fonts-crosextra-carlito \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY backend/requirements.txt ./requirements.txt
RUN --mount=type=bind,source=vendor,target=/vendor \
    if [ -f /vendor/requirements.sha256 ] \
       && [ "$(tr -d ' \r\n' < /vendor/requirements.sha256)" = "$(sha256sum requirements.txt | cut -d' ' -f1)" ]; then \
      echo "Installing Python packages from vendor/wheels (no internet needed)"; \
      pip install --no-cache-dir --no-index --find-links=/vendor/wheels \
        --require-hashes -r /vendor/requirements-linux.txt; \
    else \
      echo "vendor/wheels missing or out of date: downloading from PyPI"; \
      pip install --no-cache-dir --require-hashes -r requirements.txt; \
    fi
COPY backend/ ./
COPY --from=frontend /src/dist ./frontend_dist

RUN useradd --create-home --uid 1000 app
USER app

EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=30s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/health', timeout=4)"

# Apply database migrations, then start the web server.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000"]
