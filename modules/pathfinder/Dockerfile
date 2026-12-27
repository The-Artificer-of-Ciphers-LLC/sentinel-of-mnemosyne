FROM python:3.15-slim

WORKDIR /app

# curl required for healthcheck; leveldb toolchain required for plyvel
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    gcc \
    g++ \
    libleveldb-dev \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml ./
RUN pip install --no-cache-dir \
    "fastapi>=0.135.0" \
    "uvicorn[standard]>=0.44.0" \
    "httpx>=0.28.1" \
    "litellm>=1.83.0" \
    "pydantic-settings>=2.13.0" \
    "pyyaml>=6.0.0" \
    "rapidfuzz>=4.0.1" \
    "reportlab>=4.4.0" \
    "beautifulsoup4>=4.12.0" \
    "numpy>=1.26.0" \
    "pillow>=11.0.0" \
    "plyvel>=1.5.1"

COPY . .

# Install sentinel-shared package from the `shared` build context into site-packages
# so `import sentinel_shared` and `from sentinel_client import SentinelCoreClient` resolve cleanly.
COPY --from=shared pyproject.toml sentinel_client.py /tmp/shared/
COPY --from=shared sentinel_shared/ /tmp/shared/sentinel_shared/
RUN pip install --no-cache-dir --no-deps /tmp/shared && rm -rf /tmp/shared

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
