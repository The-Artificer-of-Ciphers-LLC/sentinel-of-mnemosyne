FROM python:3.15-slim

WORKDIR /app

# curl required for healthcheck
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    gcc \
    g++ \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml ./
RUN pip install --no-cache-dir \
    "fastapi>=0.135.0" \
    "uvicorn[standard]>=0.44.0" \
    "httpx>=0.28.1" \
    "pydantic-settings>=2.13.0" \
    "pyyaml>=6.0.0"

COPY . .

# Install sentinel-shared package from the `shared` build context into site-packages
# so `import sentinel_shared` and `import sentinel_client` resolve cleanly.
COPY --from=shared pyproject.toml sentinel_client.py /tmp/shared/
COPY --from=shared sentinel_shared/ /tmp/shared/sentinel_shared/
RUN pip install --no-cache-dir --no-deps /tmp/shared && rm -rf /tmp/shared

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
