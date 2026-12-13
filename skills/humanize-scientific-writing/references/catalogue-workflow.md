# Mandatory catalogue review, including excerpts

Use Python 3.11+ and the script under this skill's support root. All output paths belong to the task workspace. The helper uses only the standard library and never edits prose or replaces words. Catalogue matches are contextual review locations, not proof of AI authorship. No zero-hit target applies.

1. Save the exact original text as `original.txt`. Run:

   `python -B <SUPPORT_ROOT>/scripts/catalogue_checks.py screen original.txt --out before`

2. Read `before/matched-guidance.json`, `before/structural-guide.json` and the N01–N12 guidance at the path recorded in that guide. Inspect prose structure manually, even with no lexical matches. The script reads the complete 185-entry vocabulary catalogue, excluding the explicitly unreconciled source anomaly, and records source/helper hashes. Only matched vocabulary guidance needs to enter the model context. It does not automatically recognize all 32 structural patterns.
3. Edit in context, preserving the scientific locks and commitments. Save `revised.txt`. Run the same `screen` command on it with `--out after`.
4. Write `decisions.json` covering **every** candidate `match_id` from both receipts:

```json
{
  "before": [
    {"match_id": "copy from before/receipt.json", "decision": "changed", "reason": "Explain the concrete problem and edit in this context."}
  ],
  "after": [
    {"match_id": "copy from after/receipt.json", "decision": "retained", "reason": "Explain the valid scientific or rhetorical use."}
  ],
  "structural_review": {
    "performed": true,
    "scientific_meaning_preserved": true,
    "notes": "State the structural findings and fidelity checks actually performed."
  }
}
```

Original decisions: `changed`, `retained` or `unresolved`. Final decisions: `retained` or `unresolved`. An unresolved decision needs a separate nonempty `question`. With no candidates, use empty arrays and still perform the structural/semantic review. Preserve uncertain scientific wording and record questions outside the text. Never fabricate a favorable review.

5. Run:

   `python -B <SUPPORT_ROOT>/scripts/catalogue_checks.py verify original.txt revised.txt --before-receipt before/receipt.json --after-receipt after/receipt.json --decisions decisions.json --out checks`

   Use identical optional `--protect "exact span"` arguments on both scans and verification. These exclude locked spans from prose matching and preserve them in fidelity checks. Numbers, math and LaTeX citation/reference/label commands are compared automatically. Code and recognized math/quotation regions are excluded from prose scanning; inspect unknown macros manually.

6. Inspect `checks/verification.json`, including its exact diff. Record specific reasons for edits outside catalogue matches in the normal separate audit. A successful check verifies coverage and token consistency, not independent semantic fidelity. A legitimate retained term is a successful contextual review. `PASS_WITH_UNRESOLVED` must disclose outstanding questions and is not a claim of scientifically resolved content.

For diagnosis only, screen and review the original without writing a revision or claiming a completed edit verification. If tools are unavailable, manually consult the catalogue and disclose that there is no executable screening receipt; never report a verified catalogue pass.
