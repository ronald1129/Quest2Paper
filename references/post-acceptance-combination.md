# Combined reading copy: AFTER acceptance only

For submission_contract_version: 1, the configured reading copy is generated and checked after submission_package, the current journal record and global acceptance checks, before COMPLETE is committed. A packaging failure keeps the run incomplete. It is distinct from the mandatory submission ZIP and cannot replace its acceptance evidence. Historical contracts retain their original completion order, including post-COMPLETE reading-copy generation.

The manuscript and supplementary TeX/PDF remain separate through every stage,
all whole-paper reviews and final audit. Do not request a combined version during
layout or add it to reviewed deliverables.json. No shared-source refactor, prose
rewrite, new review, agent or stage is needed.

New default runs record `post_acceptance_combination: 1` at initialization. Once
the applicable acceptance predicate succeeds, `Pipeline.complete()` calls the
deterministic packaging helper before committing contract-1 completion. Legacy
contracts retain the original call after `project_complete`. The helper rechecks the
accepted artifacts, copies the final PDFs, and concatenates their pages:
manuscript first, supplement second. Original sources/PDFs and deliverables.json
are untouched. It preserves printed page numbering, supplementary labels, layout
and scientific content rather than changing approved pages. Internal page order
is continuous, but printed page labels are not renumbered. No inserted title page.

Outputs in `output/combined/<RUN_ID>/`:

- `combined.pdf`: concatenated accepted pages, with no AI calls or TeX reflow.
- `combined.tex`: a compilable `pdfpages` wrapper over the included PDF copies.
- `manuscript.pdf` and `supplement.pdf`: exact copies needed to compile that wrapper.
- `packaging.json`: source TeX/PDF hashes, output hashes, method and page counts.

The wrapper is NOT a merged editable-prose manuscript; the original manuscript
and supplement TeX remain the editable sources. To rebuild the reading PDF with
LaTeX, compile combined.tex from its folder with a TeX installation providing
pdfpages. Normal packaging uses the installed pypdf dependency, not a compiler
or a model, so no further scientific generation or review occurs.

The helper checks project containment, accepted-source hashes, PDF readability,
page count, and output hashes. Existing run destinations are never overwritten;
unchanged completed packaging is reused. Internal links/bookmarks are copied as
supported by pypdf; no new cross-document references or PDF-signature preservation
is promised. Compilation of the wrapper is not part of the automatic packaging.

Packaging readiness is distinct from scientific acceptance. Failure records
`combined_package.state: PACKAGING_BLOCKED`, preserves prior scientific acceptance
but blocks contract-1 COMPLETE, and raises
a concrete error rather than claiming the reading copy is ready. After resolving
the cause, use the existing `complete` command on the SAME run to retry; it
revalidates acceptance without repeating reviews. The supervisor also retries
pending packaging on resumption of an accepted run. Do not reset review/attempt
budgets. Success records `post_acceptance_combination_ready` in the run journal;
no edit to the already-certified deliverables manifest is necessary.

Old stored runs without the initialization flag are not migrated or combined
automatically. Installed-skill changes may still block old-run resumption under
existing isolation rules. Resume historical frozen runs using the preserved
pre-repair skill installation or backup matching their frozen skill identity;
never rewrite hashes, manifests or frozen snapshots to bypass that.

Resume hardening: the run retains the first registered report/output hashes in
`combined_package_integrity`, including after failed retries. Before reusing any
registered package, verify packaging.json against that recorded hash and require
all four distinct expected output paths. Never accept a rewritten report as new
authority for changed files. Existing READY records supply the anchor when no
separate integrity record exists. Unregistered output recovered after a crash is
structurally checked; the run record is the trust anchor once registration occurs.

Under the legacy completion order, an already COMPLETE paper may finish packaging before model-resource-limit
checks, including a previous watchdog RESOURCE_LIMIT latch. This runs no model,
resets no budgets and preserves pause/cancel, isolation and acceptance checks.
Unfinished research remains bound by all authorized limits. A watchdog BLOCKED
latch still requires explicit recovery; installed-skill isolation is not bypassed.
