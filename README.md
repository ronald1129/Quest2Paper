# Quest2Paper

[![Native Codex](docs/badges/host.svg)](references/native-only.md) [![Python 3.11 or later](docs/badges/python.svg)](#quick-start) [![13 agent roles](docs/badges/agents.svg)](#agent-directory) [![279 offline tests passed](docs/badges/tests.svg)](#validation) [![Private review](docs/badges/status.svg)](#sharing-and-license)

**Autonomous scientific research across disciplines, from a research direction and data to a complete paper.**

Bring a question and the data you have, or start with a conjecture, code or research notes. In Codex, use `$quest2paper` to coordinate the investigation. You set the scope, permissions and budget.

[Features](#features) · [What makes Quest2Paper different](#what-makes-quest2paper-different) · [Quick start](#quick-start) · [Examples](#example-prompts) · [Agents](#agent-directory) · [Validation](#validation) · [Credits](docs/CREDITS.md)

> **Private review edition.** The software has passed offline tests. Scientific performance across fields and complete live runs remain unverified. The editing, figure design and SVG skills are included. Full production still requires [external tools and skills](#companion-skills).

<a name="features"></a>

## ✨ Features

- 🧭 **Research planning** — Turn a broad direction into testable questions and define what would change the conclusion.
- 🤖 **13 specialist roles** — A Codex coordinator assigns tasks and runs independent work in parallel when capacity allows.
- 🔍 **Literature review** — Connect manuscript claims to supporting passages in primary sources.
- 🧪 **Hypothesis testing** — Compare rival explanations and separate exploratory findings from independent confirmation.
- 📐 **Mathematical reasoning** — Check assumptions, develop proofs and search for counterexamples.
- 📊 **Numerical analysis** — Test solvers against known cases and record uncertainty, convergence and failures.
- 🛡️ **Independent review** — Separate authors from reviewers and send affected claims back for correction.
- 📝 **Manuscript preparation** — Draft the paper and supplement, then check that edits preserve scientific meaning.
- 🎨 **Scientific figures** — Build plots from evidence and reconstruct the approved graphical abstract as editable SVG.
- 🔄 **Reproducibility** — Rebuild outputs in a clean workspace and compare them with the accepted results.
- 📦 **Research package** — Assemble manuscript sources, PDFs, figures and reproduction code in a verified archive.

**A negative result can support a complete paper.** If essential evidence is missing, the workflow reports what remains unresolved. Work stays visible in chat by default. [Unattended execution](references/unattended-operation.md) and external submission each require separate authorization.

![Figure 1. The coordinator assigns tasks. Specialists produce work and independent reviewers check it. Accepted claims can advance to a manuscript, while unresolved results return to review or a report.](docs/figures/workflow.svg)

*Figure 1. The Quest2Paper research workflow. [Open the full-size diagram](docs/figures/workflow.svg).*

<a name="what-makes-quest2paper-different"></a>

## 🧭 What makes Quest2Paper different

Quest2Paper organizes a project around **which claims the evidence supports and which decisions must be revisited when evidence changes**. The same record connects the original question to the analysis, reviewed manuscript and rebuilt outputs.

Imagine a reviewer finds that records from the same participant appeared in both training and test data. The performance estimate is now in doubt. The team must fix the split, rerun the analysis, revisit the affected figure and manuscript claims, and obtain fresh review. A polished draft or a successful PDF build cannot clear the scientific objection.

| Design choice | What it means in practice |
|---|---|
| [Separate production and review](references/acceptance.md) | An agent cannot approve its own work. Reviewers inspect a frozen version. A coordinator cannot overrule an unresolved rejection. |
| [Different evidence for different questions](references/stage-contracts.md) | A theoretical claim needs a proof or a narrower statement. An empirical hypothesis suggested by the data needs fresh confirmation or an exploratory label. |
| [Check the method before trusting the result](references/numerical-qualification.md) | Test numerical code against independent cases, boundaries and convergence criteria. A failed solver leaves a scientific question open. |
| [Preserve meaning through editing](references/humanize-integration.md) | Compare revisions with the approved sources. Check that numbers, assumptions, uncertainty and negative findings survive the rewrite. |
| [Rebuild before release](references/sharing-release.md) | Regenerate declared outputs in a clean workspace and check the extracted sharing package. Track scientific acceptance separately from build success. |

### ⚖️ How it compares with related projects

These projects overlap. This comparison describes their documented goals and the role Quest2Paper is designed to play. No head-to-head performance study has been run.

| Project | Documented focus | Where Quest2Paper puts the emphasis |
|---|---|---|
| [AI Scientist](https://github.com/SakanaAI/AI-Scientist) and [AI Scientist v2](https://arxiv.org/abs/2504.08066) | Generate ideas, run experiments and write papers, with v2 exploring experiments through tree search | Track individual claims through independent checks, corrections and a final package review, including a proof route for theory. |
| [AI-Researcher](https://arxiv.org/abs/2505.18705) | Conduct autonomous AI research and evaluate it with Scientist-Bench | Start with the researcher's materials and define the evidence required for that project, including when to stop with an unresolved result. |
| [K-Dense Scientific Agent Skills](https://github.com/K-Dense-AI/scientific-agent-skills) | Provide reusable procedures for scientific tasks | Coordinate selected skills across a study and record the versions and artifacts actually used. K-Dense is also an upstream dependency. |
| [PaperQA2](https://arxiv.org/abs/2409.13740) | Search and synthesize research literature and detect contradictions | Connect supporting passages to manuscript claims, then review those claims alongside the project's own proofs, data and analyses. |

<a name="whats-included"></a>

## 📦 What’s included

| You want to… | Where to start | What to expect |
|---|---|---|
| Turn a question into a study | [Project template](paper_input/project.yaml) | A bounded question, competing explanations and evidence that could change the conclusion |
| Test a mathematical claim | [Mathematics workflow](references/mathematician-agent-prompt.md) | Explicit assumptions, proof obligations and a search for counterexamples |
| Check a numerical result | [Numerical qualification](references/numerical-qualification.md) | Independent test cases, convergence checks and a record of failures |
| Prepare a manuscript | [Writing and production](references/manuscript-and-release.md) | Reviewed claims, figures, supplementary material and an audit of editorial changes |
| Reproduce a result | [Reproduction example](references/reproduction-spec-example.json) | A fresh build from declared inputs, with hashes or tolerances for expected outputs |

<details>
<summary><strong>📑 Contents</strong></summary>

- [Features](#features)
- [What makes Quest2Paper different](#what-makes-quest2paper-different)
- [Quick start](#quick-start)
- [Example prompts](#example-prompts)
- [How independent review works](#how-independent-review-works)
- [Agent directory](#agent-directory)
- [Companion skills](#companion-skills)
- [Manuscript and figure production](#manuscript-and-figure-production)
- [Validation](#validation)
- [Proposed scientific benchmarks](#proposed-scientific-benchmarks)
- [Troubleshooting](#troubleshooting)
- [Contributing](#contributing)
- [Acknowledgments and citation](#acknowledgments-and-citation)
- [Sharing and license](#sharing-and-license)

</details>

<a name="quick-start"></a>

## 🚀 Quick start

You need **Python 3.11+** for the checks, **Git** for optional downloads, and **Codex with native agents** for research. You can inspect the package and run its tests offline without a Codex account. This edition has no Claude Code adapter.

### 🔎 1. Inspect the source

Start in the clean, extracted folder containing `SKILL.md`. Review scripts before running them.

```sh
python3 -B scripts/check_release.py
python3 -B scripts/setup_skills.py --check
python3 -B scripts/doctor.py
```

These commands make no downloads. The first checks file integrity and common privacy risks. The others report missing companions and packages. A nonzero dependency check is expected on a fresh machine. If the **release check** fails, inspect the differences before proceeding.

### 📂 2. Install the skill and preview project agents

For setup details, see the [operator guide](GUIDE.md#install-for-codex). If GitHub extracted a folder named `Quest2Paper-main`, rename that folder to `quest2paper`. Copy the clean folder to `~/.codex/skills/quest2paper` only if that location is unused. Keep your project outside it. Review the [Python requirements](requirements.txt) for full runs. Project initialization requires PyYAML.

From the installed skill folder, preview the agent files for a new example project on macOS or Linux.

```sh
PROJECT="$HOME/quest2paper-example"
mkdir -p "$PROJECT"
python3 -B scripts/install_agents.py --scope project --project "$PROJECT" --dry-run
```

After reviewing the proposed destinations, run the following in the same shell. The copy command asks before replacing an existing configuration.

```sh
python3 -B scripts/install_agents.py --scope project --project "$PROJECT"
cp -i paper_input/project.yaml "$PROJECT/project.yaml"
```

### 🔌 3. Choose the dependencies

Open the project in a fresh Codex session. On first use, the skill asks which missing repositories to download. For a manual setup, run `python3 -B scripts/setup_skills.py` from the installed skill folder. Press **Enter** to skip a repository. Skipping can block the stages that depend on it. Existing installations are preserved.

### 💬 4. Ask for a plan

Edit `project.yaml` with your research direction and permissions. Set any time or call limits you need. Full runs have no default cap. Try this first:

```text
Use $quest2paper to review project.yaml.
Show me the proposed question, the evidence required to answer it,
missing dependencies and the first decision I need to make.
Stop after the plan. Ask me before downloading or running anything.
```

<a name="example-prompts"></a>

## 💡 Example prompts

### 🧠 Can a decoder generalize to people it has never seen?

```text
Use $quest2paper to test whether a compact temporal CNN improves
left versus right motor imagery decoding over common spatial patterns
with shrinkage LDA. I have de-identified EEG epochs, event markers,
session IDs, participant IDs and a preprocessing log.

Check event timing, overlapping windows and prior use of the test set.
Keep every session from a participant in the same outer fold. Fit
preprocessing and tune both models inside training folds only.
Estimate the paired difference in balanced accuracy per participant
and bootstrap participants for a 95% interval. Check whether removing
frontal channels changes the result before interpreting neural activity.

Within the approved budget, continue through independent review and
reproduction. Write the paper and supplement if the evidence supports
a contribution, including a well-supported null result. Report missing
evidence and unresolved limitations. Stop before external submission.
```

**What would change the conclusion?** If the advantage vanishes when entire participants are held out, the experiment provides little support for deploying the decoder on new people. A frontal-channel sensitivity analysis alone cannot establish the source of a signal.

### 🔬 Try a synthetic split audit

Run `python3 -B examples/eeg_leakage.py` from the repository root. The [example](examples/eeg_leakage.py) generates five windows per synthetic participant. Each person has a stable eight-feature fingerprint and a randomly assigned label. A nearest-neighbor classifier sees only the features.

| Test split | People shared with training | Correct windows |
|---|---:|---:|
| Last window of every participant | 80 | 80/80 (100%) |
| All windows from 16 unseen participants | 0 | 38/80 (47.5%) |

The classifier can recognize an individual and recall their arbitrary label. The second split removes that shortcut. These numbers come from one fixed synthetic example. There are only 16 independent test participants in the second row. A real study needs participant-level uncertainty estimates.

### 🤖 Does pretraining help with limited labels?

```text
Use $quest2paper to compare a masked EEG encoder against the same
architecture trained from scratch at 5%, 20% and 100% of labeled trials.
Audit subject overlap with the pretraining corpus. Freeze a held-out
site and use matched seeds, training budgets and tuning trials.
Prespecify the 20% contrast as primary. Report performance by site,
calibration and training cost. If pretraining provenance is unavailable,
flag the limit on claims about unseen participants.
```

### 📐 When does a graph model lose spatial information?

```text
Use $quest2paper to study repeated averaging over a connected,
undirected EEG electrode graph with positive self-loops. Derive
the limit of row-normalized propagation and bound convergence using
the second-largest eigenvalue magnitude. Test a disconnected graph
and a bipartite graph without self-loops. Ask an independent reviewer
which conclusions survive nonlinear layers and learned weights.
```

### 🔄 Reproduce a time-resolved decoding figure

```text
Use $quest2paper to reconstruct the reported decoding curve from
trial predictions, fold assignments and event timestamps. Verify
the time origin, chance line, participant weighting and correction
for multiple time points. Compare numeric values before plotting.
Record missing inputs and wait for approval before executing my code.
```

### ⏱️ Will it keep working until the paper is finished?

The [default project](paper_input/project.yaml) runs in the foreground. The coordinator advances while the Codex session is active and work is permitted. Closing the session can interrupt progress. Resume from the saved project state and check the next pending action.

[Unattended execution](pipeline/supervisor.py) requires explicit authorization, a running supervisor and an available Codex CLI. Both modes respect budgets and review gates. Missing inputs, exhausted limits, failed checks or a decision requiring human judgment can stop progress. A defensible outcome may be a narrower finding or a blocker report. Neither mode guarantees a finished paper or authorizes submission.

<a name="how-independent-review-works"></a>

## 🛡️ How independent review works

A specialist produces an artifact. The coordinator records its version and sends that exact version to reviewers. Producers cannot approve their own work. If a result changes, the pipeline identifies which downstream claims need another check.

| Review scope | Independent reviewers | Main question |
|---|---:|---|
| Ordinary artifact | 1 | Does the evidence support this specific output? |
| High-risk mathematics, methods or computation | 2 | Do complementary checks agree on the assumptions and result? |
| Final frozen package | 3 | Do the science, methods and reproduction record support the complete package? |

A negative finding can be a valid contribution. An unresolved essential claim blocks manuscript completion. The [acceptance rules](references/acceptance.md) explain how corrections, rejected work and new evidence are handled.

<details>
<summary><strong>🔬 Figure 2 · Follow a hypothesis through review</strong></summary>

![Theory proceeds through proof or counterexample. Empirical discovery needs independent confirmation. Both paths lead to a reviewed claim or a documented blocker.](docs/figures/investigation.svg)

[Open Figure 2](docs/figures/investigation.svg). The illustration describes the original bundled library. This edition installs selected companion skills separately.

</details>

<a name="agent-directory"></a>

## 🤖 Agent directory

These are roles the coordinator can call as needed. The default project template allows up to three active stages, subject to host capacity. Select a role to inspect its instructions.

| Role | Responsibility |
|---|---|
| 🧭 [Coordinator](agents/rpp_v3_coordinator.toml) | Tracks decisions, task ownership, budgets and unresolved issues in the initiating chat |
| 📚 [Literature specialist](agents/rpp_v3_literature.toml) | Checks primary sources and links passages to claims |
| 🧪 [Methodologist](agents/rpp_v3_methodology.toml) | Defines the study design, rival explanations and failure criteria |
| 📐 [Mathematician](agents/rpp_v3_mathematician.toml) | Develops proofs and records assumptions |
| 📊 [Statistics specialist](agents/rpp_v3_statistics.toml) | Implements analyses, diagnostics and reproduction scripts |
| ✍️ [Manuscript author](agents/rpp_v3_manuscript.toml) | Writes the main paper and supplement from reviewed evidence |
| 🎨 [Figure specialist](agents/rpp_v3_figures.toml) | Creates evidence-backed plots and graphical abstracts |
| 🖋️ [Editable figure specialist](agents/rpp_v3_editable_figure.toml) | Reconstructs approved artwork as editable SVG objects |
| 📄 [LaTeX specialist](agents/rpp_v3_latex.toml) | Builds and inspects the manuscript and supplement PDFs |
| 🔬 [Science reviewer](agents/rpp_v3_science_reviewer.toml) | Checks the scope of claims and fidelity of edits |
| 🧮 [Mathematics reviewer](agents/rpp_v3_math_reviewer.toml) | Independently examines proofs and numerical reasoning |
| 🔄 [Reproduction reviewer](agents/rpp_v3_repro_reviewer.toml) | Checks code, input provenance and fresh regeneration |
| 📋 [Final auditor](agents/rpp_v3_final_auditor.toml) | Checks the complete package and identifies unsupported readiness claims |

<a name="companion-skills"></a>

## 🧩 Companion skills

### Included with Quest2Paper

- ✍️ **[Humanize Scientific Writing](skills/humanize-scientific-writing/SKILL.md)** runs after draft approval. It checks 185 vocabulary entries and 32 patterns in context, records editing decisions and protects scientific claims. [See a sample audit](skills/humanize-scientific-writing/examples/demo-audit.json).
- 🎨 **[AI Figure Design](skills/ai-figure-design/SKILL.md)** is optional. It plans the visual story, reviews the design and prepares the handoff for editable artwork. In the existing [project template](paper_input/project.yaml), change `instructions.visual_abstract.generator` from `imagegen` to `ai-figure-design` before initialization to select it. Native image generation still requires host access.
- 📐 **[Quest2Paper SVG](skills/quest2paper-svg/SKILL.md)** reconstructs approved graphics as editable vectors and checks the PDF and PNG against the source.

All three skills load directly from this repository. Quest2Paper verifies their support files before use. No separate installation or download is needed for these skills.

### External dependencies

**No K-Dense or Nature Skills library is bundled.** The installer offers two pinned public repositories. It fetches a shallow snapshot and keeps selected files and attribution records. See the [source map](docs/CREDITS.md) for revisions, licenses and individual contributions.

| Source | Selected skills | What they contribute |
|---|---|---|
| [K-Dense](https://github.com/K-Dense-AI/scientific-agent-skills) | `literature-review`, `experimental-design` | Search strategy, controls and study design |
| K-Dense | `sympy`, `statistical-analysis`, `scientific-writing` | Symbolic checks, statistical methods and supplementary writing |
| [Nature Skills](https://github.com/Yuan1z0825/nature-skills) | `nature-academic-search`, `nature-citation` | Source discovery and claim-level citations |
| Nature Skills | `nature-figure`, `nature-writing` | Figure composition and manuscript structure |
| Codex host | `imagegen` | Initial graphical abstract and visual corrections |

K-Dense and Nature Skills go under `~/.codex/rpp-v3-dependencies/`. Download consent covers the selected repositories only. Review third-party instructions and scripts before use.

<a name="manuscript-and-figure-production"></a>

## 📝 Manuscript and figure production

The [production contract](references/submission-production.md) specifies six main figures, five supplementary figures and a separate editable graphical abstract. Check venue requirements early. If the evidence cannot support the figure count, report the conflict instead of padding the manuscript.

<details>
<summary><strong>✍️ Figure 3 · Check that editing preserves meaning</strong></summary>

![The editing workflow compares approved and revised text, protects quantities and references, and calls for an independent semantic review.](docs/figures/editing.svg)

[Open Figure 3](docs/figures/editing.svg) · [Editorial review requirements](references/humanize-integration.md)

</details>

<details>
<summary><strong>🎨 Figure 4 · Rebuild approved artwork as editable SVG</strong></summary>

![Reviewers check the image against the science before a specialist reconstructs its labels, paths and shapes and compares the final rendering.](docs/figures/graphical-abstract.svg)

[Open Figure 4](docs/figures/graphical-abstract.svg) · [Graphical abstract workflow](references/visual-abstract-workflow.md)

</details>

A complete package includes editable manuscript sources, PDFs, figures, reproduction code and a [verified sharing archive](references/sharing-release.md). A blocked run can still produce a useful report with failed checks and next steps. Journal acceptance remains an external decision.

<a name="validation"></a>

## ✅ Validation

**279 offline tests passed** in the review build. The suite covers workflow state, review decisions, numerical checks, reproduction, installer consent and release integrity. The test count is a snapshot. It does not measure scientific accuracy or confirm live agent execution.

To run the tests on macOS or Linux, use an isolated environment outside the source tree. Installing the test dependencies may require network access.

```sh
python3 -m venv ../quest2paper-test-env
. ../quest2paper-test-env/bin/activate
python -m pip install -r requirements-test.txt
python -B -m pytest -q
```

The default suite tests all three included skills and uses temporary fixtures for external skills. To check discovery with real companions installed, run `python -B -m pytest -q --installed-skills`. Neither mode launches a paper run.

### 🧪 Try three offline demonstrations

With the test environment above active, run these small examples without private data, a model or a research budget.

```sh
python -B -m pytest -q \
  tests/test_v3_operations.py::test_citation_passage_tampering_fails \
  tests/test_v3_numerics.py::test_exit_zero_preexisting_output_never_passes \
  tests/test_v3_numerics.py::test_reproduction_numeric_mismatch_and_input_mutation_fail
```

Expect **3 passed**. Each test passes when the pipeline catches a problem. The first changes a cited passage after review. The second leaves an old result on disk while the program exits successfully without generating a replacement. The third supplies an incorrect expected value and then tests a script that modifies its input. These examples exercise software safeguards only.

<a name="proposed-scientific-benchmarks"></a>

## 📊 Proposed scientific benchmarks

**Planned evaluation.** No complete study or comparative score is reported here. The first three demonstrations should use public or synthetic materials and publish failures alongside successful runs.

| Study | Proposed task | What independent reviewers would check |
|---|---|---|
| Graph theory | Derive the limit of electrode graph averaging and test disconnected and periodic cases | Can a reviewer reproduce the proof and identify which assumptions each counterexample breaks? |
| Machine learning | Compare a pretrained encoder with a matched model trained from scratch across sites | Does pretraining include any test participants? Are compute budgets and tuning opportunities matched? |
| EEG decoding | Compare a temporal CNN and a spatial-filter baseline on held-out participants | Are folds independent, preprocessing fitted inside folds and intervals computed across people? |

For each study, publish the original prompt, permitted inputs, code, environment, manuscript or blocker report, review history and reproduction instructions. Freeze the evaluation criteria before running the study. Compare with a single-agent baseline under the same model, materials, tools and budget. Repeat each condition and include every attempt.

Report citation support as the fraction of sampled claims backed by their cited passages, reproduction as the fraction of declared outputs rebuilt within tolerance, and expert judgments of correctness and clarity with blinded scoring where feasible. Report elapsed time, model usage, cost when available and human interventions per attempt. Score justified decisions to stop separately from successful manuscript completion.

<a name="troubleshooting"></a>

## 🛠️ Troubleshooting

| Symptom | What to check |
|---|---|
| Release check reports a change | Compare against a clean extraction. Look for modified files, caches, symlinks or extra files before rebuilding the manifest. |
| A companion is missing | Run `python3 -B scripts/setup_skills.py --check`. Review the [dependency map](docs/CREDITS.md) for separately supplied tools. |
| Codex cannot see the roles | Check the project’s `.codex/agents` folder, then open a fresh session in that project. |
| A revised claim still shows a blocker | Check the rejected artifact version and the required resolution evidence in the [review rules](references/acceptance.md). |
| A venue requires different figures or disclosures | Complete the [venue worksheet](references/venue-review.md) and record conflicts before rendering. |

<a name="contributing"></a>

## 🤝 Contributing

For a bug report, include the command, expected result, actual result and a minimal synthetic example. Remove local paths, credentials, manuscript text and participant data. For a change, describe which scientific decision it affects, add a regression test and report the test mode used. Keep generated research outputs outside the source tree.

<a name="acknowledgments-and-citation"></a>

## 🙏 Acknowledgments and citation

The four workflow illustrations were adapted from slides 5–8 of the original project presentation. The [credits](docs/CREDITS.md) distinguish upstream projects, adaptations and related research. In a methods section, record the pipeline revision, relevant settings and the actual tools and skill versions used. Follow each upstream project’s citation instructions, including [K-Dense’s citation file](https://github.com/K-Dense-AI/scientific-agent-skills/blob/49c6e97775eaa18ba791bebe23162a70ae601c18/CITATION.cff).

<a name="sharing-and-license"></a>

## 🔒 Sharing and license

Quest2Paper is in private review. Original software, documentation and skill instructions are licensed under [Apache 2.0](LICENSE). See [NOTICE](NOTICE), [third-party terms and artwork exclusions](docs/THIRD_PARTY_LICENSES.md) and [credits](docs/CREDITS.md). Confirm illustration rights before public release. Keep private data and run directories outside the source tree.

[How to contribute](CONTRIBUTING.md) · [Security](SECURITY.md) · [Citation](CITATION.cff) · [Changes](CHANGELOG.md)
