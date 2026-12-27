# ADR-0010 — Bring-Your-Own-Criteria (BYOC) Judge & Multi-Rule Decision Matrix

- **Status:** Accepted
- **Date:** 2026-12-27
- **Deciders:** Sentinel of Mnemosyne maintainers
- **Related:** [ADR-0007](0007-active-model-seam.md), [ADR-0009](0009-openai-standard-local-model-runtime.md), [IBM Granite Guardian Research](../research/ibm-granite-guardian-byoc.md)

---

## Context

Sentinel modules—starting with Pathfinder 2e (`modules/pathfinder`)—need to evaluate candidate LLM outputs against multiple interacting rules or policies (e.g., PF2e trait restrictions, same-type bonus stacking, prerequisites, and passage groundedness), rather than relying solely on single-shot RAG generation.

We have an optional local `llama-server` running **IBM Granite Guardian 4.1 8B** (`granite-guardian-4.1-8b-Q8_0.gguf`, `n_ctx: 8192`, `total_slots: 1`), which supports **Bring Your Own Criteria (BYOC)** natively over standard OpenAI `/v1/chat/completions` using `<documents>` in `system` and a `<guardian>` user turn, returning `<think>...</think>\n<score> yes|no </score>` plus `logprobs` (~647ms in `<no-think>` mode with KV prefix reuse vs. ~14.9s in `<think>` mode).

We want this capability without:
- adding a new Sentinel container (keep `docker-compose.yml` unchanged),
- breaking ADR-0007/ADR-0009's single-process model ownership (`sentinel-core` only), or
- regressing existing behavior when no judge server is configured or reachable.

---

## Decision

1. **No new Sentinel container.** Judge orchestration lives inside existing `sentinel-core` and connects over HTTP to any OpenAI-compatible judge server configured via optional `JUDGE_BASE_URL` (e.g., `http://plex2.nomorestars.com:8000/v1`), or auto-detects a `granite-guardian*` model co-hosted on `AI_BASE_URL`.
2. **One shared minimal port (`JudgePort` in `shared/sentinel_shared/judge_contract.py`).**
   - Callers across Core and remote modules cross the same `evaluate(JudgeRequest) -> JudgeVerdict` interface (`RemoteJudgeAdapter` → `SentinelCoreClient.judge` → `POST /provider/judge` for modules; `JudgeRuntime` or `DisabledJudgeAdapter` in Core).
   - Every `Criterion` requires explicit `polarity` (`violation_is_yes` | `compliance_is_yes`) and `severity` (`required` | `advisory`), eliminating silent sign-flip bugs.
   - `JudgeVerdict.passed` is tri-state (`True` | `False` | `None`) and `POST /provider/judge` returns `200 OK` with a closed, secret-safe `DegradeReason` enum (`T-42-08`) when the optional judge is unconfigured or offline.
3. **Reuse `OpenAIWirePort` + `JudgeSpec` model-family abstraction.**
   - Extend `OpenAIWirePort` with additive `chat_complete_raw(..., max_tokens, logprobs, top_logprobs) -> RawCompletion` and `/props` `total_slots` + `model_path` enrichment.
   - Classify `granite-guardian*` as `kind="judge"` in `model_policy.py` so `assign_role("chat")` never accidentally selects a guardrail model for conversation.
   - Isolate prompt formatting, tag-injection escaping, `8192`-token document trimming, priority-aware single-slot KV prefix serialization, `logprobs` softmax calibration, and capped `<no-think>` → `<think>` escalation (`max_auto_escalations=1`, traces strictly non-authoritative) inside `sentinel-core/app/judge_policy.py` and `sentinel-core/app/judge_runtime.py`.
   - **Granite Guardian native violation framing:** Granite Guardian (`gg4-byoc-v1`, `gg3-risk-v1`) is trained with violation/risk-detection polarity where `<score>yes</score>` indicates a detected violation and `<score>no</score>` indicates compliance/safety. Accordingly, `judge_policy.py` automatically reframes `compliance_is_yes` criteria into violation-detection prompts for Granite Guardian formats and normalizes `<score>no</score>` to `passed=True` (`p_pass = 1 - P(yes)`), while preserving direct `yes`-is-pass semantics for generic binary evaluators.
4. **Pathfinder multi-rule Decision Matrix (`modules/pathfinder/app/rule_adjudicator.py`).**
   - Pure zero-LLM `plan_rule_query()` + `retrieve_multi_facet()` detect multi-rule combination queries and pack cross-topic passages within `4,500` doc tokens; single-rule lookups keep zero extra latency.
   - Synthesizes a 3–5 criterion PF2e matrix (groundedness, completeness, interaction rubrics, and dynamic passage-derived trait checks) and runs at most **one** targeted revision pass (guarded by non-regression) when a `required` criterion fails on a corpus-grounded ruling.

---

## Consequences

- **Deployments without a judge server** behave 100% identically to before.
- **Deployments with `JUDGE_BASE_URL` set** gain verified multi-rule PF2e rulings (with Discord embed badges and cache poisoning protection on `needs_review` rulings) plus a reusable `/provider/judge` seam for Core vault audits, Discord guardrails, and future modules.
