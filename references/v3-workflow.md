For new projects, [manuscript structure and delivery](manuscript-and-release.md) governs outline selection, graphical abstract routing and final packaging. Historical runs retain their recorded requirements.

> Native-only edition (2026-10-28): historical external-provider passages in this reference are inactive. Every task uses native Codex; all scientific, review and production requirements still apply. See [native-only operation](native-only.md).

# Quest2Paper workflow and operator contracts

This workflow is governed by [submission production contract 1](submission-production.md) for full new runs. Historical manifests retain their own frozen graph and explicit limits; schema 3 alone does not opt a legacy run into the new contract.

## Scientific route

`intake/provenance → relevant literature → direction/method/contribution plan → applicable mathematics → qualified analysis or proof → evidence/claims → essential-core checkpoint → manuscript + six main/five supplementary figures + supplement → verified citations/approved draft → final_humanization and independent semantics → mandatory native graphical abstract → editable SVG reconstruction → layout → three distinct final whole-package reviewers → final_audit → submission_package → completion gates`

This is a dependency graph, not a demand that every project do all work. Record nonapplicability reasons. Pure theory may need proofs/counterexamples without data or numerical production; it still requires fresh document/build reproduction from declared proof and TeX sources. Empirical work needs sampling units, rights, partitions, estimands and confirmation. Hybrid work obeys both. Valid negative findings, counterexamples, restrictions or algorithms may supply a contribution.

### Research records

`research --kind direction|applicability|direction_contract|method_contract|contribution_plan|contribution|hypothesis|branch|checkpoint|outcome|journal|presentation_plan|report --record JSON` stores project-local records. Exact required fields are in `pipeline/research.py` and the shipped fixtures; preserve stable IDs and real evidence paths. Direction identifies question, scope, materials, allowed alternatives and exclusions. Applicability defines relevant requirements/exemptions. Contribution identifies essential/optional claims, acceptance tests, evidence and dependencies. Hypotheses track lineage, state, generating evidence and confirmation. Branches track parent/direction, reason, inherited issue budgets and stale descendants.


`direction`/`applicability` initial records pass keyword fields to `configure_research` (for example `direction`, `applicability` and supported graph settings); they are not free-form text files. Reviewed direction contracts require scope/materials/constraints/permitted_changes/exclusions/success_failure_criteria plus current reviewed_stage/reviewed_hash. Method contracts require analyses, failure_criteria, numerical_solver_required and current reviewed stage/hash. Contribution plans require essential_claims/optional_claims/evidence_criteria and current review binding. Record sources as `{path, sha256}` objects. A supported contribution additionally names type/statement/claim_ids and current reviewed evidence_stages including results_claims. Reviewed direction/method/contribution-plan and contribution entries also require `record_file`, naming an actual JSON artifact included in the current reviewed stage and declared `sources`. That file may directly contain the record or a program object with `direction_contract`, `method_contract`, `contribution_plan` and a `contributions` list matched by id. Scientific fields must exactly match the submitted registry entry; only sources/reviewed_stage/reviewed_hash/record_file/evidence_versions/history/version are bookkeeping exclusions. Changed essential claims cannot inherit an earlier approval merely by pointing to the same old reviewed source hash.

Presentation plans use `research --kind presentation_plan --record JSON` with `{settings, reason, sources}`. Full new contract-1 runs retain six main/five supplementary figures, supplement and mandatory graphical abstract; a presentation plan cannot silently reduce them. No amendment CLI is implemented; a conflicting requested reduction must be reported as an unmet contract requirement. Record the justified inventory once before presentation dispatch; resume reuses accepted unchanged decisions. Never pad or invent evidence.

When a defensible paper is unavailable, `research --kind report --record JSON` preserves an independently reviewed technical/unresolved report and blocked obligations. Contract-1 report-only outcomes never satisfy COMPLETE or successful submission completion. Historical report behavior remains under its frozen contract. Journal records cannot certify absent human assertions merely by declaring VERIFIED.

Explicit amendments authorize scope changes. Evidence-informed empirical branches need new confirmation or exploratory limitation. Preserve valid unaffected claims. `core-readiness` exposes essential blockers before writing; `journal-readiness` separately reports verified official rules and named submission attestations; indispensable validation cannot be removed merely to finish.

### Provider selection

New initialization freezes execution_profile. Native Codex is the default. Explicit hybrid projects use [deepseek-hybrid.md](deepseek-hybrid.md), provider-check, coordinate and api-run; the foreground host validates DeepSeek controller suggestions deterministically. Codex boundaries preserve actual native receipts, while DeepSeek captures bind actual API sessions without claiming native execution. Profile mutation on resume and hidden fallback are forbidden. All following handoff, hash, acceptance and accounting gates apply to both modes.

