# Research Paper Pipeline V3

[![Native Codex](docs/badges/host.svg)](references/native-only.md) [![Python 3.11 or later](docs/badges/python.svg)](#quick-start) [![13 agent roles](docs/badges/agents.svg)](#agent-directory) [![208 offline tests passed](docs/badges/tests.svg)](#validation) [![Private review](docs/badges/status.svg)](#sharing-and-license)

**Autonomous scientific research in any field, from a research direction and data to a complete paper.**

Research Paper Pipeline V3 is a Codex skill designed to carry out a scientific investigation across disciplines. Start with a direction you want to explore and the data you have. You can also bring code, preliminary results or a theoretical conjecture. You don’t need a finished hypothesis or a draft.

- **You set the direction.** Define the question or broad objective, what the agents may access and how much time or computation they may use.
- **The agents conduct the investigation.** A coordinator assigns specialists to review the literature, develop competing hypotheses, design tests, analyze data or construct proofs. Independent reviewers challenge the findings and send weak claims back for revision.
- **The team produces the paper when the evidence supports it.** The agents write the manuscript and supplement, create figures and an editable graphical abstract, and verify that the paper and computational results can be rebuilt from their sources.

A negative result can support a complete paper. If essential evidence is missing, the team reports what it found, what remains unresolved and what would settle the question.

By default, the work stays visible in your Codex chat. [Unattended execution](references/unattended-operation.md) requires explicit authorization. You retain control over scope changes and journal submission.

[Quick start](#quick-start) · [Example prompts](#example-prompts) · [Agent directory](#agent-directory) · [Companion skills](#companion-skills) · [Operator guide](GUIDE.md) · [Credits](docs/CREDITS.md)

![Figure 1. The coordinator assigns tasks. Specialists produce work and independent reviewers check it. Accepted claims can advance to a manuscript, while unresolved results return to review or a report.](docs/figures/workflow.svg)

*Figure 1. The research workflow, from the ResearchOS presentation. [Open the full-size diagram](docs/figures/workflow.svg).*

## What’s included

| You want to… | Where to start | What to expect |
|---|---|---|
| Turn a question into a study | [Project template](paper_input/project.yaml) | A bounded question, competing explanations and evidence that could change the conclusion |
| Test a mathematical claim | [Mathematics workflow](references/mathematician-agent-prompt.md) | Explicit assumptions, proof obligations and a search for counterexamples |
| Check a numerical result | [Numerical qualification](references/numerical-qualification.md) | Independent test cases, convergence checks and a record of failures |
| Prepare a manuscript | [Writing and production](references/manuscript-and-release.md) | Reviewed claims, figures, supplementary material and an audit of editorial changes |
| Reproduce a result | [Reproduction example](references/reproduction-spec-example.json) | A fresh build from declared inputs, with hashes or tolerances for expected outputs |

**Scope.** This private edition includes the workflow engine, 13 Codex role definitions, templates and offline tests. External skill libraries are separate. Full manuscript production requires a separately supplied editing skill and native image generation. End-to-end scientific validation remains open.

<details>
<summary><strong>Contents</strong></summary>

- [Quick start](#quick-start)
- [Example prompts](#example-prompts)
- [How independent review works](#how-independent-review-works)
- [Agent directory](#agent-directory)
- [Companion skills](#companion-skills)
- [Manuscript and figure production](#manuscript-and-figure-production)
- [Validation](#validation)
- [Troubleshooting](#troubleshooting)
- [Contributing](#contributing)
- [Acknowledgments and citation](#acknowledgments-and-citation)
- [Sharing and license](#sharing-and-license)

</details>

## Quick start

You need **Python 3.11+** for the checks, **Git** for optional downloads, and **Codex with native agents** for research. You can inspect the package and run its tests offline without a Codex account. This edition has no Claude Code adapter.

### 1. Inspect the source

Start in the clean, extracted folder containing `SKILL.md`. Review scripts before running them.

```sh
python3 -B scripts/check_release.py
python3 -B scripts/setup_skills.py --check
python3 -B scripts/doctor.py
```

These commands make no downloads. The first checks file integrity and common privacy risks. The others report missing companions and packages. A nonzero dependency check is expected on a fresh machine. If the **release check** fails, inspect the differences before proceeding.

### 2. Install the skill and preview project agents

Copy the clean folder to `~/.codex/skills/research-paper-pipeline-v3` only if that location is unused. Keep your project outside it. Use the [operator guide](GUIDE.md#install-for-codex) for setup details and the [Python requirements](requirements.txt) for full runs.

From the installed skill folder, preview the agent files for a new example project on macOS or Linux.

```sh
PROJECT="$HOME/rpp-example"
mkdir -p "$PROJECT"
python3 -B scripts/install_agents.py --scope project --project "$PROJECT" --dry-run
```

After reviewing the proposed destinations, run the following in the same shell. The copy command asks before replacing an existing configuration.

```sh
python3 -B scripts/install_agents.py --scope project --project "$PROJECT"
cp -i paper_input/project.yaml "$PROJECT/project.yaml"
```

### 3. Choose the dependencies

Open the project in a fresh Codex session. On first use, the skill asks which missing repositories to download. For a manual setup, run `python3 -B scripts/setup_skills.py` from the installed skill folder. Press **Enter** to skip a repository. Skipping can block the stages that depend on it. Existing installations are preserved.

### 4. Ask for a plan

Edit `project.yaml` with your research direction and permissions. Set any time or call limits you need. Full runs have no default cap. Try this first:

```text
Use $research-paper-pipeline-v3 to review project.yaml.
Show me the proposed question, the evidence required to answer it,
missing dependencies and the first decision I need to make.
Stop after the plan. Ask me before downloading or running anything.
```

## Example prompts

### Start with a research direction and data

```text
Use $research-paper-pipeline-v3 to investigate how urban tree cover
relates to summer heat. I have neighborhood temperature records,
canopy maps and a data dictionary. Start by checking what the data
can establish and which alternative explanations we can test.

Within the approved project scope and budget, carry the investigation
through analysis, independent review and reproduction. If the evidence
supports a contribution, prepare a complete paper with figures and
supplementary methods. Report unresolved limitations and stop before
submission.
```

### Compare two models on unseen data

```text
Use $research-paper-pipeline-v3 to plan a comparison of the baseline
and the proposed model. Several rows belong to each participant.
Identify the sampling unit, check for leakage across splits and define
what improvement would be meaningful before looking at test results.
```

**Look for** a split by participant, a baseline and a rule for interpreting small differences. If the test set already guided model selection, the plan should flag that limitation.

### Test a conjecture

```text
Use $research-paper-pipeline-v3 to investigate the conjecture in notes.tex.
List the assumptions, try small counterexamples and separate proven
steps from open lemmas. Ask an independent reviewer to check the
weakest step before drafting a theorem.
```

**Look for** a proof, a counterexample, a narrower claim or a precise record of the unresolved step.

### Reproduce a published figure

```text
Use $research-paper-pipeline-v3 to inspect my scripts and the source
data for Figure 2. Identify missing inputs and propose a clean rebuild.
Explain how to compare the regenerated values with the reported ones.
Wait for approval before executing project code.
```

**Look for** an input inventory, a reproducible command and a comparison rule agreed on before rebuilding.

## How independent review works

A specialist produces an artifact. The coordinator records its version and sends that exact version to reviewers. Producers cannot approve their own work. If a result changes, the pipeline identifies which downstream claims need another check.

| Review scope | Independent reviewers | Main question |
|---|---:|---|
| Ordinary artifact | 1 | Does the evidence support this specific output? |
| High-risk mathematics, methods or computation | 2 | Do complementary checks agree on the assumptions and result? |
| Final frozen package | 3 | Do the science, methods and reproduction record support the complete package? |

A negative finding can be a valid contribution. An unresolved essential claim blocks manuscript completion. The [acceptance rules](references/acceptance.md) explain how corrections, rejected work and new evidence are handled.

<details>
<summary><strong>Figure 2 · Follow a hypothesis through review</strong></summary>

![Theory proceeds through proof or counterexample. Empirical discovery needs independent confirmation. Both paths lead to a reviewed claim or a documented blocker.](docs/figures/investigation.svg)

[Open Figure 2](docs/figures/investigation.svg). The illustration describes the original bundled library. This edition installs selected companion skills separately.

</details>

## Agent directory

These are roles the coordinator can call as needed. The default project template allows up to three active stages, subject to host capacity. Select a role to inspect its instructions.

| Role | Responsibility |
|---|---|
| [Coordinator](agents/rpp_v3_coordinator.toml) | Tracks decisions, task ownership, budgets and unresolved issues in the initiating chat |
| [Literature specialist](agents/rpp_v3_literature.toml) | Checks primary sources and links passages to claims |
| [Methodologist](agents/rpp_v3_methodology.toml) | Defines the study design, rival explanations and failure criteria |
| [Mathematician](agents/rpp_v3_mathematician.toml) | Develops proofs and records assumptions |
| [Statistics specialist](agents/rpp_v3_statistics.toml) | Implements analyses, diagnostics and reproduction scripts |
| [Manuscript author](agents/rpp_v3_manuscript.toml) | Writes the main paper and supplement from reviewed evidence |
| [Figure specialist](agents/rpp_v3_figures.toml) | Creates evidence-backed plots and graphical abstracts |
| [Editable figure specialist](agents/rpp_v3_editable_figure.toml) | Reconstructs approved artwork as editable SVG objects |
| [LaTeX specialist](agents/rpp_v3_latex.toml) | Builds and inspects the manuscript and supplement PDFs |
| [Science reviewer](agents/rpp_v3_science_reviewer.toml) | Checks the scope of claims and fidelity of edits |
| [Mathematics reviewer](agents/rpp_v3_math_reviewer.toml) | Independently examines proofs and numerical reasoning |
| [Reproduction reviewer](agents/rpp_v3_repro_reviewer.toml) | Checks code, input provenance and fresh regeneration |
| [Final auditor](agents/rpp_v3_final_auditor.toml) | Checks the complete package and identifies unsupported readiness claims |

## Companion skills

**No K-Dense or Nature Skills library is bundled.** The installer offers three pinned public repositories. It fetches a shallow snapshot and keeps selected files and attribution records. See the [source map](docs/CREDITS.md) for revisions, licenses and individual contributions.

| Source | Selected skills | What they contribute |
|---|---|---|
| [K-Dense](https://github.com/K-Dense-AI/scientific-agent-skills) | `literature-review`, `experimental-design` | Search strategy, controls and study design |
| K-Dense | `sympy`, `statistical-analysis`, `scientific-writing` | Symbolic checks, statistical methods and supplementary writing |
| [Nature Skills](https://github.com/Yuan1z0825/nature-skills) | `nature-academic-search`, `nature-citation` | Source discovery and claim-level citations |
| Nature Skills | `nature-figure`, `nature-writing` | Figure composition and manuscript structure |
| [Scientific SVG Redraw](https://github.com/ShiweiWu-545/Scientific-Svg-Redraw) | `scientific-svg-redraw` | Editable reconstruction of approved artwork |
| Codex host | `imagegen` | Initial graphical abstract and visual corrections |
| Separately supplied | `humanize-scientific-writing` | Required late editing and change audit. No public installer is available here. |
| Optional local integration | `ai-figure-design` | Visual planning when explicitly selected |

K-Dense and Nature Skills go under `~/.codex/rpp-v3-dependencies/`. SVG Redraw goes under `~/.codex/skills/scientific-svg-redraw/`. Download consent covers the selected repositories only. Review third-party instructions and scripts before use.

## Manuscript and figure production

The [production contract](references/submission-production.md) specifies six main figures, five supplementary figures and a separate editable graphical abstract. Check venue requirements early. If the evidence cannot support the figure count, report the conflict instead of padding the manuscript.

<details>
<summary><strong>Figure 3 · Check that editing preserves meaning</strong></summary>

![The editing workflow compares approved and revised text, protects quantities and references, and calls for an independent semantic review.](docs/figures/editing.svg)

[Open Figure 3](docs/figures/editing.svg) · [Editorial review requirements](references/humanize-integration.md)

</details>

<details>
<summary><strong>Figure 4 · Rebuild approved artwork as editable SVG</strong></summary>

![Reviewers check the image against the science before a specialist reconstructs its labels, paths and shapes and compares the final rendering.](docs/figures/graphical-abstract.svg)

[Open Figure 4](docs/figures/graphical-abstract.svg) · [Graphical abstract workflow](references/visual-abstract-workflow.md)

</details>

A complete package includes editable manuscript sources, PDFs, figures, reproduction code and a [verified sharing archive](references/sharing-release.md). A blocked run can still produce a useful report with failed checks and next steps. Journal acceptance remains an external decision.

## Validation

**208 offline tests passed** in the review build. The suite covers workflow state, review decisions, numerical checks, reproduction, installer consent and release integrity. The test count is a snapshot. It does not measure scientific accuracy or confirm live agent execution.

To run the tests on macOS or Linux, use an isolated environment outside the source tree. Installing the three test dependencies may require network access.

```sh
python3 -m venv ../rpp-test-env
. ../rpp-test-env/bin/activate
python -m pip install "pytest>=8,<10" "PyYAML>=6,<7" "pypdf>=5,<8"
python -B -m pytest -q
```

The default suite uses temporary skill fixtures. To check discovery with real companions installed, run `python -B -m pytest -q --installed-skills`. Neither mode launches a paper run.

## Troubleshooting

| Symptom | What to check |
|---|---|
| Release check reports a change | Compare against a clean extraction. Look for modified files, caches, symlinks or extra files before rebuilding the manifest. |
| A companion is missing | Run `python3 -B scripts/setup_skills.py --check`. Review the [dependency map](docs/CREDITS.md) for separately supplied tools. |
| Codex cannot see the roles | Check the project’s `.codex/agents` folder, then open a fresh session in that project. |
| A revised claim still shows a blocker | Check the rejected artifact version and the required resolution evidence in the [review rules](references/acceptance.md). |
| A venue requires different figures or disclosures | Complete the [venue worksheet](references/venue-review.md) and record conflicts before rendering. |

## Contributing

For a bug report, include the command, expected result, actual result and a minimal synthetic example. Remove local paths, credentials, manuscript text and participant data. For a change, describe which scientific decision it affects, add a regression test and report the test mode used. Keep generated research outputs outside the source tree.

## Acknowledgments and citation

The four workflow illustrations come from slides 5–8 of the ResearchOS presentation. The [credits](docs/CREDITS.md) distinguish upstream projects, adaptations and related research. In a methods section, record the pipeline revision, relevant settings and the actual tools and skill versions used. Follow each upstream project’s citation instructions, including [K-Dense’s citation file](https://github.com/K-Dense-AI/scientific-agent-skills/blob/49c6e97775eaa18ba791bebe23162a70ae601c18/CITATION.cff).

## Sharing and license

This is a private review copy. A distribution license has not been selected. Confirm reuse rights for code, prompts and artwork before public release. Keep author profiles, credentials, unpublished data and run directories outside this repository. Inspect generated files and metadata separately. External submission requires explicit authorization.
