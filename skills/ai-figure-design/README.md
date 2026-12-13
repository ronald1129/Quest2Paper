# AI Figure Design

Standalone PaperBanana-inspired scientific illustration design. Uses Codex/ChatGPT's built-in image-generation tool; no Google key, external image API, or inference server. Quest2Paper uses these instructions for optional design planning. Standalone installation and coordinator commands below apply only to separate projects. Original implementation; no upstream code or publisher artwork bundled.

The workflow is general across arbitrary research fields. Scientific objects, icons, panel structure, labels and composition come from each supplied paper; there are no EEG-specific layouts or mandatory neuroscience motifs. Validation is limited to the included offline tests.

## Within Quest2Paper

Select `instructions.visual_abstract.generator: ai-figure-design` in the project configuration before initialization. The pipeline loads this folder as design guidance. It owns the review and artifact records. No second coordinator, separate agent installation or external image API is required. For reference search provide an authorized local dataset with `--dataset`. Reference images, manuscripts and datasets are excluded from this package.

## Standalone installation

Copy this folder to `<CODEX_HOME>/skills/ai-figure-design` (normally `~/.codex/skills/ai-figure-design`). Python 3.10+ runs deterministic helpers; Python 3.11+ can independently parse TOML with `tomllib`. No Python package installation is necessary for state helpers. Native agents and image generation require a supported Codex runtime, an authenticated account, and actual tool availability. For editable reconstruction use the sibling quest2paper-svg skill and the Quest2Paper rendering environment.

For project-scoped native roles:

```text
python <skill>/scripts/figure_state.py --project <project> install-agents
```

Existing differing role files produce an upfront conflict. They are never overwritten. Restart/open a fresh session if necessary to discover the new definitions; copying files alone does not prove discoverability.

## Initial configuration

Use a project outside the installed skill. Optional project-local JSON passed with `init --config` can include project_id/run_id, purpose, dimensions_mm, palette, font, reference_corpus, required_content, prohibited_claims, and redraw_requested. The default generation budget remains 4 initial +4 after a revised brief; configuration cannot silently enlarge it. Scientific evidence rights must be available. Rights to reference artwork are recorded individually; references are inspiration, not copied evidence.

```json
{
  "purpose": "graphical abstract",
  "dimensions_mm": {"width": 180, "height": 90},
  "font": "Arial",
  "reference_corpus": [],
  "redraw_requested": true
}
```

Dimensions are example settings, not a journal rule. A pipeline caller should pass its actual abstract-box dimensions.

Invoke: `Use $ai-figure-design on <paper>; save everything under <project>; create and review the AI graphical abstract, then use quest2paper-svg for editable SVG, PDF, and 300-dpi PNG. Do not run a paper pipeline.`

## Execution and checkpoints

The coordinator loads SKILL.md, delegates the documented responsibilities, and uses the native tool. There is no Python image-generation API runner. `figure_state.py` checkpoints deterministic evidence:

```text
python <skill>/scripts/figure_state.py --project <project> init --paper <PDF> --config <project>/project.json
python <skill>/scripts/figure_state.py --project <project> preflight
python <skill>/scripts/figure_state.py --project <project> reserve --prompt <project>/figures/graphical_abstract/prompts/g01.md
python <skill>/scripts/figure_state.py --project <project> submit --reservation <ID> --image <project>/image.png --producer-id <ID> --context-id <native-session> --receipt <project>/native-call.json
python <skill>/scripts/figure_state.py --project <project> review --report <review.json>
python <skill>/scripts/figure_state.py --project <project> review --report <certificate.json> --certification
python <skill>/scripts/figure_state.py --project <project> validate
python <skill>/scripts/figure_state.py --project <project> handoff
```

Reserve only after `planning/design_check.json` is complete. `--reference` lists actual renderer-supplied local images; planner-only references stay in the reference manifest. Re-init resumes existing state without replenishing budgets. `status` inspects progress. Explicit user pause/cancel ends work; later resumption reloads state. A leftover `.state.lock` requires checking its recorded process ID is inactive before removal, never blind deletion. No background watchdog or supervisor is installed.

Validate transfer contracts with `python <skill>/scripts/check_json.py --schema <scientific-packet|reference-manifest|design-brief|generation-record|review-report> --file <JSON>`. The coordinator must run these validations before accepting respective handoffs. They implement the schema keyword subset used by these five bundled contracts, not an arbitrary general JSON Schema engine.

Use `reserve-redraw --reference-hash <approved raster hash>` before reconstruction; three reservations per image survive restart. Editable delivery acceptance: `python <skill>/scripts/validate_exports.py --project <project> --manifest <project>/figures/graphical_abstract/redraw/export_manifest.json`. The export manifest contract is in references/artifacts.md. This validates real files/hashes/structural exports and declared independent reports; actual visual and font inspections require recorded native evidence.

## Validation and limits

Run `python -B -m unittest discover -s <skill>/tests -v`. Tests use disposable projects, not manuscripts or model calls. They establish deterministic boundary, hash, budget, and review controls; they do not prove genuine independent review contexts or image quality. Record actual native integration separately. Preflight labels untested capabilities UNVERIFIED. `validate` establishes raster acceptance only; editable delivery uses the separate export/reconstruction requirements.

## Rendering dependencies

Core scripts use the standard library only. Quest2Paper lists renderer prerequisites in its root requirements.txt. If it needs Python packages, create a project environment (`python -m venv <project>/.runtime/render-env`) and install the requirements named by that redraw installation with this environment's Python, rather than installing globally. Common choices are Pillow, CairoSVG and pypdf; do not assume these alone supply Windows Cairo system libraries. A missing renderer/font is a reported prerequisite failure. Do not silently install unknown executables or download a replacement image service. Actual PDF font/dimension inspection can use a supported PDF library or installed pdffonts/pdfinfo, with output saved in the project.

Source inspiration: https://github.com/dwzhu-pku/PaperBanana (Retriever → Planner → Stylist → Visualizer → Critic). Our workflow additionally maps whole-paper claims and verifies editable reconstruction. It does not claim PaperBanana benchmark equivalence.