### Native task lifecycle

1. Inspect `status`, `next`, `budget` and applicable readiness.
2. `dispatch --preview` shows a packet without reservation; `dispatch` reserves and emits actions/roles. `dispatch --stage NAME` may select an independently ready node under current contracts/core/dependency gates and configured max_parallel_stages. Current artifact/packet/dependency hashes are checked before model reservation; explicit ownership does not bypass scientific gates.
3. Invoke genuine host native tools in the initiating chat. Assign exclusive outputs and relevant skills. Use fresh specialist contexts (`fork_turns="none"` where supported) with the packet path and explicit ownership; avoid replaying full chat history.
4. Save actual host receipts; register `native-receipt --receipt JSON`. The binding includes task_id, project_id, run_id, stage, actor_id, context_id, native_agent_id, status: completed, receipt_path and receipt_sha256. The project-local capture contains provider: codex-native, tool: collaboration.spawn_agent, matching identities, created_at/completed_at and original spawn_output/completion_output. Review receipts/captures also bind artifact_version/review_packet_hash. Producer/review reports identify native_task_id. This validates stored capture identity/hash, not external cryptographic attestation; never manufacture the original host outputs.
5. Producer uses `prepare-handoff`, then `submit` freezes actual artifact/input/version hashes.
6. Complete assigned one/two independent reviews. `review-batch --stage NAME --reports FILE...` validates current reports; consolidate findings into one repair with appropriate recheck.
7. Settle reservations with `usage --task-id ID --record JSON`, including actual input/cached/output usage where exposed. Unknown is unavailable, not zero.
8. Persist issues/next actions, meaningful scientific changes and checkpoints. Reconcile interrupted tasks before redispatch.

Final `whole_review_1..3` receive automatically frozen packets when the current layout is verified. There is no producer call or `submit` for these nodes: dispatch the actual independent review and commit its report with `review-batch --stage whole_review_N --reports FILE`. The three nodes together are three independent whole-package reviewers with complementary expertise on the same current final layout. They are not three repeated three-person cycles. Changed substantive claims invalidate affected approvals; independent reviewers decide scientific/semantic fidelity. Deterministic certification reuses current accepted reviews and checks structure/hashes without another model call. `final-review-packet --stage whole_review_N` provides idempotent packet recovery only for eligible current verified layout; it does not reset a failed review. A failed final review yields ACTION_REQUIRED/repair_final_review. Use `route-final-revision --stage whole_review_N --affected-stages NAME... --reason TEXT` to create durable repair work for actual manuscript/figure/layout/scientific owners. Their source content must change and independently pass before rebuilding final packets. Preserve failed reports, issues and all spent budgets; regenerating review metadata is not a repair.

### Budgets

No time, call, token, retry, visual-attempt or branch caps are imposed by default in full new runs. Keep cumulative reservations/usage and issue histories. Explicit user limits and legacy frozen limits remain binding. `budget` shows state; `budget --limits JSON --authorization TEXT` records authorized changes. Host measurement/enforcement gaps stay explicit. No cap authorizes cosmetic repeat work, spending or invented acceptance.

### Block, stop and resume

`block --stage NAME --reason TEXT` is durable. `resolve --stage NAME --evidence FILE... --resolution TEXT` binds correction evidence; required validation/review still decides whether science passes. Preserve history. `pause`/`cancel` signal work and checkpoint; verify real termination and report host limitations. `continue` preserves expenditure; reconcile workers before replacements. A closed chat never automatically schedules a wakeup.

### Numerics/skills and outcomes

`qualify --spec JSON` runs small solver qualification cases; `reproduce --spec JSON` establishes clean regeneration and declared hash/tolerance checks. `skills --task NAME --select PATH... --artifacts PATH...` records task-specific sources/outputs. See [numerical qualification](numerical-qualification.md).

For contract-1, `complete` requires accepted current submission_package after final_audit, executable scientific acceptance, genuine independent reviews, current main/supplement/figures/editable graphical abstract, verified venue/article-type requirements, named required human declarations and fresh reproduction. All documents require exact accepted PDF/source hashes from a fresh build; computational claims also require regenerated analysis outputs. Technical/report-only outcomes do not successfully complete this contract. External submission remains separately authorized. See [submission production](submission-production.md).

Installation is not a research-run authorization. Construction uses isolated fixtures; native runtime discovery, real tool/TeX end-to-end behavior and full research validation remain deferred.
