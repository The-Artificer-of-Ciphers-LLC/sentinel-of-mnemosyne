# How to configure AI providers and models

Use this guide to connect Sentinel Core to any local OpenAI-compatible AI server (LM Studio, Ollama, `llama.cpp`, `mlx-serve`, vLLM, Jan), split embeddings onto a separate server, or enable cloud fallback. For the full list of variables and defaults, see [Configuration reference](../reference/configuration.md).

---

## Zero-config plug-and-play (recommended)

1. Start your preferred local AI server on your host machine with at least one chat model and one embedding model loaded (or available):
   - **LM Studio:** port `1234`
   - **Ollama:** port `11434`
   - **`mlx-serve`:** port `11234` (or `8000`)
   - **`llama.cpp` (`llama-server`):** port `8080`
2. Leave `AI_BASE_URL` unset in `.env`. Sentinel Core automatically probes standard local ports (`:1234/v1`, `:11434/v1`, `:11234/v1`, `:8000/v1`, `:8080/v1`), discovers available models via `GET /v1/models`, separates chat vs. embedding models, and auto-assigns roles cleanly.
3. Start Sentinel Core and check `/status`:

   ```bash
   ./sentinel.sh up -d
   curl -s -H "X-Sentinel-Key: $(cat secrets/sentinel_api_key)" http://localhost:8000/status
   ```

   If no chat or embedding model is installed yet, `/status` returns plain-English `issues` recommending curated models (`qwen3`, `gemma-4`, `nomic-embed-text-v1.5`, `mxbai-embed-large`).

---

## Point to a specific OpenAI-compatible URL

Use this when your server runs on a custom port, a LAN machine, or a hosted OpenAI-compatible endpoint:

1. In `.env`, set `AI_BASE_URL`:

   ```dotenv
   AI_BASE_URL=http://192.168.1.50:11434/v1
   ```

2. *(Optional)* If the server requires authentication, put the token in `secrets/ai_api_key` (or `AI_API_KEY` in `.env`).
3. *(Optional)* To pin a specific chat model when multiple models are installed, set `AI_MODEL=<model_id>`.
4. Restart Sentinel Core (`./sentinel.sh up -d`).

---

## Split embeddings onto a separate server

If your chat server only serves one model at a time (such as `llama-server`), run a second OpenAI-compatible server for embeddings and set:

```dotenv
EMBEDDING_BASE_URL=http://host.docker.internal:8081/v1
```

On a fresh vault, Sentinel Core auto-selects an embedding model and locks it once `ops/sweeps/embedding-index.json` is written. If you later switch embedding models, `/status` reports `embedding_model_drift` rather than silently corrupting vector recall.

---

## Run cross-platform embeddings (or the portable CPU sidecar)

Sentinel Core discovers and formats embeddings identically across macOS (Apple Silicon / MLX), Windows/Linux NVIDIA (CUDA), and AMD AI platforms (ROCm/Vulkan):

- **Shared local GPU server (recommended when available):** Load an embedding model such as `nomic-embed-text-v1.5` or `bge-m3` in LM Studio, Ollama, or `llama.cpp`. Sentinel Core detects the model family and applies its required document/query prefixes automatically.
- **Portable CPU-only sidecar (chat-only local server or cloud-only setups):** Start the multi-arch `llama.cpp` embeddings container alongside Sentinel:

  ```bash
  ./sentinel.sh --embeddings up -d
  ```

  Sentinel Core prefers your primary GPU server whenever it serves an embedding model and falls back to `EMBEDDINGS_SIDECAR_URL` (`http://sentinel-embeddings:8081/v1`) only when the primary server has no embedding model (or when running cloud-only). The vault embedding lock (`ops/sweeps/embedding-index.json`) is enforced across both: if a vault is already locked to a different model, the sidecar will refuse to silently switch models.

See the [Configuration Reference](../reference/configuration.md#embeddings) for sidecar environment variables and supported model-family formatting rules.

---

## Enable cloud fallback (Claude or remote OpenAI)

### Anthropic Claude fallback

1. Write your Anthropic API key to `secrets/anthropic_api_key`:

   ```bash
   echo -n "sk-ant-..." > secrets/anthropic_api_key
   ```

2. *(Optional)* Override `CLAUDE_MODEL=claude-haiku-4-5` in `.env`.
3. Restart Sentinel Core (`./sentinel.sh up -d`). Cloud fallback activates automatically whenever the local server is unreachable (set `CLOUD_FALLBACK=false` to disable).

### Second OpenAI-compatible endpoint as fallback

Set `AI_FALLBACK_BASE_URL`, `AI_FALLBACK_MODEL`, and (optionally) `secrets/ai_fallback_api_key`.

---

## Legacy `.env` compatibility

Existing `.env` files using `AI_PROVIDER` (`lmstudio`, `ollama`, `llamacpp`, `mlx-serve`, `claude`), `LMSTUDIO_BASE_URL`, `OLLAMA_BASE_URL`, `LLAMACPP_BASE_URL`, `MLX_SERVE_BASE_URL`, and `MODEL_NAME` continue to work via `Settings.resolve_runtime_endpoints()` (with a deprecation warning). When `AI_BASE_URL` is set, canonical settings take precedence.
