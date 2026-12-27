# IBM Granite Guardian & Bring Your Own Criteria (BYOC): Technical Research Report

**Research Date:** 2026-12-27  
**Target Use Cases:** Multi-rule Pathfinder 2e (PF2e) decision-matrix verification (`modules/pathfinder`) and generalized criteria-evaluation capability in Sentinel Core (`sentinel-core`).  
**Primary Sources Consulted:**
- IBM Official Granite Guardian Documentation: <https://www.ibm.com/granite/docs/models/guardian>
- IBM Official GitHub Repository: <https://github.com/ibm-granite/granite-guardian>
- IBM Official Hugging Face Organization & Model Cards: <https://huggingface.co/ibm-granite>
  - `ibm-granite/granite-guardian-3.0-2b`, `ibm-granite/granite-guardian-3.0-8b`
  - `ibm-granite/granite-guardian-3.1-2b`, `ibm-granite/granite-guardian-3.1-8b`
  - `ibm-granite/granite-guardian-3.2-3b-a800m`, `ibm-granite/granite-guardian-3.2-5b`, `ibm-granite/granite-guardian-3.2-5b-lora-harm-correction`, `ibm-granite/granite-guardian-3.2-8b-factuality-detection`
  - `ibm-granite/granite-guardian-3.3-8b`
  - `ibm-granite/granite-guardian-4.1-8b`, `ibm-granite/granite-guardian-4.1-8b-GGUF`

---

## Executive Summary

1. **Granite Guardian evolved through five generations (3.0 → 3.1 → 3.2 → 3.3 → 4.1)**, all Apache 2.0 licensed. IBM released **`ibm-granite/granite-guardian-4.1-8b`** on **April 29, 2026**.
2. **Granite Guardian 4.1 8B is a watershed release for OpenAI-compatible local deployments (LM Studio / Ollama / `llama-server` / vLLM):**
   - **3.0–3.3** relied on custom Hugging Face `tokenizer.apply_chat_template(..., guardian_config=...)` kwargs, which standard `/v1/chat/completions` backends often drop or ignore unless `extra_body.chat_template_kwargs` is wired through.
   - **4.1 8B** shifts the BYOC prompt contract into an explicit **`<guardian>` block appended as the final `user` message** (`build_guardian_block`), supports hybrid `<think>` / `<no-think>` modes, ships an official **`-GGUF`** repo, and delivers a major BYOC multi-constraint jump (IFEval multi-constraint balanced accuracy **0.458 → 0.844** in non-thinking mode per the HF 4.1 model card).
3. **Granite Guardian is a specialized binary verifier/judge (`yes`/`no`), not a creative generator or calibrated Likert grader.** For a PF2e multi-rule Decision Matrix, it excels as a **decomposed N-criterion verification layer** over `(AoN retrieved rules, user question, candidate ruling)` using a **two-tier pattern**: fast `<no-think>` pass across all N criteria (leveraging shared KV-cache prefix + `logprobs`), escalating only failing/borderline cells to `<think>` for an auditable diagnostic trace.

---

## 1. Live Verification Against `plex2.nomorestars.com:8000`

Verified directly against the live `llama-server` deployment on `http://plex2.nomorestars.com:8000`:

- **Endpoint & Model:** `GET /v1/models` + `GET /props` reports `granite-guardian-4.1-8b` (`/models/granite-guardian-4.1-8b-Q8_0.gguf`), `n_ctx: 8192` (`n_ctx_train: 131072`), `total_slots: 1`, `n_params: 8,380,551,168`.
- **Template Support:** `llama-server`'s `chat_template` natively renders `<documents>` in the `system` message and standard `user`/`assistant` turns, accepting `<guardian><think>` and `<guardian><no-think>` blocks cleanly over stock `/v1/chat/completions`.
- **`<think>` Mode Smoke Test (Reach + Flanking PF2e interaction):**
  - Prompt: `365` tokens in `418ms` (`873.6 tok/s`); generation: `386` tokens in `14.5s` (`26.5 tok/s`); **~14.9s total**.
  - Output: `<think>...</think>\n<score> yes </score>` (note leading/trailing spaces inside `<score>`).
- **`<no-think>` Mode + `logprobs` Smoke Test (Status Bonus Stacking violation):**
  - Prompt: `250` new tokens + `25` KV-cached tokens in `216ms` (`1,156 tok/s`); generation: `12` tokens (`<think>\n</think>\n<score> yes </score>`) in `431ms` (`25.5 tok/s`); **~647ms total**.
  - Score-token `top_logprobs`: `" yes"` = `-0.0001155`, `" no"` = `-9.0728` (**99.988%** calibrated confidence).

---

## 2. Model Generations & Variants

All IBM Granite Guardian checkpoints are released under the **Apache 2.0** license (`huggingface.co/ibm-granite`).

