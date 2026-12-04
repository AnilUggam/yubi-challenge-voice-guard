FROM python:3.11.11-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

RUN useradd --create-home --shell /bin/bash appuser

COPY pyproject.toml ./
RUN pip install --no-cache-dir ".[dev]"

COPY src/ ./src/
COPY tests/ ./tests/
COPY README.md SUBMISSION.md Makefile ./

RUN chown -R appuser:appuser /app
USER appuser

CMD ["python", "-m", "src.main"]
