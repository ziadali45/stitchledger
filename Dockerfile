FROM python:3.12-slim
RUN useradd --create-home --uid 10001 stitchledger
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install --no-cache-dir .
ENV STITCHLEDGER_DB=/data/stitchledger.db
RUN mkdir -p /data && chown stitchledger:stitchledger /data
USER stitchledger
VOLUME ["/data"]
HEALTHCHECK --interval=30s --timeout=5s --retries=3 CMD stitchledger health || exit 1
ENTRYPOINT ["stitchledger"]
CMD ["health"]
