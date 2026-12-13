---
name: quest2paper
description: Use Quest2Paper for autonomous scientific research in Codex. Start from a research direction, data or a conjecture and coordinate investigation, independent review, reproducibility checks and manuscript production. Report unresolved evidence and negative findings.
---

# Quest2Paper

Use this skill when a researcher supplies a question, hypothesis, theoretical framework, data, code, notes or preliminary results and asks to investigate toward a paper. The research direction is the objective. An initial hypothesis is provisional: it may be supported, restricted, refuted or replaced with recorded reasons. Seek an independently validated contribution; do not promise novelty, positive results, a paper or journal acceptance.

Read [README.md](README.md), the authoritative [submission production contract](references/submission-production.md), and [Quest2Paper workflow](references/v3-workflow.md). Load only task-relevant references and installed skills. This independent installation must not rewrite V2 or historical projects. New runs use schema 3; old manifests retain their original contracts and cannot be upgraded by changing their schema number.

Quest2Paper supports native Codex only; read [native-only operation and historical runs](references/native-only.md).

For new projects follow [manuscript structure and delivery](references/manuscript-and-release.md) before drafting and at release. Its contribution-specific outline overrides any fixed section sequence in retained templates.

For setup requests, use the read-only inventory in `scripts/doctor.py`. For distribution checks, use `scripts/check_release.py` on a clean source copy. Never include project files in the skill release. Before selecting a venue format and at final audit, use the [venue and disclosure worksheet](references/venue-review.md) in the private project.

## First use and consent

Before a new project, run `python -B scripts/setup_skills.py --check` from the skill directory. Show the user the missing repositories, revisions, roles and destinations from [Credits and dependencies](docs/CREDITS.md). Ask which to download now, with a skip option. Never assume approval from a request to run research. Only after explicit consent, use `python -B scripts/setup_skills.py --approve` followed by the approved names only. If declined, continue independent work and mark affected stages blocked. Keep Python package installation, agent installation and research execution separate. Do not execute downloaded code during setup. A present file is not evidence of use or scientific acceptance.

## Included skills

Read the verified [Humanize Scientific Writing](skills/humanize-scientific-writing/SKILL.md) at final humanization. When the user selects AI Figure Design, load [its methodology](skills/ai-figure-design/SKILL.md) under the [pipeline adapter](references/ai-figure-design-integration.md). Quest2Paper retains control of roles, reviews and attempts. Skip standalone initialization and separate AFD agent installation inside pipeline runs. These files ship with the skill and need no download. Save all receipts, reference material and outputs outside the skill.

## Authoritative rules

1. **Foreground by default.** Keep the initiating chat as coordinator. `dispatch` prepares compact packets; it does not launch a model or nested Codex coordinator. All work uses genuine host native Codex agents and actual receipts. External/API execution is retired. Do not detach, register watchers, schedule continuations or use an independent supervisor unless the user explicitly authorizes unattended execution. Report meaningful changes at relevant events and at least every 60 seconds when supported.

2. **Separate status.** Scientific, computational and artifact/archive outcomes are distinct. Successful archiving must never overwrite scientific suspension. Use validated status and generated-controller interfaces, not ad hoc dictionaries. Preserve numerical diagnostics, failed cases, negative results, exceptions and next actions.
3. **Direction and scope.** Record a Research Direction Contract, applicability map and provisional contribution plan before substantive investigation. Identify essential/optional claims, evidence, failure criteria, available materials and allowed branches. Scope changes require explicit amendments; branches retain direction, issue and budget lineage.
4. **Independent acceptance.** Native Codex is the only provider for coordination, research, production and independent review, including mathematics and imagegen and scientific-svg-redraw workflows. Producers cannot approve their own work; coordinator authority cannot override unresolved independent rejection. Bind genuine host or validated API receipts, distinct contexts, frozen packet/version hashes, inspected evidence and decisions. Mock reports are test fixtures, not native review evidence.
5. **Adaptive coverage.** Ordinary artifacts use one independent review; high-risk mathematical/methodological/numerical artifacts use two complementary independent reviews. The final frozen whole package receives three distinct independent reviewers. These are three final reviewers, not three additional three-review cycles. Target isolated changes and invalidate substantive changed evidence/descendants. Executable structural certification reuses current passing review evidence; it is not a fourth reviewer or a semantic science judgment.
6. **Meaningful progress.** A changed timestamp, version counter, context, issue wording or administrative file is not scientific progress. Preserve stable issue IDs, diagnoses, remedies and unresolved conditions. Clear a blocker only with hashed resolution evidence; changed bytes alone do not establish that science is fixed.
7. **Limits and accounting.** New full runs impose no time, call, token, retry, visual-attempt or branch caps by default. Preserve reservations, actual/unavailable usage and durable issue lineage. Explicit user limits and legacy frozen limits remain binding across branches/restarts; extensions require recorded authorization.
8. **Evidence integrity.** Data rights/access are explicit. Never alter frozen scientific contracts, invent data/citations/proofs, hide negative outcomes, or use hypothesis-generating evidence as confirmation. Evidence-informed empirical hypotheses require fresh confirmation or exploratory scope. Theory does not require empirical data; numerical examples do not prove general theorems.
9. **Qualified numerical execution.** Before outcome-bearing numerical production, qualify exact solver/code against applicable independent/analytic oracles, representative cases, refinement, invariants, boundaries and convergence. Bind reports and independent review to source/input hashes. Generated controllers use validated authorization/status/exception interfaces. Failed optimization is not scientific falsification.

   Use the native host tools under the configured sandbox and project boundaries. Skill installation never authorizes a research run.
