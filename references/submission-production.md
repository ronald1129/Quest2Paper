For new projects, [manuscript structure and delivery](manuscript-and-release.md) governs outline selection, graphical abstract routing and final packaging. Historical runs retain their recorded requirements.

> Native-only edition (2026-10-28): historical external-provider passages in this reference are inactive. Every task uses native Codex; all scientific, review and production requirements still apply. See [native-only operation](native-only.md).

# Submission production contract 1

This is the authoritative production contract for full new runs initialized with `submission_contract_version: 1`. Set this marker only during full new-run initialization. Existing manifests, frozen configurations, historical graphs and their explicit limits retain their original contracts; never backfill the marker or reinterpret a historical run on resume. Resume historical frozen runs using the preserved pre-repair skill installation or backup matching their frozen skill identity. Do not rewrite skill hashes, manifests or snapshots to bypass isolation.

Provider selection does not relax this contract. Native-default runs retain their routing; explicit new DeepSeek hybrid runs follow [deepseek-hybrid.md](deepseek-hybrid.md), with DeepSeek research coordination and Codex mathematics/proof and exact visual-skill production/review. All current evidence, acceptance, inventory, reproduction and completion obligations below remain mandatory.

## Required deliverable and order

The default objective is a submission-ready scientific package in the exact retained V2 style defined by `paper-style-prompt.txt`: separate editable main and supplement sources/PDFs, six main figures, five supplementary figures, and a graphical abstract separate from Figure 1. The approximately 15-page target never authorizes padding, invented evidence, or font shrinkage. The contract enforces this inventory; no amendment CLI is implemented. A presentation_plan cannot relax these requirements. If user or venue requirements conflict, report the conflict honestly without a ready claim. Insufficient evidence remains an honest blocker or report outcome.

The dependency order is accepted essential science â†’ manuscript/figures/supplement/citations â†’ independently approved complete draft â†’ `final_humanization` â†’ graphical-abstract analysis, checked prompt and native generation â†’ approved reference â†’ editable reconstruction â†’ final layout â†’ three independent whole-package reviews â†’ `final_audit` â†’ `submission_package` â†’ current journal compliance/declaration record â†’ global acceptance and combined reading-copy checks â†’ COMPLETE. Independent ready work may run concurrently; dependent work waits for current accepted evidence.

`final_humanization` is a distinct mandatory late stage using the actual `humanize-scientific-writing` skill. Preserve the approved input snapshot, revised main/supplement/captions, diff, skill path/hash and semantic audit. An independent reviewer checks quantities, units, equations, assumptions, uncertainty, causal scope, citation meaning and negative findings. Literal checks alone cannot pass the stage. Bind the resulting text/source hashes into the graphical-abstract packet and final build; scientific changes return to their owners and invalidate affected acceptance. Repeat only repairs justified by specific defects.

The graphical abstract is mandatory. Use native image generation and independently approve the reference. Add the included `ai-figure-design` workflow only when explicitly selected. Preserve actual requests, results and receipts. Then invoke `scientific-svg-redraw` for a faithful editable SVG master, vector PDF and print-resolution PNG, retaining regeneration sources and actual final-size inspection. A bitmap in an SVG wrapper fails editability. Missing tools, rights or venue permission are explicit blockers. Integrate accepted art captionless and unnumbered in the abstract box after the approved, humanized draft. Never invent quantitative panels.

## Attached execution, limits and recovery

Keep one foreground coordinator in the initiating chat. Dispatch produces packets; native workers perform them with exclusive output ownership, genuine host receipts and current input/output hashes. Run independent ready tasks concurrently where the host supports it; serialize shared writes. Do not create nested coordinators, background watchers or scheduled continuation without explicit authorization.

New defaults impose no time, call, token, retry, visual-attempt or branch caps. Accounting, reservations, durable issues and measured/unavailable usage remain mandatory. Explicit user limits and explicit limits in legacy frozen runs remain binding and cumulative across branches/restarts. Host capacity is a real constraint, never a claim of unlimited resources. An absent default cap does not authorize external spending or unbounded cosmetic work.

On pause/stop verify actual worker termination when possible. On resume reconcile saved native completion/termination evidence, output hashes and reservations before spawning replacements. Preserve independently accepted unchanged artifacts. Diagnose failures, repair the actual owner source and recheck affected descendants only; new timestamps, packets, versions or contexts are not scientific progress. Recover missing metadata idempotently when the accepted content is current. Never rerun valid science merely to regenerate packaging.

## Completion evidence

`final_audit` is the pre-submission scientific/package audit. It checks current upstream science, reviews, layout and reproduction; it must not require the global completion predicate before the submission stage exists. `submission_package` follows this accepted current audit, then the coordinator records current journal compliance and declarations before calling complete. It assembles the actual deliverables and a manifest of current paths/hashes, source/code/data availability, reproduction instructions/results, venue/article-type compliance evidence and named authorship, funding, conflicts, ethics/consent and final-package assertions as applicable. Unknown venue rules or human declarations stay pending.

