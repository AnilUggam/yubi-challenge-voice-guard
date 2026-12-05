FROM python:3.11.11-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

RUN useradd --create-home --shell /bin/bash appuser

COPY requirements.lock ./
RUN python -m pip install --no-cache-dir "pip==24.3.1" \
    && python -m pip install --no-cache-dir --no-deps -r requirements.lock

COPY src/ ./src/
COPY tests/ ./tests/
COPY README.md SUBMISSION.md Makefile pyproject.toml ./

RUN chown -R appuser:appuser /app
USER appuser

CMD ["python", "-m", "src.main"]
