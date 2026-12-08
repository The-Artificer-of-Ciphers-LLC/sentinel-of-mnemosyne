# How to configure AI providers and models

Use this guide to switch Sentinel Core's AI backend, enable a fallback provider, or tune `ActiveModel` context limits and embeddings. For the full list of variables and defaults, see [Configuration reference](../reference/configuration.md).

---

## Use LM Studio (default)

1. Start LM Studio on your host machine, load a chat model, and start the Local Server on port `1234`.
2. In `.env`, set:

   ```dotenv
   AI_PROVIDER=lmstudio
   LMSTUDIO_BASE_URL=http://host.docker.internal:1234/v1
   MODEL_NAME=google/gemma-4-31b
   ```

3. If LM Studio authentication is enabled, write the token to `secrets/lmstudio_api_key`.
4. Restart Sentinel Core:

   ```bash
   ./sentinel.sh up -d
   ```

5. Verify the active provider:

   ```bash
   curl -s -H "X-Sentinel-Key: $(cat secrets/sentinel_api_key)" http://localhost:8000/status
   ```

---

## Use Claude (Anthropic) as primary or fallback

1. Write your Anthropic API key to `secrets/anthropic_api_key`:

   ```bash
   echo -n "sk-ant-..." > secrets/anthropic_api_key
   ```

2. In `.env`, choose one of the following:
   - **Primary provider:** set `AI_PROVIDER=claude` and `CLAUDE_MODEL=claude-haiku-4-5` (or another Claude model id).
   - **Fallback on connectivity failure:** keep `AI_PROVIDER=lmstudio` and set `AI_FALLBACK_PROVIDER=claude`.

3. Restart Sentinel Core:

   ```bash
   ./sentinel.sh up -d
   ```

---

## Use Ollama or llama.cpp

1. In `.env`, set `AI_PROVIDER=ollama` (with `OLLAMA_BASE_URL` and `OLLAMA_MODEL`) or `AI_PROVIDER=llamacpp` (with `LLAMACPP_BASE_URL` and `LLAMACPP_MODEL`).
2. Restart Sentinel Core with `./sentinel.sh up -d`.

---

## Tune `ActiveModel` discovery and context caps

Sentinel Core resolves the active model at request time (`ActiveModel`, cached for `MODEL_TTL_SECONDS`).

- **If your local model loops or times out on large prompts**, set `MODEL_CONTEXT_CAP` in `.env` (for example, `MODEL_CONTEXT_CAP=16384`) to clamp the effective context window below the server's advertised maximum.
- **If you want to pin a specific model per task kind**, set `MODEL_TASK_CHAT`, `MODEL_TASK_STRUCTURED`, or `MODEL_TASK_FAST` in `.env`.
- **If you swap models frequently in LM Studio**, leave `MODEL_AUTO_DISCOVER=true` and adjust `MODEL_TTL_SECONDS` (default `60.0`) to control refresh frequency.

---

## Configure embeddings separately from chat

Embeddings use `EMBEDDING_BASE_URL` and `EMBEDDING_MODEL` independently of `AI_PROVIDER`.

1. Load an embedding model (default: `text-embedding-nomic-embed-text-v1.5`) in LM Studio or another OpenAI-compatible server.
2. In `.env`, set `EMBEDDING_BASE_URL` and `EMBEDDING_MODEL` (and `secrets/embedding_api_key` if required).
3. If running the Pathfinder module, set `LITELLM_API_BASE` and `RULES_EMBEDDING_MODEL` in `.env` to match.