| Generation | Release Date | Official Hugging Face Model IDs | Total / Active Params | Architecture | Context Window | Key Additions / Role |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **3.0** | 2024-10-21 | `ibm-granite/granite-guardian-3.0-2b`<br>`ibm-granite/granite-guardian-3.0-8b` | ~2.5B / 2.5B<br>~8.1B / 8.1B | Dense Decoder (`GraniteForCausalLM`) | **4,096 (4K)** | Initial IBM AI Risk Atlas taxonomy + RAG triad (`context_relevance`, `groundedness`, `answer_relevance`). Binary `Yes`/`No` + `logprobs`. |
| **3.1** | 2024-12-18 | `ibm-granite/granite-guardian-3.1-2b`<br>`ibm-granite/granite-guardian-3.1-8b` | ~2.5B / 2.5B<br>~8.1B / 8.1B | Dense Decoder (`GraniteForCausalLM`) | **131,072 (128K)** | Expanded context to 128K; added agentic `function_call` hallucination detection; `guardian_config` custom `risk_definition`. |
| **3.2** | 2025-02-26 | `ibm-granite/granite-guardian-3.2-3b-a800m`<br>`ibm-granite/granite-guardian-3.2-5b` | **3b-a800m:** ~3.3B / ~800M<br>**5b:** ~5.8B / 5.8B | Sparse **MoE** (`GraniteMoeForCausalLM`) / Pruned Dense | **131,072 (128K)** | Introduced verbalized confidence (`<confidence>High/Low</confidence>`) alongside `Yes`/`No`. |
| **3.3** | 2025-08-01 | `ibm-granite/granite-guardian-3.3-8b` | ~8B / 8B | Dense Decoder (`GraniteForCausalLM`) | **131,072 (128K)** | Hybrid thinking (`think=True/False`) with `<think>...</think>` + `<score>yes/no</score>`; `criteria_id`, `custom_criteria`, `custom_scoring_schema`. |
| **4.1** | 2026-04-29 | `ibm-granite/granite-guardian-4.1-8b`<br>`ibm-granite/granite-guardian-4.1-8b-GGUF` | ~8.4B / ~8.4B | Dense Decoder (`GraniteForCausalLM`) | **128K native** | Major BYOC upgrade (IFEval 0.458 → 0.844 in no-think mode); explicit `<guardian>` final `user` message block; official GGUF & Ollama (`granite4.1-guardian:8b`). |

**Primary Citations:**
- <https://www.ibm.com/granite/docs/models/guardian>
- <https://github.com/ibm-granite/granite-guardian>
- <https://huggingface.co/ibm-granite/granite-guardian-4.1-8b>
- <https://huggingface.co/ibm-granite/granite-guardian-4.1-8b-GGUF>
- <https://huggingface.co/ibm-granite/granite-guardian-3.3-8b>

---

## 3. Bring Your Own Criteria (BYOC) Wire Contract

### Granite Guardian 4.1 (`<guardian>` User-Message Block)
4.1 moves BYOC out of custom `guardian_config` template kwargs into an explicit final `user` message block (`cookbooks/granite-guardian-4.1/detailed_guide.ipynb`):
- **Think Mode:** `<guardian><think>As a judge agent, carefully analyze whether the provided text meets the given judging criteria...`
- **No-Think Mode:** `<guardian><no-think>As a judge agent, assess whether the provided text meets the given judging criteria. Provide your score immediately without explanation. Output empty <think>\n</think> tags followed by your score in <score></score> tags.`
- Followed by `### Criteria: {criteria}` and `### Scoring Schema: {schema}`.

### Output Format & `logprobs` Calibration
- **3.3 / 4.1 Output:** `<think>...</think>` (or `<think>\n</think>` in no-think mode) followed by `<score>yes</score>` or `<score>no</score>` (with optional whitespace inside tags, so parsers must strip/normalize case).
- **Confidence via `logprobs`:** Passing `logprobs=True, top_logprobs=5` returns token log-probabilities at the `yes`/`no` token position inside `<score>...</score>`. Computing log-sum-exp softmax over `yes` vs `no` token variants yields a calibrated probability in `[0, 1]`.

---

## 4. Documented Limitations & Architectural Implications

1. **Binary Judge Only:** Granite Guardian evaluates whether a candidate satisfies/violates a single crisp binary criterion given context; never pack N independent rules into 1 call.
2. **Explicit Polarity Mandatory:** Built-in risk checks return `yes` = *violation/risk*, whereas positive compliance checks return `yes` = *compliant*. Every criterion must declare its polarity explicitly (`violation_is_yes` vs `compliance_is_yes`).
3. **Unfaithful Chain-of-Thought Warning:** IBM's model cards warn `<think>` traces may contain inaccurate reasoning; treat traces as diagnostic evidence for humans or targeted revision prompts, not ground truth.
4. **KV-Cache Prefix Reuse on `total_slots: 1`:** Evaluating N criteria sequentially with a byte-identical `(documents, turns)` prefix reuses the KV cache across checks 2..N (~647ms/check in `<no-think>`), keeping a 5-check decision matrix around ~3s before selective `<think>` escalation.
5. **Cross-Platform OpenAI Portability:** Because 4.1 uses standard `/v1/chat/completions` messages, it works identically across `llama-server`, LM Studio, Ollama, vLLM, and `mlx-serve`.
