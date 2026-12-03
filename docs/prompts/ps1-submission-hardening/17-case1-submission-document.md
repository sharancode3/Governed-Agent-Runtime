# Prompt 17 — Case 1 Competition Submission Document

## Mission

Create a concise, polished, evidence-backed submission document for IISc–Sonata Case 1, **Resilient and Governed AI Agent Platform**. The document must explain the actual Governed Agent Runtime (GAR) prototype clearly to an evaluator who has not seen the codebase. It should look professional and calm, make the strongest verified case for the solution, and avoid dense or decorative content.

This is a **documentation and submission-artifact task only**. Do not change application code, tests, policies, database state, or deployment configuration. Do not claim that a feature exists because an older prompt or agent report says it does. Verify important statements against the current repository and evidence.

## Required source reading and authority

Read the official Case 1 brief and rubric first:

- Official PDF, if available: `C:\Users\tms10\Downloads\Sonata-IISc Day_Sonata_AI_Internship_Case_Problems.pdf`.
- Repository source-of-truth and index: `docs/README.md` and `docs/PRD.md`.
- Technical and evidence sources: `docs/TRD.md`, `docs/architecture/SYSTEM_ARCHITECTURE.md`, `docs/architecture/PIPELINE_ARCHITECTURE.md`, `docs/backend/BACKEND_SPEC.md`, `docs/backend/API_AND_DATA_CONTRACTS.md`, `docs/workflows/WORKFLOWS.md`, `docs/quality/SECURITY_AND_EVALUATION.md`, `docs/quality/SUBMISSION_EVIDENCE_AND_RUNBOOK.md`, `docs/quality/SAMPLE_AGENT_ASSESSMENT_REPORT.md`, `docs/quality/LOCAL_MODEL_EVALUATION_REPORT.md`, and `docs/quality/CAPACITY_BENCHMARK_REPORT.md`.
- Research sources: `docs/RESEARCH_BASIS.md` is the PS1 design authority; use `docs/papers/PAPER_SUMMARIES.md` and the primary sources it links to for supporting details.
- Verify any implementation or result claim against the relevant current source, migration, generated report, or runbook evidence. Treat historical prompt files and past agent summaries as navigation only.

If the official PDF is unavailable, do not invent requirements. Use the reconciled repository documents as the available interpretation, clearly record that limitation in the final handoff, and continue with claims that can be supported.

## Deliverables and file location

Create these artifacts under a new `submission/` directory at the repository root:

1. `submission/GAR_Case1_Submission.docx` — editable source document.
2. `submission/GAR_Case1_Submission.pdf` — final shareable PDF exported from that source.
3. `submission/FORM_BRIEF_DESCRIPTION.txt` — a separate copy-ready response for the required **Brief Description of the Solution** field on the registration page.

Keep any temporary render files outside the committed deliverables and remove them after visual review. Do not add a one-off generator script unless the existing document tools require it; if a temporary helper is necessary, do not leave it in the repository. Do not create additional decorative assets or alternate versions unless a real submission requirement calls for them.

Before laying out pages, inspect the official brief and submission page for any page limit, description character limit, required fields, or format rules. The user-provided screenshot shows DOCX, XLSX, PPTX, and PDF as accepted upload formats and a **10 MB maximum file size**; target the PDF as the upload artifact and verify it is below that limit. The screenshot does not establish a page limit or description character limit, so do not invent either. Otherwise target **eight concise A4 portrait pages**, including the cover and references. If the official limit is shorter, combine sections carefully while preserving required deliverables and readable type; do not solve the limit by shrinking text until it is illegible. The official page could not be fetched during prompt preparation, so treat the screenshot as the available form evidence and recheck the live form before final export/upload if possible.

Write `FORM_BRIEF_DESCRIPTION.txt` as a distinct, polished **80–120-word** summary unless the form shows a stricter character limit. Use the exact selected problem statement and solution title; summarize the problem, GAR's approach, and what the prototype demonstrates. Do not copy the full executive summary or include unsupported claims. Do not submit the form or upload files on the user's behalf.

## Verified project identity, links, and contact handling

