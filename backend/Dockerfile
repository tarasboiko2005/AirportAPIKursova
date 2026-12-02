FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.10.9 /uv /bin/uv

WORKDIR /app
# The virtualenv created by uv is put first in PATH, so "uvicorn", "alembic" and "python" just work.
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1

# Dependencies first: this layer is rebuilt only when pyproject.toml or uv.lock change.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY alembic.ini ./
COPY migrations ./migrations
COPY src ./src
RUN uv sync --frozen --no-dev

EXPOSE 8000
CMD ["uvicorn", "airport.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
