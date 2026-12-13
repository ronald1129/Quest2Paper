# Installation and operations

## Check the download

Use Python 3.11 or later. Open the extracted directory and run these commands before installation.

```sh
python3 -B scripts/check_release.py
python3 -B scripts/doctor.py
```

The first command checks the file inventory, SHA-256 digests and common sensitive patterns. It rejects changes, extra files and symbolic links. Run it on a clean extraction. The second command checks agent definitions, package versions and companion skill files without installing anything. A nonzero status means something needs review. Missing dependencies are expected on a new computer. The full inventory includes tools for specialist tasks. A particular study may need only some of them.

## Run offline tests

The offline suite includes a real rendering test and requires the packages listed in requirements-test.txt. It needs no Codex account. They use real bundled skills and temporary fixtures for external skills. Run the second mode after installing real skills to exercise file discovery with those skills.

```sh
python3 -m venv ../quest2paper-test-env
. ../quest2paper-test-env/bin/activate
python -m pip install -r requirements-test.txt
python -B -m pytest -q
python -B scripts/run_pipeline.py --help
# Optional after setup
python -B -m pytest -q --installed-skills
```

For full research dependencies, review [requirements.txt](requirements.txt) before installing them into an isolated environment. A passing test suite cannot establish scientific validity or confirm live Codex tool access.

## Install for Codex

1. Copy the extracted folder as `~/.codex/skills/quest2paper` only if the destination is unused. Exclude virtual environments, caches and Git metadata. Keep research files elsewhere.
2. From that folder, preview the 13 project agents with `python scripts/install_agents.py --scope project --project /path/to/project --dry-run`. Review the destination before repeating without `--dry-run`. Start a fresh Codex session in that project.
3. Run `python -B scripts/setup_skills.py` to choose missing repositories interactively. The dependency cache is under `~/.codex/rpp-v3-dependencies` for K-Dense and Nature. Alternatively, install independently reviewed companion skills under `~/.codex/skills`. See [the task mapping](pipeline/skills.py) for the exact names. Literature, methods, math, statistics, figures, writing and citations use K-Dense and Nature skills in their original nested layout or by individual skill name. [Humanize Scientific Writing](skills/humanize-scientific-writing/README.md) and [AI Figure Design](skills/ai-figure-design/README.md) are included and checked against their inventories. Do not separately install their standalone roles for pipeline runs. Use native imagegen by default or explicitly set `instructions.visual_abstract.generator` to `ai-figure-design` for additional planning. Full production still requires native imagegen and bundled quest2paper-svg. Supply authorized reference materials separately. Missing requirements can block completion.
4. Copy [the sample configuration](paper_input/project.yaml) to an external project. Set the direction and data permissions. Ask Codex to use `$quest2paper` and review readiness before authorizing work. A full run has no default spending or time cap. Set explicit limits when needed.

## Prepare a local release

Use `python3 -B scripts/check_release.py --zip ../review.zip` from the unchanged source folder. Choose an unused destination. The command checks the exact bytes it packages, omits root Git history and creates an archive with fixed timestamps. It never publishes files. If you edit the code, review the diff and update [the file manifest](release-files.json) in a separate review before packaging. The manifest protects against accidental changes. An attacker can replace the manifest and checker together, so verify the ZIP checksum against a trusted source before executing code.

## Privacy and distribution

Keep personal profiles, source data, API keys and run folders outside the repository. Profile resolution requires an explicit private file. Generated outputs may include author details, machine paths and research data. Inspect them separately. Review project scripts before execution. Use sandboxed workspaces and authorize any dependency installs separately.

See [Apache 2.0](LICENSE), [NOTICE](NOTICE) and the [third-party inventory](docs/THIRD_PARTY_LICENSES.md) before redistribution.

See the [venue and disclosure worksheet](references/venue-review.md) before choosing a submission format.

## Workflow