- Official problem statement title: **Resilient and Governed AI Agent Platform**.
- Solution title entered in the form: **Governed Agent Runtime**. In the document, introduce it as **Governed Agent Runtime (GAR)**. Describe it as the team's working solution name, not an official Sonata product or a proven industry product.
- Participant name visible in the provided registration context: **Sharan S**.
- Institutional email visible in the provided registration context: **sharans.cs24@bmsce.ac.in**. Confirm exact spelling/capitalization against available registration material before export.
- The submission form screenshot shows **BMS College of Engineering**, **Computer Science and Engineering**, **Year 3**, and **Karnataka**. Use these exact values in the participant block after checking for consistency with registration material.
- Phone: no number is supplied in the repository context. Do not invent one and do not leave a visible `[PHONE]` placeholder in the final PDF. Omit the phone field unless an actual number is already supplied in authoritative registration material.
- GitHub repository, verified from the configured remote: `https://github.com/sharancode3/Governed-Agent-Runtime`.
- Live application URL supplied by the user: `https://governed-agent-runtime-web.vercel.app/runs`.

Make the GitHub and demo labels clickable in both DOCX and PDF. Label the latter **Prototype demo** or **Live prototype**; do not promise uptime or imply that every backend integration is externally hosted and production-ready. Add a small QR code only if it can be generated reliably, scanned from the final PDF, and does not crowd the page; clickable text links are sufficient.

## One-sentence solution thesis

Use a concise thesis along these lines, adjusting only if current evidence requires it:

> GAR connects synthetic agent inventory and explainable risk tiers to a governed runtime, separated evaluation evidence, and operator-led containment and recovery. Model output proposes actions; server-side controls decide whether an action may proceed.

The differentiator is this **closed evidence-and-control loop**, not a claim of a novel model or a dashboard alone. Explain that the prototype integrates inventory/risk, runtime enforcement, assurance evidence, and operations while preserving a clear boundary between untrusted model behavior and authorization.

## Required claim boundaries

Use these boundaries consistently throughout the document:

- The roughly **500 inventory records are synthetic catalog records**, not 500 live discovered, production-connected, or executable agents.
- The executable demonstration is a bounded synthetic expense workflow with two seeded profiles (`expense_assistant@v1` and `expense_reader@v1`), plus any additional profile only if verified in current code and evidence.
- The model provider is behind an adapter. The scripted deterministic adapter is the default; Ollama and Gemini are optional adapters only where the current setup and evidence support that wording.
- Synthetic expense tools create no real payment or business-system side effects.
- The prototype uses a local/single-node demonstration setup. Do not claim production SSO, live cloud discovery, real ERP/payment integrations, vendor billing, multi-region failover, or enterprise deployment unless current code and evidence prove the specific claim.
- A finite test set does not prove universal safety or immunity to prompt injection. State measured scope, profile/model/version, sample size, and limitations.
- Keep deterministic offline oracles, stochastic local-model trials, sampled online checks, and human review distinct. Never combine their counts or call a model grader an authorization mechanism.
- Report semantic groundedness/relevance/hallucination as **not measured** when the evidence says `null` or no calibrated evaluator exists. Report live provider cost as unknown/null when no real price source is configured.
- Clearly label each capability as **implemented**, **synthetic/simulated**, **optional**, **not measured**, or **future production integration** where that distinction matters.
- Do not transfer results, percentages, guarantees, or certification from a research paper to GAR.

## Eight-page content plan

Each page should make one point, use a small number of short sections, and leave enough whitespace to read comfortably. Keep prose concise. Prefer a diagram, a compact table, or a short callout only when it clarifies evidence or a decision.

### Page 1 — Problem, proposed solution, and participant

**Purpose:** Let an evaluator understand the challenge and the solution in under half a minute.

Include:

- A small eyebrow: `IISc–Sonata Innovation Challenge | Case 1`.
- Large solution title: **Governed Agent Runtime (GAR)**. Keep the form's title field as **Governed Agent Runtime** to match the screenshot.
- The exact official problem statement title, visually distinct from the solution title.
- One short problem statement: enterprise tool-using agents can produce actions that cross capability, data, approval, or cost boundaries; monitoring after the fact is insufficient.
- The one-sentence solution thesis above, followed by at most three short phrases: **Inventory & risk → Runtime controls → Evidence & recovery**.
- Participant block in a quiet top-corner or footer position: verified name, verified institution, and institutional email. Include a phone only if verified; otherwise omit it.
- Two compact clickable links: **GitHub repository** and **Prototype demo**.

