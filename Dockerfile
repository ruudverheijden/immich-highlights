FROM python:3.14-slim
WORKDIR /app
COPY uv.yaml uv.lock /app/
RUN python -m pip install --upgrade pip && pip install --no-cache-dir uv && uv install --no-dev --locked
COPY albums.toml.example /app/albums.toml
COPY content_filters.toml.example /app/content_filters.toml
COPY scoring.toml.example /app/scoring.toml
COPY src /app/src
WORKDIR /app/src
ENV PYTHONPATH=/app/src
ENV SCORER_ALBUM_CONFIG_PATH=/app/albums.toml
ENV SCORER_CONTENT_FILTER_CONFIG_PATH=/app/content_filters.toml
ENV SCORER_SCORING_CONFIG_PATH=/app/scoring.toml
CMD ["python", "app.py"]
