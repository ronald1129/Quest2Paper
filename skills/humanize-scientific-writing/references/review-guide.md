# Review contract

## Before editing

For long manuscripts or a detailed audit, record question, argument, section purposes, scientific claims, intended audience and supplied author exemplars. A short self-contained excerpt can use the entrypoint and a concise prose audit without loading this template. Do not ask for missing optional exemplars; work from the manuscript's effective passages.

Distinguish literal locks from meaning commitments. Ledger items default to `mode: exact`; their span counts are checked literally. Set `mode: semantic` for an original claim whose wording may legitimately change, and record the scientific commitment. Semantic items require proposition-level review and never pass automatically because tokens match; their original span must still exist in the source. Use exact locks for mathematics, reference commands, names and numerical context; do not downgrade these to semantic merely to accept a failed edit.

| Protected item | Verification |
| --- | --- |
| Numbers, units, samples, comparisons | Same value, referent, sign, unit and denominator; distinguish absolute from relative changes. |
| Equations, symbols, assumptions, quantifiers | Exact mathematics, proof status and conditions; all/some/only and negation retain their scope. |
| Citations, model names, entity terms | Same source-to-claim relation, model identity and stable entity name. |
| Uncertainty, causal status | Preserve may/could and bounds; match observational/interventional design. |
| Evaluation and generalization | Preserve train/test partitions, reconstruction/prediction target, species, population and setting. |
| Interpretation | Preserve implications, prior-work comparisons, alternatives and reasons the finding matters. |

An unsupported original claim is an issue to surface, not evidence supporting a new claim. Correct only if supplied material determines the correction; otherwise keep it provisionally, mark it unresolved and request author review in the audit. Never weaken a validated causal result merely because causal language appears.

## Evidence classes

Use these normalized audit values alongside the source catalogue's original `evidence_class` or `evidence_type`:

- `measured_tendency`: an observed or controlled linguistic tendency. Include source ID, locator, design, relevant model/genre and measurement limitations. This is not proof that the current sentence needs editing.
- `context_dependent`: findings whose direction or transfer depends on model, domain, genre, metric or author. Describe the relevant dependency.
- `editorial_heuristic`: a readability judgment, such as vague praise or a redundant triplet. Do not attach an empirical claim merely because a similar source pattern exists.
- `scientific_fidelity`: preservation or verification of scientific meaning. A fidelity rule is not an empirically validated AI marker.

Separate the measured tendency from the editorial decision. An edit can cite P13/S06 for importance-prefacing but must explain why the preface is redundant in this passage. Retain all original evidence classifications in source resources. Adapted no-ai-slop patterns use N01–N12 and `editorial_heuristic`; they are not additional empirical studies.

## Section decisions

| Section | Decision criteria |
| --- | --- |
| Abstract | Align question, approach, measured findings and bounded conclusion with the paper. |
| Introduction | Ground motivation and unresolved questions in supplied prior work; no invented novelty or literature gaps. |
| Methods | Preserve reproducible ordering, parameter values, definitions and necessary repetition/passive voice. |
| Results | Name measured observations and comparisons; retain uncertainty and negative results. |
| Discussion | Retain interpretation, prior-work comparison, alternatives and significance. Label extrapolation as conditional and specify what further evidence it requires. |
| Proofs/supplement | Preserve completeness, assumptions, exactness and notation; prose variety is secondary. |

Do not replace vague praise with a specific sensitivity result unless that result is supplied. Do not strip every interpretive sentence to produce a list of observations. An evidence-grounded proposed interpretation must distinguish what the source establishes from what remains an inference, and stays outside the manuscript pending author review.

## Streamlined completion

Prepare the argument/voice map and protected ledger, make one combined editing pass, then verify fidelity, language/voice and coherence against the actual final manuscript. These are verification dimensions, not instructions to create three rewrites. Repair failed spans only and recheck their scientific claims and context; do not rerun all edits when a local correction suffices. Report completed stages only for work performed at the declared scope. Unresolved author questions remain explicit even if editing is complete. For diagnosis-only requests return findings instead of an editing audit.

## Audit JSON

Use this machine-checkable form when JSON is useful; a readable table with equivalent fields is also acceptable to the user. The helper checks structure and completion, not whether an edit is true or beneficial.

```json
{
  "scope": "Complete supplied manuscript or named excerpt",
  "question": "Central scientific question",
  "argument": "Main line of reasoning",
  "section_purposes": {"Results": "Measured observations"},
  "protected_content": [{"category": "causal_status", "span": "observational design", "commitment": "No causal identification"}],
  "workflow": [
    {"name": "preparation", "status": "complete"},
    {"name": "combined_edit", "status": "complete"},
    {"name": "final_verification", "status": "complete"}
  ],
  "verification": {"scientific_fidelity": "pass", "language_and_voice": "pass", "whole_manuscript_coherence": "pass"},
  "changes": [{
    "original_span": "It is important to note that the estimate depends on the reference layer.",
    "revised_span": "The estimate depends on the reference layer.",
    "reason": "Remove an importance preface that adds no logical information; retain the dependency.",
    "evidence_class": "measured_tendency",
    "source_ids": ["S06"],
    "pattern_ids": ["P13"],
    "scientific_question": null
  }],
  "unresolved_issues": [],
  "proposed_additions": []
}
```

For unchanged effective passages, no change record is needed. Explain technically tempting keep decisions when material to the review. For unresolved passages include their location, question and retained disposition in `unresolved_issues`. An empty audit is valid only when an actual review found no useful changes.

Before delivery, compare the complete final text itself against the protected ledger. In particular, a label listed in the audit but absent from the final manuscript is a failed revision. Verify that original spans exist in the original file and revised spans exist in the delivered file; an empty revised span means deletion. `check-audit --original original.tex --revised revised.tex` checks literal span presence and exact ledger counts. It still requires manual semantic review.

Verification values are `pass`, `fail` or `author_review`. An unresolved fidelity/coherence question may be `author_review` only when recorded in `unresolved_issues`; repairable editing failures stay `fail` and are not ready for delivery. The helper accepts historical `passes` audits as `legacy_three_passes` for existing artifacts; new audits use `workflow` and `verification`, and must not mix formats.

Every unresolved issue needs `question` and `disposition` strings; a change's `scientific_question` must match the issue's question, not merely coexist with an unrelated issue. Keep the protected ledger internal unless the user requests it or a machine audit requires it. Concision means removing redundant rhetoric, not deleting scientific propositions to achieve an arbitrary compression target.