Do not add a long abstract, fabricated team members, sponsor logos, decorative stock art, or claims such as “fully autonomous enterprise governance.” This is a cover plus executive summary, not a blank title slide.

### Page 2 — Application architecture

**Purpose:** Show where the trust boundary is and how components integrate.

Use the existing presentation diagram:

- Preferred image: `docs/architecture/GAR-presentation-architecture.png`.
- Editable/vector source if the document tool handles it cleanly: `docs/architecture/GAR-presentation-architecture.svg`.

Place it large and centered. Preserve its aspect ratio, white space, labels, monochrome styling, and connectors. Do not stretch, crop, redraw, recolor, or cover it with text. Use the PNG if SVG rendering risks missing fonts or broken symbols.

Under or above the image, add only **two or three explanatory lines** covering:

1. The React/TypeScript workspace calls the modular FastAPI control plane; PostgreSQL stores durable profiles, runs, approvals, and evidence.
2. Model proposals are untrusted and pass through strict validation, the registered-capability gate, fail-closed OPA/Rego, and exact-action human approval before the synthetic tool adapter can act.
3. Redacted telemetry and separated evaluation feed incident, recovery, and command-center views.

Include a compact stack strip only if space remains: **React + TypeScript/Vite · FastAPI/Python · PostgreSQL · OPA/Rego · scripted model by default; optional Ollama/Gemini adapters**. Verify current versions/configuration before naming them. Do not turn this page into a paragraph-heavy technology inventory.

### Page 3 — Full agent lifecycle workflow

**Purpose:** Satisfy the brief's lifecycle requirement; make clear that GAR is a governed operating loop, not just a runtime gate.

Create a clean, original vector workflow from `docs/workflows/WORKFLOWS.md` and `docs/PRD.md`. This should be a readable flow diagram, not Mermaid source, ASCII art, or a screenshot of code. Keep it to roughly seven stages:

1. Discover/catalogue agent metadata.
2. Assess provenance, guardrail posture, and explainable risk tier; unknown evidence must stay unknown.
3. Register an immutable profile version and declared capabilities.
4. Run offline evaluation/security gates and an authorized activation decision.
5. Execute tasks through the governed runtime.
6. Observe redacted traces, sampled evaluations, incidents, cost/capacity signals, and human feedback.
7. Contain/recover, revise or roll back the profile, re-evaluate, and continue or retire only where the current lifecycle supports it.

Show approval/evaluation gates and one feedback loop from monitoring back to reassessment. Visibly distinguish implemented prototype steps from simulated inputs or future production integrations. Do not present real cloud discovery, retirement, multi-region recovery, or other unsupported lifecycle automation as implemented. Use restrained labels and only essential decision branches.

### Page 4 — Runtime action workflow

**Purpose:** Explain the precise path from user request to safe result, including fail-closed decisions.

Use the existing image:

- `docs/architecture/GAR-runtime-workflow.png`.

The image is a **runtime action workflow**, not the entire agent lifecycle. Keep its full height visible, preserve its monochrome style and aspect ratio, and do not crop or distort it. It already has a title; avoid adding a second large title that wastes page space. Add a short caption below it: **“Runtime action path inside the broader agent lifecycle (Page 3).”**

If this image cannot remain legible on the required page size, create a faithful vector/layout adaptation from the current workflow and code, then inspect it against the image. Do not silently omit or simplify the capability gate, OPA fail-closed behavior, approval binding/revalidation, or the no-dispatch denial path.

### Page 5 — Methodology, evaluation, security, and governance

**Purpose:** Address the most important evaluation and responsible-design rubric areas without mixing different kinds of evidence.

Use a compact **four-row evaluation table** with at most three columns: `Evidence lane`, `What it checks`, `How it is used / limit`.

- **Deterministic offline:** versioned scenario catalog, adversarial cases, and final synthetic-state oracles; this is the reproducible release/security gate.
- **Local-model trials:** named model and repeat count; measure representative behavior separately from the deterministic gate. Report negative model behavior honestly when applicable, alongside containment results.
- **Sampled online checks:** risk-tiered sampling and structural rule-consistency checks; advisory monitoring only. Keep semantic scores null if no reference-grounded calibrated judge exists.
- **Human review:** adjudicate flagged or ambiguous samples; record rubric, reviewer count, disagreements, and outcome. Human review does not replace deterministic enforcement.

