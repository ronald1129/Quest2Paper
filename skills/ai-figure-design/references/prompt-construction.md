# Concrete prompt construction

Maintain a complete project-local design brief with eight sections: scientific purpose; composition/canvas; appearance of each scientific object; transformations and arrow semantics; exact permitted text/equations; palette/type/hierarchy; reference-image roles; constraints. Include final dimensions and schema/schematic versus quantitative distinctions. Avoid vague requests such as 'professional NeurIPS style' without concrete treatment.

For each object specify recognizable form, position, relative scale and its meaning. Clinical context may justify scalp/organ/instrument motifs; computational work may justify architecture-specific structure; mathematics may justify manifolds/geometry/equations. Do not insert neural-network cubes or medical imagery when the paper does not support them. Waveforms from illustration are schematic; real plotted evidence must have source-linked inserts.

Reference records must identify what layout/visual vocabulary is borrowed and what scientific claims or graphic assets cannot be transferred. Planner inspection and renderer image inputs are separately recorded. When renderer inputs are unavailable, explicitly state text-only rendering, not false multimodal conditioning.

Ask the label-substitution question: if replacing labels would make this fit an unrelated paper, add distinctive scientific structure. Do not equate complexity with text density, panel quantity, faux measurements or decoration. Prioritize visual explanation, clear hierarchy and faithful contribution.

Before any call, produce design_check.json. Edits need a new prompt and current precheck; reserve counts edits. The initial prompt and all revisions remain exact project files and hashes. Preserve actual request arguments in generation_record.json; not a reconstructed approximation. Log source output location and authoritative copied output hash.

## Two documents, one faithful design

Keep the full eight-section design brief, evidence mappings, exact object/arrow/label inventory, reference provenance and final-size typography in project planning files. Do not send all planning history or provenance filenames to the renderer. Write a separate concise generation_prompt.md containing only instructions that affect the image: purpose and evidence status, composition, distinctive objects, essential labels, meaningful connections, palette, type hierarchy and critical exclusions.

Aim for approximately 350-650 words for an ordinary multipanel image. This is a practical default, not a scientific limit: use more when necessary and document why. Prefer relative arrangement and shared alignment over many percentage coordinates. State each rule once; avoid duplicated constraints, reference bookkeeping, and implementation instructions. Concision must not remove scientifically useful panels, context-specific icons, anatomical details, essential qualifications, or supported claims. Preserve the full font and export contract in style_spec.json and redraw handoff; the renderer gets a compact typography summary, and exact raster typography is never assumed.

Before generation, an independent checker compares the concise prompt against the full brief, scientific packet, label inventory and inspected references. Any omitted essential meaning or misleading connection fails the check. Design-check hashes must bind the actual concise prompt, not the longer brief. Record which reference images actually reach the renderer separately from planner-only inspection.

A network error is not proof of a bad prompt or quota exhaustion. Record elapsed time and exact error. Do not repeatedly send the identical failed request without a diagnostic rationale. A simple image diagnostic or a compact scientifically equivalent prompt may help distinguish request-specific from general failures, but one success cannot establish the root cause. Record revised briefs and attempt budgets; never erase failures or reset counts. Explicit user-authorized extra attempts must be recorded as bounded project-local extensions, not changes to installed defaults.