An independent scientific workflow organized around a research direction and the authoritative [submission production contract](references/submission-production.md). Full new runs set submission_contract_version: 1; historical manifests and explicit limits are unchanged. The objective is a submission-ready package in the retained V2 style, with defensible science and genuine independent acceptance.

**Release scope:** limited component/integration validation. No native paper run, prior project rerun, live API call or discovery is part of construction. V2 and historical projects remain unchanged.

## Defaults

- Native Codex coordinator/specialists with existing authentication; no API key/local server required.
- Foreground. `dispatch` emits compact tasks and reservations, never a nested model coordinator. The initiating chat invokes actual native workers and records receipts.
- One ordinary-artifact review, two high-risk scientific reviews, three distinct final whole-package reviewers. Structural certification reuses accepted current reviews, not an extra LLM.
- Direction/hypotheses are provisional. Accepted essential contribution unlocks writing; optional extensions can be deferred. Theoretical work does not invent a dataset.
- No imposed time, call, token, retry, visual-attempt or branch caps by default. Account for actual/unavailable usage; preserve explicit user and legacy frozen limits across recovery.
- Exact retained V2 typography, approximately 15-page target, separate main/supplement sources and PDFs, six main/five supplementary figures, mandatory native imagegen graphical abstract and quest2paper-svg editable master. The inventory is enforced; report conflicting user/venue constraints honestly and never pad or fabricate evidence.
- Required late final_humanization follows draft approval and passes independent semantic review before graphical-abstract work. submission_package follows final_audit; COMPLETE requires venue/declarations/current outputs/reproduction. Technical reports preserve findings without successful completion.

## Future authorized project

Use Python 3.11+ and a separate project root. Copy `paper_input/project.yaml`, supply a direction and applicable material. Author/venue fields may be pending during research; missing required assertions block stronger publication labels. Do not use this skill directory as the research workspace.

These examples do not authorize a research run during installation:

```text
python "<SKILL>/scripts/run_pipeline.py" --run "<PROJECT>/runs/paper-001" init --project "<PROJECT>" --config "<PROJECT>/project.yaml"
python "<SKILL>/scripts/run_pipeline.py" --run "<RUN>" readiness
python "<SKILL>/scripts/run_pipeline.py" --run "<RUN>" research --kind direction --record "<PROJECT>/direction.json"
python "<SKILL>/scripts/run_pipeline.py" --run "<RUN>" research --kind applicability --record "<PROJECT>/applicability.json"
python "<SKILL>/scripts/run_pipeline.py" --run "<RUN>" research --kind contribution_plan --record "<PROJECT>/contribution-plan.json"
python "<SKILL>/scripts/run_pipeline.py" --run "<RUN>" budget
python "<SKILL>/scripts/run_pipeline.py" --run "<RUN>" dispatch --preview
python "<SKILL>/scripts/run_pipeline.py" --run "<RUN>" dispatch
```

Perform the compact packet using genuine host tools with exclusive file ownership. Register actual receipts with `native-receipt --receipt FILE`; settle reserved calls with `usage --task-id ID --record FILE`. Unknown token counts are unavailable, not zero. Quest2Paper retains the internal role prefix `rpp_v3_*` for compatibility. Install project-locally when needed; actual runtime discovery requires the host to refresh definitions.

`init --install-deps` installs declared project-scoped dependencies only with authorization. Host launcher/file checks differ from genuine sandbox/discovery/image capability. Probe image capabilities only when selected production requires them.

## Native Codex only

This installation uses `execution_profile.mode: native_codex` for every task.
No DeepSeek credentials, Docker executor or API coordinator are required.
The initiating chat coordinates actual native workers and independent reviewers.
See [native-only operation](references/native-only.md) for preserved historical runs.

## Review and recovery

`prepare-handoff` hashes actual inputs/outputs; `submit` freezes a version; `review-batch` validates assigned independent current-packet reports. Preserve unaffected science and revalidate affected substantive changes. No administrative version change counts as scientific progress.