Add a small security/governance strip or numbered sequence with only the core controls: server-derived identity and pinned profile version; typed schema and bounded budgets; independent capability check; fail-closed OPA; exact-action approval and revalidation; scoped synthetic adapter; idempotency/reconciliation; redacted audit trail. Do not imply the model or LLM grader grants permissions.

Add a compact research-to-design table with **no more than three sources** on this page: source/concept → GAR design choice → limitation. Likely sources from `docs/RESEARCH_BASIS.md` are NIST AI 600-1 for lifecycle risk management, τ-bench for final-state/repeated-task evaluation, and Agent Security Bench for adversarial test categories. Use OWASP or OpenTelemetry on this page only if directly relevant and space permits. Confirm source title, author/organization, venue/year, and maturity against the primary source. Explain what each source informed; never claim it validates or certifies GAR.

### Page 6 — Worked scenario and Sample Agent Assessment Report

**Purpose:** Make the architecture concrete and show evidence rather than promises.

Show one short, high-impact synthetic finance/expense scenario. A useful sequence is: an untrusted or over-capability proposal arrives → the backend checks the registered profile capability and policy → the action is denied or requires exact human approval → no synthetic tool dispatch occurs until authorization passes → the run, decision, and final state are recorded. Include one resilience branch only if supported by current evidence, such as a policy dependency failure stopping protected dispatch and routing the issue to operator recovery.

Include a small **assessment-report excerpt**, not the entire report. It should show:

- profile/version and risk tier;
- deterministic scenario result and exact denominator;
- local-model result in its own separate lane, including model, repeat count, and any negative behavior;
- incident/recovery or telemetry evidence if present;
- semantic-quality and real provider-cost status when unknown;
- one prioritized residual risk and next action.

Use the latest verified artifacts in `docs/quality/`, including the Sample Agent Assessment Report, local-model report, and capacity report. Reconcile counts and source identifiers before copying them. Every number must be traceable to a current report/run ID and labeled with its scope. Do not lift old numbers from this prompt or historical conversations. If an evidence item is missing, show `not measured` or omit it; never fill gaps with a target or guess.

### Page 7 — Feasibility, cost, scale, impact, and roadmap

**Purpose:** Show what is feasible now, what the prototype demonstrates, and what a responsible next step would require.

Use a compact **Now / Evidence / Next** table, no more than three columns and four rows, covering:

- Fleet coverage: synthetic 500-record catalog versus the small number of executable profiles.
- Integration: modular FastAPI + PostgreSQL + separate OPA service + provider/tool adapters; local synthetic connectors versus future real enterprise connectors.
- Cost and capacity: synthetic rate card and measured local benchmark only; real provider prices remain unknown where unconfigured; no fabricated savings or ROI.
- Operational rollout: current local single-node prototype and tested fault drills versus future IdP, production integrations, external alerting, and deployment-specific failover work.

Add a short impact statement focused on who benefits and what changes operationally: operators gain traceable enforcement and recovery evidence; approvers see the exact proposed action; owners can compare risk and evaluation evidence before activation. State this as expected value, not measured business impact.

Show a simple three-step roadmap: **prototype evidence → controlled pilot with real owners/data boundaries and connector contracts → production readiness after identity, integration, load, privacy, and incident requirements are validated**. Mark roadmap items as future work. Do not claim the 500 synthetic rows prove 500-agent throughput, claim scalability without benchmark context, invent savings, or state production readiness.

### Page 8 — References

**Purpose:** Make technical claims auditable without turning the submission into a literature survey.

Include only the sources cited in the document, ideally **five to seven**. Prefer the primary paper, standard, or official documentation. For each entry give the verified author/organization, exact title, venue or document number, year, and a clickable DOI/URL. Cite sources inline on the relevant pages with short numeric markers such as `[1]`.

Select from the PS1 sources in `docs/RESEARCH_BASIS.md`, such as NIST AI 600-1, τ-bench, Agent Security Bench, OWASP LLM risk taxonomy, OpenTelemetry GenAI conventions, and official OPA documentation. Do not include PS2 legacy-modernization references. Label preprints, workshop papers, standards, and official guidance accurately. Keep the final page clean and readable; do not pad references or add sources that were not used.

## Visual and writing system

