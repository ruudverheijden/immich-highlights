FROM python:3.14-slim
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    python -m pip install --no-cache-dir uv==0.12.0 && \
    uv sync --locked --no-dev --no-install-project --link-mode=copy
COPY albums.toml.example /app/albums.toml
COPY content_filters.toml.example /app/content_filters.toml
COPY scoring.toml.example /app/scoring.toml
COPY yolov8n.pt /app/yolov8n.pt
COPY src/*.py /app/src/
WORKDIR /app/src
ENV PATH="/app/.venv/bin:$PATH" \
    YOLO_OFFLINE=true \
    YOLO_CONFIG_DIR=/tmp \
    PYTHON_DOTENV_DISABLED=1 \
    SCORER_DB_PATH=/app/db/scorer.db \
    SCORER_ALBUM_CONFIG_PATH=/app/albums.toml \
    SCORER_CONTENT_FILTER_CONFIG_PATH=/app/content_filters.toml \
    SCORER_SCORING_CONFIG_PATH=/app/scoring.toml
CMD ["python", "app.py"]
