> Native-only edition (2026-10-28): historical external-provider passages in this reference are inactive. Every task uses native Codex; all scientific, review and production requirements still apply. See [native-only operation](native-only.md).

# Numerical qualification, status and generated controllers

Outcome-bearing production needs qualification for exact solver/source and applicable domain. Construction fixtures test the mechanism, not project-specific solvers or domain-wide validity.

In an explicit frozen DeepSeek hybrid run, all generated numerical, qualification, reproduction and document-build execution uses only the reviewed SHA-256-pinned Docker image through the mediated tool bridge. Never execute model-generated commands on the host or mount credentials. Missing container capability is a blocker; directory isolation is not containment. See [deepseek-hybrid.md](deepseek-hybrid.md).

## Qualification specification

Schema 3 declares `schema_version: 3`, `solver_id`, `reviewed_by` distinct from `oracle.producer_id`, an `oracle` with kind `analytic` or `independent_implementation` and source/reference, `code` path/SHA256 entries, optional `inputs`, and cases for applicable `analytic_or_independent_oracle`, `representative`, `fidelity_refinement`, `invariant`, `domain_boundary` and `convergence` categories. Each bounded case names command/JSON output and independent expected values with `atol`/`rtol`. All six categories and at least two representative cases are required by the current qualification validator. Fidelity cases additionally declare `refinement` coarse/refined error paths and maximum refined error; convergence cases declare residual/converged paths and tolerance. A project without numerical production can record reviewed numerical nonapplicability through the research contract, rather than submitting an empty suite. Self-confirming tests do not establish adequacy.

`qualify_solver(project, spec_path, timeout_seconds=...)` copies declared materials into a clean workspace, runs cases and records observations/errors/settings/logs/hashes/failures. Independent review evaluates oracle independence, tolerances and domain coverage. Predicates alone cannot decide numerical science. Source/settings amendments invalidate affected qualification.

## Generated-code contract

Use shipped validated production-authorization, status and exception helpers. `status_packet()` and `merge_receipt()` keep scientific/computational/artifact states separate; `execute_qualified_case()` preserves diagnostic exceptions and `scientific_stop()` recognizes failed/suspended science. Never merge an archival `status` over a scientific verdict or implement a bespoke parent stop test that hides failure. Source freezes bind solver/controller dependencies.

Preserve available failing case, inputs/seed, algorithm, objective/gradient/residual, step/line-search/trust-region observations, tolerances/resolution, elapsed time and remedies. Saving only exception type/message loses evidence. Nonconvergence is not proof of nonexistence or falsification.

Delicate methods need independent algorithms/oracles, refinement and higher precision for affected cases. A small scalar root residual does not certify an underlying integral/log map. Qualify before large outcomes; retain stable issue budget/history. Essential unresolved qualification blocks production.

## Fresh reproduction for numerical and theoretical work

Schema-3 `run_reproduction(project, spec_path, timeout_seconds=...)` requires declared input/code hashes and output SHA256 or JSON tolerance expectations. Start with outputs absent in a clean declared-material workspace. Execute and record environment/commands/freshness/comparisons. Reject undeclared inputs, stale/missing outputs and mismatches. Legacy specs may be readable without being Quest2Paper-certified. Required independent review remains necessary.

A temporary workspace is not an OS security sandbox for hostile code. Use an appropriate protected executor under project/host policy for untrusted generated code; do not claim containment from directory separation alone.

Pure theoretical work may omit outcome-bearing numerical analysis after reviewed applicability, but not fresh source/document builds. Its declared reproduction code can be the actual TeX build command/script and proof-source verification. Capture newly generated PDF/source-check outputs, declared hashes/expectations, compiler dependencies and logs in the same clean-workspace mechanism. Build success does not replace independent mathematical review.

The reproduction specification may set `seed` and `source_date_epoch` (both default to zero) and whitelisted process environment controls. Effective values are recorded. Timestamp/thread/hash-seed controls assist reproducibility; they do not certify algorithmic, package or OS determinism. Qualification/reproduction preserve the exact initial specification bytes/hash in immutable specification.json; a changed spec during execution fails. Commands and declared paths must remain relative within the fresh workspace, including TeX/BibTeX and option-value paths.

For manuscript acceptance the document gate is stricter than general numerical expectations: regenerated main/supplement PDFs must equal the accepted SHA-256 hashes, and reproduction inputs/code must include the actual accepted TeX, bibliography and required supplement source hashes. Structural/JSON PDF equivalence is not implemented. An approved normalization build step must normalize both accepted and regenerated PDF bytes before the same exact comparison. Computational projects also require `deliverables.json.analysis_reproduction_outputs` containing `{path, sha256}` records that match the fresh output inventory and successful expectation checks.