- A4 portrait, white background, consistent margins and page numbers; keep diagrams within safe print margins.
- Match the existing architecture/workflow images: **monochrome black/charcoal text and icons, light-gray borders, restrained gray fills**. Do not add bright colors, gradients, shadows, decorative illustrations, or inconsistent icon styles.
- Use one sans-serif family such as Arial or Aptos throughout. Establish a clear scale: page title, section heading, body, caption/source note. Keep body text comfortably readable (target 10.5–11.5 pt, never below 9 pt for necessary footnotes/citations).
- Use consistent left alignment, spacing, line length, bullets, and heading hierarchy. Keep paragraphs short and use active plain language.
- Use tables only for comparisons/evidence that benefit from columns. Keep them to a few rows and three columns or fewer; avoid dense gridlines, tiny type, and wrapping long prose into cells.
- No emoji, ASCII diagrams, stock photos, fake logos, fake quotes, decorative charts, screenshots of dashboards as a substitute for evidence, or unexplained acronyms. Define GAR, PEP, OPA, and any necessary terms once.
- Keep architecture and workflow images intact. Preserve aspect ratio and legibility; use a page or column wide enough for their labels. Do not place captions over diagram content.
- Make links clickable and also understandable from their labels. Add source notes close to claims, not only in the final bibliography.

## Evidence and citation method

For each significant claim, maintain a small internal claim ledger while drafting: **claim → source/evidence ID → status → limitation**. It need not be included as an extra page. Use the official brief for requirements, current code/reports for implementation claims, and research sources for design motivation only.

Use research as methodology guidance, not decoration:

- NIST guidance can motivate lifecycle governance and measurement, but does not certify this prototype.
- τ-bench can motivate task-level final-state oracles and repeated stochastic trials, but its benchmark results are not GAR results.
- Agent Security Bench can motivate prompt-injection/tool-abuse scenarios, but does not prove GAR secure.
- OpenTelemetry conventions can motivate trace attributes, with privacy-aware allowlisting and redaction.
- OPA's documented decision semantics can support the fail-closed integration explanation; cite official documentation if referenced.

Do not use a paper's score, success rate, or attack rate as evidence for GAR. Do not describe an existing implementation as research novelty. Phrase the contribution as an evidence-backed integration and demonstrator unless the sources establish something stronger.

## Create, review, and export loop

Work through these gates in order. Fix defects before moving to the next gate.

1. **Source audit:** Read the required sources, inspect both diagram images, verify the repository remote and links, and list claims that are implemented, simulated, optional, unknown, or future.
2. **Content map:** Draft the eight-page outline and claim ledger. Check every official deliverable and each of the seven scoring categories appears in an appropriate page. Remove duplicate explanations before layout.
3. **Build:** Create the editable DOCX and export the PDF. Use actual diagrams and current evidence; do not rewrite implementation facts from memory.
4. **Content review:** Compare every requirement and claim to the official brief and source evidence. Check names, labels, denominators, model identity, dates, version IDs, and citations. Correct overclaims and contradictions.
5. **Visual review:** Render every PDF page to a page image and inspect it at normal reading size. Check all eight pages for clipped content, awkward breaks, unreadable diagrams, tiny table text, inconsistent margins, stretched/cropped assets, duplicated headings, broken symbols, lonely headings, and dense paragraphs. Revise the source and export again if needed.
6. **Final verification:** Extract or inspect the final PDF text, confirm correct page count and page order, test the GitHub/demo/research links, verify DOCX and PDF agree, and ensure the final output directory contains only intended deliverables.

## Definition of done

Complete only when:

- The final PDF follows the official format/page constraints and presents the correct Case 1 title and scope.
- The architecture image and runtime workflow image are used for their correct purposes; the full lifecycle is also represented accurately.
- The document explains the problem, solution, architecture, lifecycle, runtime controls, evaluation methodology, security/governance, one worked scenario, assessment evidence, feasibility/cost/scale/impact, roadmap, and references without becoming a wall of text.
- All implementation and result claims have traceable evidence and explicit limitations; no unsupported production or safety claims remain.
- The visual review is complete for every page and both final artifacts open correctly.

Return a short handoff with links to the DOCX and PDF, the official brief constraints checked, the evidence snapshot used, any omitted/missing participant fields, and the visual/content checks actually completed. Do not report a check as complete if it was not performed.