10. **Fresh reproduction.** Every manuscript requires a fresh document/build check; computational claims also require regeneration of their declared analysis outputs. Pure theory can use a TeX build script and proof-source verification without inventing numerical analyses. Regenerate declared outputs from declared input/code hashes in a clean workspace. Reject stale files, absent outputs and hash/tolerance mismatches. Record environment, commands, failures and freshness proof. Copying or exit zero alone is not reproduction.
11. **Core contribution and submission.** Accepted essential claims and necessary validation unlock manuscript preparation. Full new runs use submission_contract_version: 1 and require the retained V2 style, six main/five supplementary figures, mandatory graphical abstract and editable redraw. Record the evidence-backed presentation plan; the contract enforces this inventory, never padding or invented evidence. Conflicting requested changes remain explicit blockers; no amendment CLI is implemented. Insufficient contribution yields an honest non-success report/blocker.
12. **Prose and figures.** Use the actual humanize-scientific-writing skill in mandatory final_humanization after draft approval and before graphical-abstract work, with independent semantic review. First write the manuscript-specific NeurIPS-style prompt. Explicitly invoke system imagegen with the NeurIPS-style instruction repeated in the tool prompt. Obtain one consolidated independent raster review, correct identified defects with imagegen and verify closure before invoking scientific-svg-redraw on the accepted raster. Follow the checked handoffs in references/visual-abstract-workflow.md. Optional ai-figure-design planning requires an explicit selection. Use reviewed installed sources with actual Codex production/review receipts for both workflows. Retain task-relevant K-Dense/Nature guidance, plotting, LaTeX/PDF inspection and supplements. Record actual skill path/hash and artifacts; protect quantities, equations, assumptions, uncertainty, causal scope and negative results.
13. **Shareable deliverables.** For new full runs follow [sharing release](references/sharing-release.md). Require the verified sharing ZIP and reproduction from its extracted code before completion. Single-column Word copies are opt-in.
14. **Completion gates.** submission_package follows final_audit. COMPLETE for contract-1 requires current accepted outputs, fresh reproduction, verified venue/article rules and required named authorship/ethics/funding/conflict/final-package assertions. Unknown requirements remain pending; report-only is not successful completion. No guarantee of scientific publishability or journal acceptance; external submission requires authorization.

## Applicable references

- Workflow/commands: [v3-workflow.md](references/v3-workflow.md).
- Design/audit traceability: [v3-design.md](references/v3-design.md).
- Stage substance: [stage-contracts.md](references/stage-contracts.md).
- Reviews/completion: [acceptance.md](references/acceptance.md).
- Native routing and historical-run handling: [native-only.md](references/native-only.md).
- Attached execution: [execution-repair.md](references/execution-repair.md); explicit unattended: [unattended-operation.md](references/unattended-operation.md).
- Numerical/generated controllers: [numerical-qualification.md](references/numerical-qualification.md).
- Mathematics: [mathematician-agent-prompt.md](references/mathematician-agent-prompt.md).
- Humanization: [humanize-integration.md](references/humanize-integration.md).
- Typography: [publication-profile.md](references/publication-profile.md) and retained [paper-style-prompt.txt](references/paper-style-prompt.txt).
- Figures: [figure-production-prompt.md](references/figure-production-prompt.md).
- Required graphical abstract for contract-1: [visual-abstract-workflow.md](references/visual-abstract-workflow.md), [AI design](references/ai-figure-design-integration.md), [SVG redraw](references/redraw-adapter.md).
- Metadata/palette: [researcher-profile-and-palette.md](references/researcher-profile-and-palette.md).
- Reading-copy packaging: [post-acceptance-combination.md](references/post-acceptance-combination.md).

## Future authorized launch

Initialize an explicit project outside this skill with `scripts/run_pipeline.py --run RUN init --project PROJECT --config PROJECT/project.yaml`. Add `--install-deps` only with dependency-install authorization. Inspect readiness, status, research records and budget; then call `dispatch` and perform its packet in the initiating chat for native-default runs. Initialization freezes `execution_profile.mode: native_codex`. Historical hybrid runs can be inspected but cannot be resumed or migrated by this installation. CLI packet creation is not native work. Use exclusive ownership, actual receipts, hashed handoffs, frozen reviews and durable issues. Continue to an applicable honest outcome, pause/stop, resource limit or unresolved blocker.

Where native tools support it, spawn specialists with `fork_turns="none"` and the compact packet path, explicit ownership and applicable requirements. Keep the initiating chat as coordinator. Specialist contexts read linked evidence and task-specific skills; do not replay the entire conversation or unrelated review history.

## Release boundary

Construction permits small component/integration fixtures, not a research-paper run, live model/API experiment, image trial, prior project rerun or full native end-to-end scientific validation. Initial status is `V3_IMPLEMENTED_LIMITED_VALIDATION`; this source edition has limited offline checks only. Implementation alone establishes no token-saving percentage or autonomous discovery.

For long local numerical jobs, statistics producers follow the dispatch packet and [foreground waiting guide](references/foreground-local-jobs.md). The coordinator owns routine progress updates; workers return on completion, failure or a diagnostic requiring a decision.
