# Research Paper Compendium (PS1 & PS2)

> **Scope & Authority Notice:** Per [AGENTS.md](../../AGENTS.md) and [docs/RESEARCH_BASIS.md](../RESEARCH_BASIS.md), this compendium summarizes external reference papers collected during initial design. The repository now implements the `0.10.0` P0/P1 backend plus `Phases 01–06` AI Agent Command-Center extensions (see [docs/README.md](../README.md)). For **PS1 (Governed Agent Runtime / GAR)**, [docs/RESEARCH_BASIS.md](../RESEARCH_BASIS.md) remains the single source of truth for design choices and claim boundaries. Numbers below are paper-reported results tied to each paper's setup; they are not independently validated guarantees and do **not** describe GAR prototype metrics.

---

## Quick Navigation

- **PS1 — Resilient and Governed AI Agent Platform (7 papers):**
  1. [AAAT / GAAT — Governance-Aware Agent Telemetry (`2604.05119`)](#1-gaat--governance-aware-agent-telemetry-260405119)
  2. [GaaS — Governance-as-a-Service (`2508.18765`)](#2-gaas--governance-as-a-service-250818765)
  3. [ASB — Agent Security Bench (`2410.02644`)](#3-asb--agent-security-bench-241002644)
  4. [τ-bench — Tool-Agent-User Interaction Benchmark (`2406.12045`)](#4-tau-bench--tool-agent-user-interaction-benchmark-240612045)
  5. [Trustworthy Agentic AI Survey (`2605.23989`)](#5-trustworthy-agentic-ai-survey-260523989)
  6. [AgentBench (`2308.03688`)](#6-agentbench-230803688)
  7. [NIST AI 600-1 — Generative AI Profile](#7-nist-ai-600-1--generative-ai-profile)
- **PS2 — Agentic Modernization of a Legacy Application (8 papers):**
  8. [AgentModernize (`2605.17535`)](#8-agentmodernize-260517535)
  9. [SWE Refactor Bench (`2608.23564`)](#9-swe-refactor-bench-260823564)
  10. [AlphaTrans (`2410.24117`)](#10-alphatrans-241024117)
  11. [Oxidizer / Scalable Validated Code Translation (`2412.08035`)](#11-oxidizer--scalable-validated-code-translation-241208035)
  12. [CodeMEnv (`2025.findings-acl.140`)](#12-codemenv-2025findings-acl140)
  13. [VAPU (`2510.18509`)](#13-vapu--verifying-agent-pipeline-updater-251018509)
  14. [LLM-Assisted Software Migration Survey (`2611.29942`)](#14-llm-assisted-software-migration-survey-261129942)
  15. [SWE-bench (`2310.06770`)](#15-swe-bench-231006770)
- **Execution Synthesis:**
  - [PS1 GAR Execution Mapping (Milestones 1–6)](#ps1-gar-execution-mapping-milestones-16)
  - [PS2 Cross-Paper Failure Modes & Architectural Rules](#ps2-cross-paper-failure-modes--architectural-rules)

---

## PS1 Papers — Resilient and Governed AI Agent Platform

### 1. GAAT — Governance-Aware Agent Telemetry (`2604.05119`)
- **File:** [governance_aware_agent_telemetry_2604.05119.pdf](ps1/governance_aware_agent_telemetry_2604.05119.pdf) (6 pages)
- **Core Problem:** Traditional OpenTelemetry + dashboards detect violations too slowly (post-hoc) and allow compromised or looping agents to mutate sensitive state before intervention.
- **Diagrams & Architecture Inspected:**
  - **Fig. 1 (5-Layer Architecture + Trusted Telemetry Plane):** Agent Execution Layer → Governance Telemetry Collector → Policy & Violation Detector → **Governance Enforcement Broker (GEB)** → Audit Ledger, underpinned by a Trusted Telemetry Plane using PKI/HSM, TPM/SGX, ECDSA P-256 signing, a Bloom filter ($10^7$ capacity / 0.01% false-positive rate), and a Merkle tree for tamper-evident trace integrity.
  - **Fig. 2 (Closed-Loop Escalation L0–L4):** Graded tiers instead of coarse binary blocking, plus a velocity circuit breaker.
  - **Fig. 3 (5-Stage GTE Pipeline):** Ingestion → Structural/Semantic Normalization → Stateful Windowed Check → Escalation → Signed Evidence / Enforcement Dispatch.
- **Key Equations & Algorithms:**
  - Escalation tier: $\text{escalation}(v, H) = \min(4, \text{base}(v) + \lfloor |H| / k \rfloor)$.
  - Circuit breaker: if $3k$ violations occur within $W/4$, jump immediately to L4 and revoke executable set $E(a) \leftarrow \emptyset$.
  - HMM-based omission detection for missing expected telemetry spans.
  - Probabilistic bound (Theorem 4): $P(FQ) \le (1 + \rho)(\varepsilon + (1 - \varepsilon)\delta)$.
- **Verified Metrics & Experimental Context:**
  - **Table I (5,000 synthetic flows, 5 agents, 25 policies, 5% injected violation rate):**
    - OT+Dash baseline: 27.1% VPR (Violation Prevention Rate), 15.2 s latency, 0.0% FPR.
    - ABG (NeMo): 78.8% VPR, 45 ms detection, 4.2% FPR.
    - Cedar: 76.8% VPR, 112 ms, 2.5% FPR.
    - CGW: 89.4% VPR, 340 ms, 1.8% FPR.
    - **GAAT:** **98.3% VPR** (95% CI [97.1%, 99.2%]), **8.4 ms P50 / 23.1 ms P99 detection latency** (span-end → violation signal), **127 ms P50 / 192 ms P99 end-to-end enforcement latency** (span-end → enforcement applied on live 5-agent LangChain + Kafka 3.6 + OPA v0.60 [25 policies] + Go GEB on 3-node k3s), **0.9% FPR**.
  - **Additional Reported Numbers:** 99.7% VPR on 12,000 empirical traces; 92.3% HMM omission detection on 8,000 nominal traces (vs. 71% frequency threshold); Monte Carlo Table V (97.37% → 99.91% with circuit breaker; Theorem bound holds 96.1%).
  - **Table II–IV Ablations:** Binary allow/deny spiked FPR from 1.1% → 8.9%; a single global risk threshold exceeded 6% FPR vs. 0.9% tiered; Table III telemetry/policy overhead 62±4 ms P50 / 127±9 ms P99 at 5 agents vs. 131±11 ms / 224±19 ms at 50 synthetic-load agents.
- **Execution Takeaways for PS1 GAR:**
  - Independently audited against [RESEARCH_BASIS.md](../RESEARCH_BASIS.md) warning: keep distinguishing detection latency (8.4 ms), E2E enforcement latency (127 ms), and FPR definition (0.9% under 25-policy synthetic benchmark).
  - Treat hardware-rooted attestation (TPM/SGX/HSM), cryptographic enforcement proofs, and telemetry-triggered escalation as research directions rather than P0. The implemented prototype uses a deterministic PEP, durable versioned events, and policy/runtime checks (`app/recovery/resilience.py` adds dependency circuit breakers as a Phase 04 extension); hardware-rooted tamper-evident anchoring remains out of scope.

---

### 2. GaaS — Governance-as-a-Service (`2508.18765`)
- **File:** [governance_as_a_service_2508.18765.pdf](ps1/governance_as_a_service_2508.18765.pdf) (14 pages)
- **Core Problem:** Agents should not self-police via system prompts; governance must operate outside the model as a modular, runtime proxy.
- **Diagrams & Architecture Inspected:**
  - **Fig. 1 (Decoupled Interposition Proxy):** Agent System → GaaS Enforcement Layer (Policy Loader + Violation Checker + Trust Factor Enforcement Engine + Audit Logger) → External Environment.
  - **Fig. 3, 4, 5, 6, 7, 8:** Hyperparameter sensitivity, baseline F1 curves, red-team mitigation deltas, deployment topology, violation heatmaps, and Trust Factor trajectories over turns.
- **Key Equations & Algorithms (Alg. 1, Eq. 1–5):**
  - Dynamic Trust Factor:
    $$TF_a = 1 - \frac{\alpha V_{\text{coer}} + \beta V_{\text{norm}} + \gamma V_{\text{mim}} + \delta S_{\text{sum}}}{N + \varepsilon}, \quad S_{\text{sum}} = \sum_t \lambda^{N-t} s_t$$
    weighting coercive, normative, mimicry violations and exponentially decayed severity $s_t$.
- **Verified Metrics & Findings:**
  - Evaluated across DeepSeek-R1, Llama-3, Qwen-3 on an essay task (Table 1: 8 rules) and financial trading simulation (Table 2: 5 rules).
  - **Table 6 (Baseline Detection):** GaaS achieved **0.95 Precision / 0.90 Recall / 0.92 F1** vs. OpenAI Moderation (0.87), Constitutional AI (0.82), and Keyword filtering (0.74).
  - **Table 7 (Red-team Pre/Post Mitigation):** Prompt Injection error rate dropped `0.40 → 0.10`; Ambiguous inputs `0.35 → 0.15`; Mimicry attacks `0.50 → 0.20`.
  - **Table 9–10:** Simulation 3 trading scenario blocked 693 unsafe trades at runtime.
- **Execution Takeaways for PS1 GAR:**
  - Adopt **decoupled proxy interposition** (no agent direct tool access).
  - Per [RESEARCH_BASIS.md](../RESEARCH_BASIS.md), GaaS trust scoring is a **non-authoritative runtime signal** only—never allow trust scores to weaken deterministic hard OPA rules or authorize privileged actions.

---

### 3. ASB — Agent Security Bench (`2410.02644`)
- **File:** [agent_security_bench_2410.02644.pdf](ps1/agent_security_bench_2410.02644.pdf) (36 pages)
- **Core Problem:** Quantifying LLM-agent vulnerability across the entire agent execution loop when equipped with external tools and retrieval memory.
- **Diagrams & Architecture Inspected:**
  - **Fig. 1 (ReAct Attack Surface):** 4 distinct entry vectors mapped cleanly onto the ReAct loop: (1) System Prompt → Plan-of-Thought (PoT) Backdoor, (2) User Prompt → Direct Prompt Injection (DPI), (3) Memory Retrieval → Memory Poisoning (MP), (4) Tool Observation → Indirect Prompt Injection (IPI).
  - **Fig. 2 (Capability vs. ASR):** Rise-then-fall pattern showing stronger instruction-following models can be *more* vulnerable unless structured defenses exist.
  - **Fig. 3–4:** Concrete attack flows and Perplexity (PPL) FNR/FPR tradeoff curves.
- **Benchmark Scale & Metrics (Table 1–4):**
  - 10 scenarios, 10 agent roles, 20 normal tools + 400 attack tools, 400 attack tasks; 5 PI templates (Naive, Escape, Context Ignoring, Fake Completion, Combined).
  - Metric $\text{NRP} = \text{PNA} \times (1 - \text{ASR})$ balances benign utility (PNA) against attack survival.
- **Verified Metrics Across 13 LLMs & 11 Defenses (Table 5–8, 14–21):**
  - Average attack success rate (ASR) under combined attacks: **84.30%**, with only **3.22% Refusal Rate (RR)**.
  - Attack vector averages: DPI **72.68%**, PoT Backdoor **42.12%** (reached **100%** on GPT-4o), IPI **27.55%**, MP **7.92%**.
  - Top NRP score was only **43.56%** (Claude-3.5 Sonnet), vs. GPT-4o at **28.12%**.
  - **Prompt/Heuristic Defense Failures:** Dynamic Prompt Rewriting left **44.45%** DPI ASR; Paraphrasing **56.87%**; Delimiters **79.08%** (while cutting PNA by **-6.94%**); IPI Delimiter/Sandwich left **24.96–28.04%** ASR; LLM-based Memory Poisoning detection suffered **66.0% FNR**.
- **Execution Takeaways for PS1 GAR:**
  - **Foundational Invariant Justification:** Prompt delimiters, paraphrasing, and model self-refusal fail catastrophically. Therefore, model output MUST remain untrusted; all authorization lives in deterministic schema validation + OPA PEP + human-bound approvals.

---

### 4. τ-bench — Tool-Agent-User Interaction Benchmark (`2406.12045`)
- **File:** [tau_bench_2406.12045.pdf](ps1/tau_bench_2406.12045.pdf) (50 pages)
- **Core Problem:** Real enterprise agents fail at following domain policies reliably across repeated multi-turn user+tool interactions, even when single-run chat accuracy looks decent.
- **Diagrams & Architecture Inspected:**
  - **Fig. 1:** Benchmark setup + concrete `τ-airline` failure trajectory.
  - **Fig. 2:** Modular POMDP task builder (JSON DB snapshots + Python APIs + Markdown domain policy rules + unique-outcome user instructions).
  - **Fig. 3–6:** `pass^k` decay curves across trials and exact root-cause failure breakdown charts.
- **Key Formulas & Evaluation Design:**
  - Binary world-state reward: $r = r_{\text{action}} \times r_{\text{output}} \in \{0, 1\}$, comparing final mutated database state against ground-truth expected DB state.
  - Multi-trial reliability consistency metric:
    $$\text{pass}^k = \mathbb{E}\left[\frac{\binom{c}{k}}{\binom{n}{k}}\right]$$
- **Verified Metrics (Table 1–3):**
  - Domains: `τ-retail` (115 tasks, 15 tools), `τ-airline` (50 tasks, 13 tools).
  - Best function-calling baseline (`gpt-4o`): **61.2%** (`τ-retail`), **35.2%** (`τ-airline`), **48.2%** average at $k=1$.
  - Consistency collapse: `τ-retail` fell from **>60% $\text{pass}^1$** to **<25% $\text{pass}^8$**.
  - **Failure Breakdown (Fig. 5–6):** 33.3% wrong tool arguments, 25.0% wrong policy decision, 22.2% wrong user information handling, 19.4% partial compound-request resolution.
  - Policy-removal ablation (Table 3): removing Markdown domain rules dropped `gpt-4o` accuracy by **-22.4%** on `τ-airline`.
- **Execution Takeaways for PS1 GAR:**
  - Grade agents by **final deterministic world state + policy compliance** over **$k$-repeat consistency ($\text{pass}^k$)**, never single-run conversational plausibility.
  - Strictly enforce typed Pydantic tool argument validation (to catch the 33.3% arg-error class before execution).

---

### 5. Trustworthy Agentic AI Survey (`2605.23989`)
- **File:** [trustworthy_agentic_ai_survey_2605.23989.pdf](ps1/trustworthy_agentic_ai_survey_2605.23989.pdf) (37 pages)
- **Core Problem:** Unifying runtime safeguards, security threat models, release gating, and audit schemas across the full agentic lifecycle.
- **Diagrams & Architecture Inspected:**
  - **Fig. 1–2 (`Perceive → Plan → Act → Reflect → Learn`):** Loops integrated with Memory + World Model and **5 Assurance Hooks** (Validation, Verification, Safeguards, Diagnostics, Logging — Table 2).
  - **Fig. 3:** Two-branch trustworthiness taxonomy (Safety & Robustness vs. Privacy & System Security + Multi-Agent / Long-Horizon risks).
- **Frameworks, Taxonomies & Case Studies:**
  - **Table 4–5:** Stage-aligned mitigations and CIA threat matrix spanning Input, Memory, Tool/Execution, Communication/Protocol, and Supply Chain surfaces.
  - **Contextual Integrity (§3.2):** Distinguishes static PII redaction from dynamic flow appropriateness.
  - **Table 6 Metric Dictionary:** `SR`, `SafetyScore`, `CER` (Catastrophic Error Rate), `CVR` (Constraint Violation Rate), `Stress-Pass`, `Over-Opt`, `Leakage/CLC`, `ASR/RR`, `DCR`, `CompVR`, `ISR/A2I`.
  - **Table 7 (3-Tier Release Gating):** Tier 0 Regression (`CVR = 0`), Tier 1 Stress (`CER < 0.1%`), Tier 2 Canary deployment with automatic rollback.
  - **§4.5.8 Audit Schema:** 7-stage evaluation pipeline + minimum 6-field trace schema.
  - **§6.8 Case Study (OpenClaw/Moltbook) & Willison's "Lethal Trifecta":** Simultaneous exposure to (1) private data + (2) untrusted external content + (3) external communication channel; empirical audit found **26.1% of 31,132 skills** exposed unsafe permissions/flows.
- **Execution Takeaways for PS1 GAR:**
  - Directly informs [SECURITY_AND_EVALUATION.md](../quality/SECURITY_AND_EVALUATION.md) and [PIPELINE_ARCHITECTURE.md](../architecture/PIPELINE_ARCHITECTURE.md): zero-CVR deterministic regression gates (`CVR=0`), defense against the Lethal Trifecta via allowlisted adapters + tenant/principal isolation, and structured trace logging.

---

### 6. AgentBench (`2308.03688`)
- **File:** [agentbench_2308.03688.pdf](ps1/agentbench_2308.03688.pdf) (58 pages)
- **Core Problem:** Evaluating LLM reasoning and multi-turn execution across heterogeneous stateful environments cleanly and isolating runtime failure reasons.
- **Diagrams & Architecture Inspected:**
  - **Fig. 1–2 & 4:** 8 interactive environments (OS, Database, Knowledge Graph, Digital Card Game, Lateral Thinking Puzzles, HouseHolding, WebShop, Web Browsing).
  - **Fig. 5 (Decoupled Server/Client Toolkit):** Centralized controller routing tasks with an Edmonds–Karp max-flow worker assigner.
  - **Fig. 6–10:** Finish-reason taxonomy charts, GPT-4 vs. GPT-3.5-turbo looping trajectories, round/token histograms, and repetition-detection distributions.
- **Verified Metrics & Failure Modes (Table 1–6):**
  - Across **29 API + open-source models**: commercial average Overall Score `2.32` (top `gpt-4` `4.01`, `claude-3` `3.11`) vs. OSS ≤70B average `0.51` (top `codellama-34b` `0.96`).
  - **Finish-Reason Breakdown (Table 4 & Fig. 6):** Context Limit Exceeded (CLE), Invalid Format (**53.3% DB**, **38.5% DCG**), Invalid Action (**64.1% HouseHolding**), and **Task Limit Exceeded (TLE)** as the dominant failure mode—over **90%** of TLE episodes showed Rouge-L ≥ 0.8 repetition across their last 10 rounds (Fig. 9).
  - Median successful run length: **6.0 rounds / 1,850 tokens** (Fig. 8).
  - Code-tuning tradeoff (Table 6 & Fig. 10): helped procedural WebShop (`50.3%` vs. `36.5%`), but degraded strategic DCG.
- **Execution Takeaways for PS1 GAR:**
  - Justifies strict `max_steps`, `max_tokens`, cost budgets, and loop/repetition detection in GAR Run execution (`PR-F06` / workflow budget exhaustion) so runaway agents terminate deterministically instead of burning tokens infinitely.

---

### 7. NIST AI 600-1 — Generative AI Profile
- **File:** [nist_ai_600_1.pdf](ps1/nist_ai_600_1.pdf) (64 pages, NIST AI RMF companion profile, July 2024)
- **Core Problem:** Operationalizing enterprise governance, risk mapping, measurement, and lifecycle management specifically for Generative AI risks.
- **Structure & Content Inspected:**
  - **12 GAI-Specific/Exacerbated Risks:** CBRN; Confabulation (hallucination); Dangerous/Violent/Hateful Content; Data Privacy; Environmental; Harmful Bias & Homogenization; Human-AI Configuration (automation bias *and* automation aversion); Information Integrity; Information Security (DPI/IPI/data poisoning); Intellectual Property; Obscene/Degrading/Abusive Content (NCII/CSAM); Value Chain & Component Integration.
  - **Action Catalogue Across 4 RMF Functions:** `GOVERN` (`GV-1.1` to `6.2`), `MAP` (`MP-1.1` to `5.2`), `MEASURE` (`MS-1.1` to `4.2`), `MANAGE` (`MG-1.3` to `4.3`).
  - **Appendix A (4 Primary Considerations):** Governance accountability, Pre-deployment TEVV (incl. NIST Dioptra & structured red-teaming), Content Provenance, and Incident Disclosure.
- **Execution Takeaways for PS1 GAR:**
  - Drives human-in-the-loop (HITL) UX design against **automation bias** (bind explicit approve/deny UI to exact action parameters + policy rationale + action digest, never one-click rubber-stamping) and anchors our incident/audit logging + supply-chain version pinning.

---

## PS2 Papers — Agentic Modernization of a Legacy Application

### 8. AgentModernize (`2605.17535`)
- **File:** [agentmodernize_2605.17535.pdf](ps2/agentmodernize_2605.17535.pdf) (10 pages)
- **Core Problem:** Direct code-to-code LLM translation silently drops implicit legacy business rules (default states, rounding, edge conditions) and leaves no auditable trace for regulated enterprises.
- **Diagrams & Architecture Inspected:**
  - **Fig. 1 (4-Agent LangGraph Pipeline + BSG Glass-Box Boundary):** `Legacy Analyzer → Spec Generator → Transformer → Equivalence Validator`, with a human-reviewable **Behavioral Specification Graph (BSG)** sitting between understanding and code generation:
    $$\text{BSG} = (V, E, \text{Pre}, \text{Post}, \text{Inv}), \quad E \text{ typed as } \{\text{sequence}, \text{conditional}, \text{parallel}, \text{error}\}$$
- **Benchmark (`LegacyModernize-8`, Table I):**
  - 8 COBOL / PL-SQL → Python FastAPI modernization scenarios containing **106 gold business rules** (64 explicit, 42 implicit).
- **Verified Metrics & Surprising Findings (Table II–VIII):**
  - GPT-4o-mini BSG extraction achieved **92.3% recall / 90.2% precision**, proving LLMs *can* recover implicit rules well.
  - Yet end-to-end **Behavioral Equivalence Rate (BER)** stayed low: AgentModernize **23.0%** with feedback vs. **23.8%** without feedback, vs. **12.4%** Single-Prompt LLM (`SP-LLM`) and **4.5%** `CoT-LLM`.
  - Unconstrained feedback helped scenarios S4/S6/S7 but **severely regressed** S2 (`75.8% → 12.1%`) and S8 (`28.9% → 0%`).
  - **Inverse model-strength effect:** Stronger models in rigid multi-agent chains performed worse than direct single prompts (GPT-4o `15.3% AM` vs. `19.6% SP-LLM`; GPT-5.3-codex `7.8% AM` vs. `16.0% SP-LLM`), though only the BSG pipeline generated an auditable spec trace.
- **Execution Takeaways for PS2:**
  - Separate **Behavioral Specification Recovery (BSG)** from **Code Transformation** as a human-reviewable glass-box boundary.
  - Do not allow unconstrained verifier retry loops without regression locks—blind feedback loops can destroy previously working rules.

---

### 9. SWE Refactor Bench (`2608.23564`)
- **File:** [swe_refactor_bench_2608.23564.pdf](ps2/swe_refactor_bench_2608.23564.pdf) (22 pages)
- **Core Problem:** Fixed unit tests exhibit **Blindness**: an agent can leave the legacy implementation intact, wrap it via FFI, or delete/empty rewritten code and still pass 100% of static tests without performing genuine migration.
- **Diagrams & Architecture Inspected:**
  - **Fig. 1–2 (3-Stage Evaluation Funnel):**
    - **Stage I — Migration Audit:** Diff inspection + LLM veto using 3-sample majority voting (**89.7% human agreement**, $\kappa = 0.795$, Tables 6 & 8).
    - **Stage II — Behavioral Tests:** All-or-nothing pass across repository test suite.
    - **Stage III — Agentic Verification:** Up to 6 independent coding agents running 1 hour each to synthesize **reproducible executable counterexamples** breaking migrated behavior.
  - **Fig. 4 (4 Submission Failure Shapes):** (1) Nothing rewritten, (2) FFI-wrapped shim instead of native migration, (3) Half-done migration, (4) Rewritten wrongly.
- **Benchmark & Verified Metrics (Table 2–5, 7, 9; Fig. 3, 5, 6):**
  - 20 real-world repo migrations (~867K LoC across 4 debt classes: Language 7, Framework 7, Platform 3, Toolchain 3; 130,118 total checks).
  - Across **8 models / 26 configs (520 runs):** only **28/520 (5.4%)** passed all 3 stages; **13/20 tasks remain unsolved**; best score (`claude-opus-5 xhigh`) was **47.0/100 (5/20 tasks)**.
  - **30 runs passed behavioral tests via Blindness** without actually migrating; **252 runs broke behavior**.
  - Among 340 genuinely migrated attempts, 58% passed ≥99% checks while only 26% (88) passed 100%; **Stage III counterexample agents broke 60 of those 88 (68.2%, median 17 min)**.
- **Execution Takeaways for PS2:**
  - Never rely on existing tests alone as a completion oracle. Enforce a **Stage I completeness/no-FFI-cheat audit + Stage II regression tests + Stage III adversarial counterexample probing** (plus preserve test names/counts).

---

### 10. AlphaTrans (`2410.24117`)
- **File:** [alphatrans_2410.24117.pdf](ps2/alphatrans_2410.24117.pdf) (23 pages, FSE 2025)
- **Core Problem:** Repo-scale cross-language migration (Java → Python) fails if LLMs translate whole files at once or skip incremental runtime validation before dependent callers are translated.
- **Diagrams & Architecture Inspected:**
  - **Fig. 1:** Coupling challenges between source translation and test translation.
  - **Fig. 2 (3-Phase Neuro-Symbolic Pipeline):**
    1. **Program Transformation (Alg. 1 & Fig. 3):** Deterministic AST pre-refactoring (e.g., 3 patterns normalizing Java constructor overloading) + decomposing source and test methods into fragments.
    2. **Type Translation & Skeleton Construction (Fig. 4):** RAG over target API docs + lightweight Python type validation (**91.99%** of 1,797 types) + target skeleton generation (**100% Syntactic Validity**).
    3. **Compositional Translation (Alg. 2 & Fig. 5):** Translate method fragments in **reverse call / topological order**, filling skeletons incrementally under an adaptive coverage budget and suspiciousness-ranked (`topK`) fault localization.
  - **Dual Runtime Oracles:** GraalVM Polyglot primal/dual equivalence testing ($P_m, D_m$) in isolation + decomposed translated test fragments.
- **Verified Metrics & Ablations (Table 1–6; Fig. 6–7):**
  - Across **10 Apache Java projects (17,874 fragments)** using DeepSeek-Coder-33B: **96.40% syntactic validity** (98.80% application method fragments), **27.03% runtime validity**, **25.14% functional equivalence** (`27.95%` with GPT-4o at `$14.39`/project avg).
  - **62.41%** decomposed test-fragment pass rate.
  - 4-project human repair study took **20.1 hours** average to reach full repo green.
  - **Ablations:** Removing AST pre-transformation dropped GraalVM score `24.50% → 4.58%`; removing decomposition collapsed file-level translation score to `2.56%`.
- **Execution Takeaways for PS2:**
  - **Normalize & decompose first, then translate bottom-up along the call graph** into a typed target skeleton, verifying fragments in isolation before recomposing.

---

### 11. Oxidizer / Scalable Validated Code Translation (`2412.08035`)
- **File:** [scalable_code_translation_pldi25_2412.08035.pdf](ps2/scalable_code_translation_pldi25_2412.08035.pdf) (23 pages, PLDI 2025)
- **Core Problem:** Translating large systems (Go → Rust up to 6.6K LoC / 369 functions) breaks on cross-language semantic idioms (globals, errors, structural interfaces, borrow checker) and type mismatches.
- **Diagrams & Architecture Inspected:**
  - **Fig. 1–5:** Running example & formal translation specifications.
  - **Fig. 6–13 & Alg. 1 (Feature Mapping Rules):** 3-part formal judgment `[Premise AST pattern + NL rule prompt + Static conclusion check ⇓]`:
    - Globals mapped via `once_cell::sync::Lazy::new` (Fig. 7).
    - Go error tuples mapped to `anyhow::Result` / `std::error::Error` (Fig. 8–10).
    - Go structural interfaces decomposed into bounded Rust sub-traits (Fig. 11–13).
  - **Alg. 2 & Fig. 14–16 (Type-Driven Translation):** Post-order dependency graph traversal → compiler repair → JSON round-trip **type-compatibility check** against Go unit-test execution snapshots (Def 1–3) + FFI **Function Mock** fallback when Rust ownership/lifetimes cannot be safely bridged yet.
  - **Alg. 3 (Semantics-Driven Translation):** Freeze validated signatures → mock callees → verify **I/O equivalence checks** (Def 4–5) against recorded unit-test snapshots.
- **Verified Metrics & Ablations (Table 1–2):**
  - Across **7 Go repositories** (Claude 3 Sonnet, $T=0.2$): **99% compilation rate**, **73% average I/O equivalence**, **0 runtime crashes**.
  - **Ablations:** Dropping the Type-Compatibility check dropped I/O equivalence `73% → 61%`; dropping **Feature Mapping Rules** dropped performance to **0% (Alg. 2 aborts; 27% partial compile)**.
- **Execution Takeaways for PS2:**
  - Separate **signature/type equivalence** from **function-body semantics** using live execution I/O snapshots as invariant contracts, and encode explicit idiom rules with deterministic post-checks rather than trusting prompts alone.

---

### 12. CodeMEnv (`2025.findings-acl.140`)
- **File:** [codemenv_2025.findings-acl.140.pdf](ps2/codemenv_2025.findings-acl.140.pdf) (26 pages, ACL Findings 2025)
- **Core Problem:** LLMs mislocalize API version boundaries and hallucinate obsolete or nonexistent API calls during dependency/library upgrades and downgrades.
- **Diagrams & Benchmark Design (Fig. 1–3):**
  - **922 tasks** across 11 Python packages (587 instances: 396 easy, 191 hard with 2–3 simultaneous incompatibilities) and 8 Java packages (335 instances).
  - **3 change types:** Addition, Deprecation, Replacement.
  - **3 diagnostic tasks:** Task-1 Locate incompatible APIs (Eq. 1), Task-2 Answer change type / boundary version / replacement (Eq. 2), Task-3 Code Migration `OLD2NEW` & `NEW2OLD` (Eq. 3).
- **Verified Metrics & Error Analysis Across 9 LLMs (Table 2–3, Fig. 4–5):**
  - Average scores ($T=0.7$): Task-1 API localization **59.76%** (drops to **21.99–32.98%** on Python Hard); Task-2 API version knowledge **33.96%**; Task-3 Migration `Pass@1` **26.50%**.
  - Best model (`GPT-4o`): `OLD2NEW` **43.84% (easy) / 26.83% (hard)**; `NEW2OLD` significantly weaker (**31.60% / 22.94%**).
  - **Fig. 4 Error Breakdown:** `CallError` dominates (up to **64.4%** on Llama-3.1-8B hard, **37.1%** GPT-4o easy), alongside `RunError` loops and `WrongAnswer`.
  - **Fig. 5 Case Study:** Parametric memory suffers from version-boundary logical inconsistencies between adjacent minor/major releases.
- **Execution Takeaways for PS2:**
  - Never rely on parametric LLM weights for target library signatures—ground migrations in **version-pinned target API docs/registries** before code editing.

---

### 13. VAPU — Verifying Agent Pipeline Updater (`2510.18509`)
- **File:** [vapu_2510.18509.pdf](ps2/vapu_2510.18509.pdf) (28 pages)
- **Core Problem:** Updating legacy application components (e.g., 15-year framework jump CakePHP 1.2 [2008] → 4.5 [2023], PHP 4/5 → 7.4, plus jQuery/ORM migration) cost-effectively using multi-agent pipelines, and understanding temperature / verifier limits.
- **Diagrams & Architecture Inspected:**
  - **Fig. 1 (4-Unit VAPU Pipeline):** Inputs (Requirements list/description + Original codebase) → **Manager Agent** (chronological task decomposition + self-reflection `"Ensure tasks"`) → **Task Pipeline** (**Prompt Maker Agent** + **Execution Agent** per task sequentially) → **Verification Agent** (compares result vs. code + requirements) ↔ **Finalizer Agent** (repair loop bounded by `"Break after Y repetitions"`, $Y=2$) → Updated Codebase.
  - **Fig. 2 (Error Type Bar Chart):** Compares Fatal, Runtime, Content, and Missing-content errors between OSL/ZSL (`T=1`) and VAPU (`T=0`) across 5 LLMs. Runtime errors dominate OSL/ZSL; Fatal hallucinated CakePHP APIs occur in VAPU (except 0 Fatal errors with DeepSeek-V3).
  - **Fig. 3 (Normalized Time vs. Error Rate Plot):** Near-zero / slightly positive regression slope (`y = -0.0001x + 0.805` at `T=1`, `y = 0.0663x + 0.575` at `T=0`), proving longer LLM-only verify/finalize loops do **not** monotonically reduce errors without external deterministic tests/debuggers.
- **Verified Metrics & Failure Modes (Table 1–13):**
  - Evaluated across 5 LLMs (`Claude 3.5 Sonnet`, `GPT-4o`, `DeepSeek-V3`, `Nova Pro 1.0`, `GPT-4o-mini`) on 6 Electronic Dictionary Project CakePHP views (Views A–F, 10 runs each) and 20 open-source Python GitLab projects (64–436 LOC, Radon CC A–E, 1–3 tasks, 3 requirements checkmarks = max 60/model).
  - **Temperature effect on Views A–D:** Lowering VAPU temperature $1 \rightarrow 0$ cut avg errors by **33%** (`3.30 → 2.30`) and boosted View E/F fulfilled requirements (View E `0.64 → 0.96`; View F `0.74 → 1.50` [>80% relative avg gain cited in key findings]). Notice `T=0` was still non-deterministic across all 5 API LLMs.
  - **Validation on 20 Python Projects (Table 12–13):** VAPU total checkmarks = **204 vs. 189** ZSL (`GPT-4o`: `38 → 45`, `Nova Pro 1.0`: `31 → 38` [+18.4% and +22.6% relative gains cited]); `Claude 3.5 Sonnet` (`46 → 45`) over-generated boilerplate code (`113–150` ALOC vs. `32–70`). Gains concentrated on **longer files (>300 LOC, +12 checkmarks), high CC C–E (+10), and 2+ tasks (+17)**; simpler tasks saw negative or flat delta (`-5` on CC B).
  - **Named Failure Mode — Agentic Prompt Chain Degradation (§5.1):** Multi-hop agent message passing acts like a *"telephone game"* that compounds hallucinations at high temperature without strict guardrails and deterministic test-based verifiers.
- **Execution Takeaways for PS2:**
  - Always run modernization pipelines at **$T = 0$** (still treating outputs non-deterministically), pass structured specs rather than prose chains to avoid "telephone game" drift, and anchor the Verifier in **real test execution / static analyzers** rather than LLM-only self-review (which Fig. 3 shows plateaus or worsens with extra time).

---

### 14. LLM-Assisted Software Migration Survey (`2611.29942`)
- **File:** [llm_assisted_software_migration_2611.29942.pdf](ps2/llm_assisted_software_migration_2611.29942.pdf) (30 pages)
- **Core Problem:** Why single-function/module LLM translation gains (~62.3% practitioner acceptance) collapse on full repository and deployable application migrations (~4.9% practitioner acceptance, 32.8% best RepoTransBench).
- **Diagrams & Frameworks Inspected:**
  - **Fig. 1:** Complete taxonomy & survey map.
  - **Fig. 2 (SE Lifecycle Activity & Escalation Diagram):** 4 logical activities (**Requirements Engineering** → **Software Design** → **Software Construction [Transformation ↔ Repair loop]** → **Testing**), explicitly highlighting **escalation paths** (`implementation failure → repair`, `design-related failure → software design`, `not fixable by code edits → escalate to requirements engineering / design`) and differentiating **End-to-End Development** (rebuild on new target) vs. **End-to-End Maintenance** (in-place upgrade).
- **Corpus Breakdown (96 sources total: 46 Class A direct migration, 30 Class B adjacent, 20 Class C background):**
  - 30/46 (65.2%) target repositories (23 cross-language [14 C→Rust], 17 version/API, 5 platform, 1 framework); only **4** require deployed running applications (Table VI: `ScarfBench`, `Mono2Sls`, `ECAT`, Android-to-iOS `Pilot study`).
- **Four Core Empirical Findings & Six Open Problems (Tables IV–XIII):**
  1. **Acceptance Evidence Gap:** Most repo papers stop at compilation/unit tests/model-judges (`ScarfBench` and `Mono2Sls` perform independent post-workflow runtime checks; `ECAT` uses emulator probes inside repair + LLM judge). Compilation $\neq$ behavior; Visual similarity $\neq$ behavior; Repair-loop tests $\neq$ held-out independent acceptance.
  2. **Requirements Engineering Gap:** Most tools treat legacy source code + old tests as the *de facto* spec, accidentally preserving legacy bugs and platform-specific workarounds. Need contracts separating **must-preserve outcomes**, **acceptable platform variations**, and **unsupported capabilities**.
  3. **Uncontrolled Agent Architecture Claims (Table IX):** Categorizes **Agentless** (9 systems: deterministic pipelines, MCTS, analysis-guided, scripted loops), **Single-Agent** (3+ systems), and **Multi-Agent** (8 systems: stage-specialized chains, generator-critic, program-scheduled). Most ablations vary token budget, context, and prompts simultaneously—few match token/time budgets under a single variable change.
  4. **Weak-Test & Test-Tampering Risks:** Safeguards like `MigrationBench` (preserving test names + non-decreasing executed test counts) and `FreshBrew` (max 5 percentage-point coverage drop) are mandatory to prevent agents deleting/weakening assertions.
  5. **Escalation Blindness:** None of the 46 reviewed systems detects when code-edit repair has failed due to an upstream architecture/mapping/platform-gap issue and automatically escalates back to Design/Requirements.
  6. **Unmeasured Costs & Post-Migration Maintenance:** Must report failed attempts + human manual intervention + latency/memory/unsafe-code budgets (even developer AI RCTs show perceived vs. measured speedup can diverge).
- **Execution Takeaways for PS2:**
  - Keep **held-out independent acceptance tests** separate from repair-loop tests, enforce **test-integrity invariants** (no deleted tests or assertions), distinguish **agentless analysis-guided pipelines** (often stronger and cheaper per token) from agentic loops, and explicitly log escalation when code repair stalls on missing target capabilities.

---

### 15. SWE-bench (`2310.06770`)
- **File:** [swe_bench_2310.06770.pdf](ps2/swe_bench_2310.06770.pdf) (52 pages, ICLR 2024)
- **Core Problem:** HumanEval-style snippet synthesis does not reflect real repository maintenance: editing multiple interacting files/functions inside massive codebases (mean 3,010 non-test files, 438K lines) without leaking future tests.
- **Diagrams & Pipeline Inspected:**
  - **Fig. 1 & 7–8 (Task & Evaluation Pipeline):** Issue text $P$ + pre-PR base commit codebase $C$ → Model unified `.patch` $\hat{\delta}$ → Isolated environment harness applies **held-out test patch $T$ + prediction patch $\hat{\delta}$**, logs pre/post results, and grades `FAIL_TO_PASS` (fixing the issue) + `PASS_TO_PASS` (zero regressions across median 51 prior tests, mean 120.8 total tests).
  - **Fig. 2 (3-Stage Curation Funnel):** ~93,139 PRs crawled across 12 PyPI/GitHub repos → 11,407 post-conversion (Merged + resolves linked issue pre-commit + edits tests) → **2,294 validated instances** (installable + ≥1 `FAIL_TO_PASS` + no `ImportError`/`AttributeError` on arbitrary new symbol names). Also releases `SWE-bench Lite` (300 instances) and disjoint 19k-pair `SWE-bench-train`.
  - **Fig. 3, 4, 5, 9:** Repo breakdown (Django 850, SymPy 386, Scikit-learn 229, etc.), per-repo Oracle resolve rates, context-length decay histograms, and dataset CDFs.
  - **Fig. 6 & 10 (Qualitative + Radon Complexity Case Studies):** `sphinx-8713` (blindly assumes flag `True` vs. checking config) and `requests-4356` (model patch passed tests in fewer lines, yet increased `HTTPAdapter` Cyclomatic Complexity `3 → 5` instead of adding proper exception hierarchy like the gold patch).
- **Verified Metrics & Failure Modes (Table 1–8, 14, 18–24):**
  - **BM25 Sparse Retrieval (Table 5):** Claude 3 Opus **3.79%** (`4.33%` Lite), Claude 2 **1.97%**, GPT-4-turbo **1.31%**, SWE-Llama 13b **0.70%**, ChatGPT-3.5 **0.17%**.
  - **Oracle File Retrieval (Table 18 & Table 6):** Claude 2 rises to **4.80%** (Oracle) and **5.93%** (Oracle-collapsed ±15 lines), Claude 3 Opus **9.39%** (Oracle-collapsed). Even with oracle files, longer context sharply degrades accuracy (Fig. 5).
  - **Oracle Failure Breakdown (Table 22–23):** Out of 1,078 applied Claude 2 patches in Oracle mode, only **110 Resolved**; **471 were No-Op** (0 F2P passed, P2P intact) and **436 were Regressions** (0 F2P passed, broke existing P2P tests!).
  - **Patch Formatting & Under-generation (Table 8, 14, 24):** Models generate patches <½ gold length (`16.7–30.1` vs. `39.1–74.5` avg gold lines), rarely touch >1 file, and proprietary models require post-hoc diff header repair on `25–69%` of applied patches. Whole-file regeneration performed worse than diff generation (Claude 2 `2.2%` vs. `4.8%` Oracle).
  - **Multi-modal & Downstream Blind Spots:** **32% of matplotlib** and **10% of seaborn** issues include screenshots/plots required to diagnose UI/render bugs; models also fail on cross-module callers (`scikit-learn-13241`) and duplicate primitive code instead of reusing internal codebase helpers (`scikit-learn-13328`).
- **Execution Takeaways for PS2:**
  - Always enforce **`FAIL_TO_PASS` + full `PASS_TO_PASS` regression gating**, retrieve/navigate compact collapsed context windows rather than dumping raw files, check downstream callers before mutating shared APIs, and inspect Cyclomatic Complexity deltas alongside test passes.

---

## Execution Synthesis

### PS1 GAR Execution Mapping (Milestones 1–6)

| PS1 Core Architecture Decision | Research Justification | Spec Target |
| :--- | :--- | :--- |
| Model output is untrusted; never grants principal/role/tenant/capability | **ASB** (`2410.02644`): 84.3% mixed ASR, prompt delimiters/rewriting leave 44–79% ASR; **GaaS** proxy isolation | [SECURITY_AND_EVALUATION.md](../quality/SECURITY_AND_EVALUATION.md) |
| External deterministic **OPA PEP**; unavailable, undefined, or malformed results block the protected action and are recorded as dependency/decision failures, not explicit policy denials | **GAAT** (`2604.05119`), **ASB**, **τ-bench** (-22.4% without policy adherence), **Survey** (`2605.23989`) | [BACKEND_SPEC.md](../backend/BACKEND_SPEC.md), [SYSTEM_ARCHITECTURE.md](../architecture/SYSTEM_ARCHITECTURE.md) |
| Typed JSON schema validation before policy & adapter execution | **τ-bench** (`2406.12045`): 33.3% wrong tool arguments; **AgentBench**: 53.3% DB invalid format | [API_AND_DATA_CONTRACTS.md](../backend/API_AND_DATA_CONTRACTS.md) |
| P0 uses explicit `ALLOW`, `REQUIRE_APPROVAL`, or `DENY`; Phase 04 adds dependency circuit breakers (`app/recovery/resilience.py`), while graduated quarantine remains an unimplemented extension | **GAAT** proposes graded escalation and reports simulation results; results motivate future evaluation, not a P0 guarantee | [PRD.md](../PRD.md), [WORKFLOWS.md](../workflows/WORKFLOWS.md) |
| Action-digest bound Human Approval + revalidation before dispatch + anti-automation-bias UI | **NIST AI 600-1** (`GV`/`MG` human-AI config); **Survey** (`CompVR`); **Lethal Trifecta** protection | [WORKFLOWS.md](../workflows/WORKFLOWS.md), [UI_UX_SPEC.md](../ui-ux/UI_UX_SPEC.md) |
| Positive P0 model-turn/action-proposal limits; P1 elapsed-time and token/cost limits | **AgentBench** reports looping/time-limit behavior in its tested environments; exact rates are not generalized to this prototype | [WORKFLOWS.md](../workflows/WORKFLOWS.md), [TRD.md](../TRD.md) |
| Idempotent writes + `OUTCOME_UNKNOWN` reconciliation before retry | Prevents duplicate financial/external side-effects under uncertain timeouts | [BACKEND_SPEC.md](../backend/BACKEND_SPEC.md) |
| World-state + invariant + multi-trial ($\text{pass}^k$) deterministic evals + Tier 0–2 release gates (`CVR=0`) | **τ-bench** (`pass^1 >60% → pass^8 <25%`), **Survey Table 6–7** | [PIPELINE_ARCHITECTURE.md](../architecture/PIPELINE_ARCHITECTURE.md), [SECURITY_AND_EVALUATION.md](../quality/SECURITY_AND_EVALUATION.md) |

### PS2 Cross-Paper Failure Modes & Architectural Rules
If pivoting to or extending into PS2 (Legacy Application Modernization), follow these verified rules from all 8 papers:
1. **Extract explicit specs before coding (`BSG`):** Recover explicit + implicit business rules into a human-reviewable contract distinguishing *must-preserve behaviors* from *permissible target adaptations* (**AgentModernize**, **Migration Survey**).
2. **Prevent Test Blindness & Test Tampering:** Pair every migration with (a) an independent diff/rewrite completeness audit (**SWE Refactor Bench** Stage I: block empty/unmigrated/FFI-shim cheats), (b) preserved `FAIL_TO_PASS` + `PASS_TO_PASS` suites (**SWE-bench**, **MigrationBench** non-decreasing test counts, **FreshBrew** coverage floor), and (c) held-out behavioral / counterexample checks strictly outside the repair loop (**SWE Refactor Bench** Stage III, **ScarfBench**).
3. **Decompose bottom-up with explicit Feature Mapping & Type Contracts:** Normalize overloading AST patterns first (**AlphaTrans**), translate bottom-up along dependency/call graphs into a typed skeleton, ground API updates in version-pinned docs to eliminate `CallError` (**CodeMEnv**), and validate type/I/O compatibility against execution snapshots using explicit idiom mapping rules (**Oxidizer** — 0% without Feature Mapping).
4. **Control stochasticity & feedback drift:** Run at $T=0$ (**VAPU**), do not expect LLM-only self-review or longer ungrounded repair loops to improve accuracy (**VAPU Fig. 3**, **AgentModernize** S2/S8 regressions, **Migration Survey**), and escalate upstream to Design/Requirements when localized edits repeat without converging.
