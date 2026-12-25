FROM node:24-bookworm-slim AS frontend
WORKDIR /web
COPY apps/web/package*.json ./
RUN npm ci
COPY apps/web/ ./
RUN npm run build

FROM python:3.12-slim-bookworm
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /bin/uv
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates && apt-get clean && useradd -m lens
WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY src src
COPY examples examples
RUN uv sync --frozen --no-dev
COPY --from=frontend /web/dist apps/web/dist
RUN mkdir /home/lens/data && chown lens /home/lens/data
USER lens
ENV STACKLENS_CONTAINER=1 STACKLENS_HOME=/home/lens/data
CMD [".venv/bin/stacklens", "serve", "--allow", "/workspace"]
