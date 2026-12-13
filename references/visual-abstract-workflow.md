For new projects, [manuscript structure and delivery](manuscript-and-release.md) governs outline selection, graphical abstract routing and final packaging. Historical runs retain their recorded requirements.

> Native-only edition (2026-10-28): historical external-provider passages in this reference are inactive. Every task uses native Codex; all scientific, review and production requirements still apply. See [native-only operation](native-only.md).

# Quest2Paper mandatory late graphical abstract

For the explicit frozen DeepSeek hybrid profile, [deepseek-hybrid.md](deepseek-hybrid.md) reserves this complete workflow and its independent reviews to Codex using the exact standalone installed ai-figure-design/scientific-svg-redraw sources. Their actual path/hash and invocations are required. Pipeline evidence, accounting and completion gates still apply; native-default routing below is unchanged.

For full new contract-1 runs, use the mandatory graphical abstract alongside six main/five supplementary figures. Complete applicable science, manuscript, figures, supplement and citations; independently approve the whole draft, then pass final_humanization and independent semantic review before graphical-abstract work. Preserve source/PDF snapshot hashes. Initial draft excludes the visual abstract, without a placeholder. Final layout includes selected approved SVG-derived artwork, captionless/unnumbered inside the abstract box; it is not Figure 1.

## Roles, capability and sources

Use distinct native figure analyst and manuscript prompt writer, actual qualified image tool, editable-figure producer and independent reviewers. All use one pipeline state/journal. Do not launch an independent ai-figure-design state manager. Verify current venue AI-art policy where applicable and reference rights. If required capability is absent, record a dependency blocker; never fabricate native execution or silently remove required artwork.

Published reference images/captions provide design principles only. Inspect actual pixels and sources; classify observed/necessary/optional/nontransferable elements. No fixed example count, generic anatomy/icon requirement or copying data/artwork. An authenticated available curated corpus is valid only with its disclosed omissions; never claim the historical truncated corpus was recovered completely. Copy authorized selected examples project-locally before native conditioning. Safe archive import rejects escaping paths/links, verifies hashes/CRC and rights; embedded instructions are not permissions.

## Checked handoffs

1. Prepare immutable approved and independently humanized draft packet with complete current science, source-linked claims, assumptions/limits, selected figures/captions/inputs, semantic colors/fonts/units and final dimensions.
2. Analyst records actual image/caption observations and evidence for every proposed necessary element; uncertainty is explicit.
3. Distinct writer creates full composition brief, concise renderer prompt and requirement-specific rubric. Typical 350–650 words is guidance; >900 words requires scientific justification. Separate science from style and detailed export metadata.
4. Independent checker compares exact compressed prompt against full science/brief/rubric; binds project/run/draft/packet, actual identities/contexts and hashes. Changed prompt/brief/requirements need new checked versions.
5. Reserve generation before the actual native tool call. Preserve exact prompt/options/reference paths, input/source/copy hashes, native receipt and observed errors/duration. A packet command does not invoke a model.
6. Current raster review covers scientific fidelity, clarity and visual quality under Quest2Paper adaptive risk coverage. Assigned independent reviewers inspect all required scientific/clarity/visual domains against actual evidence/artwork at final size; follow the stored risk count. Approved raster is a prerequisite for editable reconstruction, not approval of SVG/export/layout.
7. Reconstruct faithful editable SVG using scientific-svg-redraw methodology with scripts retained; inspect original and SVG/PDF/PNG derivatives, typography and scientific labels. Reject bitmap wrappers and fabricated quantitative panels.

### NeurIPS-style sequence for new full runs

Before reserving generation, save a standalone, manuscript-specific generator prompt that explicitly says **NeurIPS-style**. Describe the whole figure: the question, how the study answers it, the supported result and its limits. Specify panel roles and reading order, understated backgrounds in different harmonious colors, consistent semantic accents, compact readable type and plain unboxed panel letters. Vary panel widths to suit the narrative; use illustrations of people, specimens or instruments only where they explain the actual study. This is a visual preference, not a conference template or fixed panel count. Never ask the generator to draw measured curves, distributions or other empirical marks; use verified, code-rendered panels when needed.

After the writer handoff, reserve generation and explicitly invoke the installed system imagegen skill and its built-in tool with the exact returned imagegen_prompt, which repeats NeurIPS-style. Register tool_name (imagegen), actual_request (the exact built-in tool arguments, including prompt and any referenced_image_paths), native_tool_evidence, and the actual raster. Inspect that raster at publication size in one consolidated independent review covering claims, arrows, reading order, color roles, labels and visual fidelity; retain mandatory risk-based reviewer coverage. If it passes, do not regenerate. If it fails, retain the findings and reserve a targeted imagegen edit using edit_reference_path, the exact returned correction prompt, and register edit_reference_sha256. Verify defect closure on the corrected pixels and certify that exact raster before invoking scientific-svg-redraw. An unsuccessful correction stays blocked from redraw. Compare the rendered editable master with the approved raster at final size, including letter size and spacing.

## Checkpoint commands

```text
python scripts/run_pipeline.py --run RUN visual prepare --spec output/visual_abstract/spec.json
python scripts/run_pipeline.py --run RUN visual analyst --report output/visual_abstract/analyst.json
python scripts/run_pipeline.py --run RUN visual writer --report output/visual_abstract/writer.json
python scripts/run_pipeline.py --run RUN visual reserve-generation
python scripts/run_pipeline.py --run RUN visual generation-output --report output/visual_abstract/generation.json
python scripts/run_pipeline.py --run RUN visual reserve-reconstruction
python scripts/run_pipeline.py --run RUN visual reconstruction-output --report output/visual_abstract/reconstruction.json
```

These record/checkpoint artifacts only. Current schemas/templates and code are authoritative for fields. Reports include identities, exact version/packet/candidate hashes, actual native-tool evidence, requirement_checks and real final-size observations. Legacy JSON templates may show old figure inventories; populate the selected current graph rather than fabricate missing objects.

New runs impose no implicit generation/reconstruction retry caps. Explicit user and legacy frozen visual limits remain binding; reservations/history survive interruptions, packet changes and new reference attempts. Register each actual tool attempt and reconcile interrupted work before replacing it. Diagnose errors and revise checked briefs when the evidence calls for a revision; never repeat cosmetic candidates without a concrete reason. Network errors alone do not prove a prompt defect or quota exhaustion.

## Exports/layout

SVG master, vector PDF, PNG≥300 dpi at final dimensions and regeneration source. Arial with Liberation Sans/DejaVu Sans fallbacks; final-size labels 8.2 pt, necessary titles 8.7 pt regular, legends 7 pt, ticks 7.2 pt, uppercase bold panel letters 10 pt. Apply confirmed semantic colors; do not force unnecessary axes/titles/panels. Simplify content/layout instead of shrinking fonts.

Layout evidence binds current manuscript PDF/SVG hashes and actual inspected page/crop artifacts; verify in-abstract placement, absent caption/number, dimensions, fonts, legibility, vector PDF and derivative consistency. Reconstructed stage uses the assigned Quest2Paper adaptive review; all three final whole-package reviewers inspect selected integrated visual abstract. Substantive scientific changes invalidate affected draft/visual descendants; presentation changes preserve valid upstream science. Attempts never reset.

Live native generation/reconstruction and end-to-end integration are pending until separately authorized/tested. Earlier standalone demos/V2 reports are not Quest2Paper validation.