```text
python "<SKILL>/scripts/run_pipeline.py" --run "<RUN>" status
python "<SKILL>/scripts/run_pipeline.py" --run "<RUN>" core-readiness
python "<SKILL>/scripts/run_pipeline.py" --run "<RUN>" journal-readiness
python "<SKILL>/scripts/run_pipeline.py" --run "<RUN>" pause
python "<SKILL>/scripts/run_pipeline.py" --run "<RUN>" continue
python "<SKILL>/scripts/run_pipeline.py" --run "<RUN>" cancel
python "<SKILL>/scripts/run_pipeline.py" --run "<RUN>" resolve --stage NAME --evidence FILE --resolution "Observed correction and recheck"
```

Pause/stop signals work and preserves state; confirm actual native/remote termination separately. On explicit resume reconcile interrupted workers/reservations and reuse matching validated artifacts. Final-review packet recovery uses final-review-packet --stage NAME; failed final reviews require route-final-revision --stage NAME --affected-stages SOURCE... --reason TEXT, actual changed source repairs and fresh independent checks. Reports/issues/budgets remain preserved. Never schedule continuation automatically. Read [workflow](references/v3-workflow.md), [stage contracts](references/stage-contracts.md) and [acceptance](references/acceptance.md). Exact schema interfaces are in shipped code/fixtures; never fabricate receipts or qualification.

## Numerics, skills and style

`qualify --spec FILE` checks declared exact solver/code against independent cases before outcome-bearing production. Generated controllers use validated authorization/status/exception APIs. `reproduce --spec FILE` starts from declared hashes in a clean workspace with expected outputs initially absent and checks exact/tolerant results. A copied result or exit zero alone is inadequate. Pure theoretical manuscripts still require fresh document/build reproduction. Their reproducibility_code may consist of a TeX build script and proof-source verification; declare actual source/compiler inputs and expected build/verification outputs. No numerical analysis or solver is forced when reviewed applicability marks it unnecessary. Current manuscript acceptance requires fresh PDFs to match the accepted SHA-256 hashes, with actual accepted TeX/BibTeX/supplement source hashes; structural/JSON PDF equivalence is not implemented. SOURCE_DATE_EPOCH/FORCE_SOURCE_DATE are supported, and any approved normalization must be applied consistently so exact bytes still match. Computational deliverables additionally declare analysis_reproduction_outputs. See [numerical qualification](references/numerical-qualification.md).

`skills --task TASK --select PATH... --artifacts OUTPUT...` records selected skill hashes and outputs. Relevant K-Dense/Nature, mathematics, literature/citations, plotting and LaTeX/PDF tools require separate setup. Editing, AI design and SVG instructions ship with this copy; names in documentation do not prove actual invocation. Load only necessary guidance.

The [publication profile](references/publication-profile.md) retains actual fonts, dimensions, pink links and two-column mathematics. Supplement substantiates the main contribution. Quantitative figures require traced data; mandatory contract-1 graphical abstracts are separately checked and reconstructed to genuine editable vectors. A bitmap-only SVG is insufficient. Live tools and third-party rights remain dependencies; verification is pending until exercised.

Private profiles/credentials stay outside releases. Published examples provide design guidance, not current-study data or republication permission. Unavailable integrations produce explicit dependency conditions, not automatic install/download/spending authorization.

## Unattended/providers/compatibility

Unattended execution requires explicit user consent and frozen `execution.mode: unattended` plus `unattended_authorized: true`. Foreground `supervise` returns a dispatch packet; watcher/scheduling commands require authorized unattended mode. All research tasks use native Codex; external model/API execution is not available in this edition.

V1/V2 projects are not auto-migrated. A new schema-3 run may import old hashed artifacts as inputs without automatically accepting claims. Never edit old schemas/frozen hashes to bypass isolation.