`COMPLETE` requires current independent acceptance of all applicable required stages, current main/supplement sources and PDFs, the required figure inventory and editable graphical abstract, clean source/build reproduction (and analysis regeneration for computational claims), verified venue requirements and all required named declarations. Global acceptance is checked only after submission_package and the current journal record. For contract-1, the configured combined reading copy is generated and checked before COMPLETE is committed. Packaging cannot certify itself or inherit stale output/review hashes. An internally accepted manuscript may be an intermediate status; it does not finish a contract-1 run. A technical/unresolved/report-only outcome preserves useful work but never constitutes successful submission completion. Missing evidence is reported precisely with the next action.

Submission readiness is an evidence-based package status, not a guarantee of novelty, scientific publishability or journal acceptance. External submission requires separate authorization. Installation/component checks do not establish a completed live research run.

## Submitted evidence schemas

The `draft_approval` stage submits `output/draft-content.json`. It identifies the actual accepted source inventory, with all eleven figure keys:

```json
{
  "main": {"path": "<accepted main source>", "sha256": "<hash>"},
  "supplement": {"path": "<accepted supplement source>", "sha256": "<hash>"},
  "captions": {
    "figure_1": {"path": "<accepted caption source>", "sha256": "<hash>"},
    "figure_2": {"path": "<accepted caption source>", "sha256": "<hash>"},
    "figure_3": {"path": "<accepted caption source>", "sha256": "<hash>"},
    "figure_4": {"path": "<accepted caption source>", "sha256": "<hash>"},
    "figure_5": {"path": "<accepted caption source>", "sha256": "<hash>"},
    "figure_6": {"path": "<accepted caption source>", "sha256": "<hash>"},
    "figure_s1": {"path": "<accepted caption source>", "sha256": "<hash>"},
    "figure_s2": {"path": "<accepted caption source>", "sha256": "<hash>"},
    "figure_s3": {"path": "<accepted caption source>", "sha256": "<hash>"},
    "figure_s4": {"path": "<accepted caption source>", "sha256": "<hash>"},
    "figure_s5": {"path": "<accepted caption source>", "sha256": "<hash>"}
  }
}
```

Every record must be an actual artifact of the corresponding verified `manuscript_text`, `supplement` or named figure stage. Preserve these original files. The final-humanization `documents` originals must exactly cover this inventory, with multiple `scope: captions` entries as needed. A consolidated caption source may be shared only if it was independently accepted in every corresponding figure stage.

Submit `output/final-humanization.json` with the following fields. Freeze this report and every original, edited and diff file in the final_humanization stage. Write edited copies separately; do not overwrite earlier certified source files. Each of main, supplement and captions requires its own document entry and all semantic checks.

```json
{
  "status": "PASS",
  "draft_approval_hash": "<current approved draft hash>",
  "documents": [{
    "scope": "main",
    "original": {"path": "<project-relative original>", "sha256": "<hash>"},
    "edited": {"path": "<separate revised source>", "sha256": "<hash>"},
    "diff": {"path": "<actual diff>", "sha256": "<hash>"},
    "semantic_checks": {
      "quantities": true, "equations": true, "assumptions": true,
      "claim_strength": true, "negative_results": true
    }
  }]
}
```

The flags record real checks and never replace independent review. Final layout must use the accepted edited sources. The `manuscript_tex` and `supplement_tex` paths in deliverables must exactly equal the main and supplement `edited.path` values in final-humanization, with unchanged accepted hashes. Retain separate originals rather than overwriting earlier certified sources. The graphical-abstract packet carries current final_humanization hashes, and reproduction uses these exact final sources. Submit `output/submission-production.json` in submission_package:

```json
{
  "status": "PASS",
  "style": {
    "profile": "V2", "columns": 2, "body_font": "Latin Modern Roman",
    "body_size_pt": 10, "paper_size": "US Letter", "link_color": "#CD005C",
    "all_pages_inspected": true, "graphical_abstract_in_abstract_box": true
  },
  "documents": {
    "manuscript_pdf": {"path": "<current main PDF>", "sha256": "<hash>"},
    "supplement_pdf": {"path": "<current supplement PDF>", "sha256": "<hash>"},
    "manuscript_tex": {"path": "<current main TeX>", "sha256": "<hash>"},
    "supplement_tex": {"path": "<current supplement TeX>", "sha256": "<hash>"}
  },
  "page_inspection": {"path": "<actual page inspection evidence>", "sha256": "<hash>"},
  "archive": {"path": "<actual submission ZIP>", "sha256": "<hash>"}
}
```

Freeze the report, page inspection evidence and ZIP as submission-stage outputs. The ZIP contains the actual project-relative documents, bibliography, figure PDF/SVG/PNG and generation sources, graphical abstract and reproduction code. Retain the current accepted output bytes and hashes. `deliverables.json` is frozen at layout: do not change it while packaging. Human journal attestations bind `package_digest` excluding submission_package to avoid self-reference. Report conflicts between venue requirements and the strict V2 contract honestly; neither a PASS flag nor an archive overrides those conflicts.

For new projects include release_handoff.repository_record (project-relative path and SHA-256) in submission-production.json. Include this JSON record inside the author archive. Use status verified, url, commit, remote_commit and visibility from the remote service, or status inapplicable/restricted with reason. Preserve host verification evidence.

For new full runs prepare the reviewed sharing inventory during submission production. Follow [sharing release](sharing-release.md) for raw data, optional Word copies and the extracted-code reproduction gate.
