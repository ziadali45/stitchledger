FROM python:3.15-slim AS build
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock README.md LICENSE ./
COPY src ./src
RUN uv sync --locked --no-dev --no-editable

FROM python:3.15-slim
RUN useradd --create-home --uid 10001 stitchledger
WORKDIR /app
COPY --from=build /app/.venv /app/.venv
ENV PATH="/app/.venv/bin:$PATH" STITCHLEDGER_DB=/data/stitchledger.db
RUN mkdir -p /data && chown stitchledger:stitchledger /data
USER stitchledger
VOLUME ["/data"]
HEALTHCHECK --interval=30s --timeout=5s --retries=3 CMD stitchledger health || exit 1
ENTRYPOINT ["stitchledger"]
CMD ["health"]
