FROM python:3.15-slim

WORKDIR /app

# Install dependencies
RUN pip install --no-cache-dir \
    "discord.py>=2.7.1" \
    "httpx>=0.28.1" \
    "pyyaml>=6.0"

# Build context is repo root (../.. from interfaces/discord/)
# Install sentinel-shared package into site-packages AND preserve /app/shared/
# compatibility path for `from shared.sentinel_client import SentinelCoreClient`.
COPY shared/pyproject.toml shared/sentinel_client.py /tmp/shared/
COPY shared/sentinel_shared/ /tmp/shared/sentinel_shared/
RUN pip install --no-cache-dir --no-deps /tmp/shared && rm -rf /tmp/shared
COPY shared/__init__.py shared/sentinel_client.py /app/shared/
COPY shared/sentinel_shared/ /app/shared/sentinel_shared/
COPY interfaces/discord/ /app/

CMD ["python", "bot.py"]
