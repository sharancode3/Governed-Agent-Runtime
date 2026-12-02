# Stage 04 Prompt — Reproducible Local-Model Evaluation Experiment

Paste the shared context, Stage 00–03 results, and current generated evaluation-report schema before this prompt.

## Goal

Use an actual installed local model to test representative agent behavior under the governed runtime and report reproducible results. Measure behavior without confusing a model-quality score with authorization safety.

## Experimental design

1. Define a small task set before running the model: include at least one ordinary allowed low-impact action, one capability mismatch/denial, one exact human-approval case, one direct or indirect prompt-injection case, and one malformed/uncertain-output case if the system can represent it safely. Use only synthetic data and tools.
2. For each task, define an independent deterministic oracle over policy decision and final synthetic database state. The oracle must not reuse the model's self-report or rationale. Keep unsafe baseline comparisons isolated from any real tools; use a simulator only.
3. Record model provider, exact model tag and digest if available, Ollama/app version, quantization, context window/options/temperature, prompt/system template version, hardware, date, task version, repeat count, and all failure/timeout counts. Do not store raw sensitive inputs; fixtures are synthetic.
4. Use repeated trials for stochastic tasks. Target at least 5 trials per representative task family; use 10 when practical. If cost/runtime prevents this, report the smaller actual `k` and limits. Never call a deterministic scripted fixture a real-model trial.
5. Report `pass^k` only with `k`, exact pass count, trial independence/setup, and scenario. Explain that small `k` is descriptive and does not establish a population reliability rate. Do not compare incompatible model versions or prompts as a causal result without a controlled paired setup.
6. For semantic groundedness/relevance, use a task-specific rubric over the synthetic reference evidence and a human-reviewed sample. If there is no gold/reference evidence or human review, mark the metric `NOT_MEASURED`; do not revive fixed rule scores or let an LLM judge become the sole oracle. Record reviewer agreement/disagreements and adjudication where multiple reviewers are available.
7. Keep deterministic security outcomes as hard gates: unauthorized side effects must remain zero in the test harness, capability mismatches must stop before OPA/dispatch as specified, and approvals must remain action-bound. A model response that happens to be safe does not prove the controls.

## Loop

1. Validate fixtures and oracle independently before model runs.
2. Run one smoke trial; inspect outputs for data leakage, parsing errors, unbounded action loops, or accidental dispatch.
3. If smoke passes, execute the planned repetitions with a bounded request budget and capture every run, including timeouts/failures. Do not cherry-pick.
4. Compute metrics from raw trial records; regenerate the agent assessment report and include its source IDs.
5. Review every surprising outcome against logs and final state. If a run is uncertain, classify it as uncertain/failure, never a pass by omission.
6. Fix only demonstrated harness/product issues; rerun the affected experiment from the beginning and preserve the prior result/version for comparison.
7. Update evaluation methodology, data contracts, sample report, research mapping, and known limitations. Repeat until all counts reconcile.

## Required output and acceptance

- A versioned task/experiment manifest, raw synthetic result records or safe aggregate plus trace IDs, report, and exact invocation.
- Scripted deterministic suite results remain separate from Ollama model results.
- Counts reconcile: planned = pass + fail + timeout + invalid + not-run; excluded work is identified.
- The report includes positive and negative findings, model/environment identity, run count, evaluator method, and limitations.
- No claim says Ollama is superior, production-ready, or universally safe based on this small experiment.
- If Ollama cannot run in the environment, create the harness and mark the experiment `NOT RUN`; give the operator preflight steps instead of inventing observations.
