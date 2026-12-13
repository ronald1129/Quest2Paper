# Credits and dependency map

Quest2Paper coordinates research decisions, freezes evidence for review, tracks revisions and checks reproduction. Its specialists draw on the work below. A listed capability does not establish that a particular study used it. Cite the methods, software versions, data and skills actually used in your own work.

## Public companion repositories

Setup asks before fetching each repository. It fetches a shallow Git snapshot at the specified commit and retains selected directories, available root notices and a source record outside this repository. Review their terms and instructions before use.

| Source and pinned revision | Skill | Contribution |
|---|---|---|
| [K-Dense Scientific Agent Skills](https://github.com/K-Dense-AI/scientific-agent-skills/tree/49c6e97775eaa18ba791bebe23162a70ae601c18) | `literature-review` | Structures literature searches, screening and synthesis |
| K-Dense | `experimental-design` | Helps define controls, sampling units and failure criteria |
| K-Dense | `sympy` | Supports symbolic derivation and consistency checks |
| K-Dense | `statistical-analysis` | Guides analysis choice, assumptions and uncertainty |
| K-Dense | `scientific-writing` | Guides supplementary methods and reporting |
| [Nature Skills by Yuan1z0825](https://github.com/Yuan1z0825/nature-skills/tree/fac88c419fa0ad642014609e3084f52629cfee52) | `nature-academic-search` | Adds discipline-specific search guidance |
| Nature Skills | `nature-citation` | Connects manuscript claims with supporting sources |
| Nature Skills | `nature-figure` | Guides the layout and presentation of evidence |
| Nature Skills | `nature-writing` | Guides argument structure and scientific prose |

K-Dense provides [citation instructions](https://github.com/K-Dense-AI/scientific-agent-skills/blob/49c6e97775eaa18ba791bebe23162a70ae601c18/CITATION.cff) and an MIT license. The original development copy used an adaptation credited to [Mubuky/nature-skills](https://github.com/Mubuky/nature-skills) in its documentation. Its recorded derivative revision could not be verified publicly. This edition selects the documented upstream Apache-2.0 snapshot instead. Guidance may differ. Nature Skills is a community project. No journal affiliation or endorsement is implied.

## Host and included skills

| Component | Role and availability |
|---|---|
| [OpenAI Codex](https://github.com/openai/codex) | Hosts the coordinator and specialist agents. The 13 role definitions in this repository specify their work and review responsibilities. |
| Native `imagegen` | Produces the graphical abstract after manuscript approval. Requires host access. |
| `humanize-scientific-writing` | The [included editing skill](../skills/humanize-scientific-writing/README.md) adapts guidance from [Peter Yang’s no-ai-slop](https://github.com/petergyang/no-ai-slop). The pipeline requires a change audit and independent semantic review. The [MIT notice](../skills/humanize-scientific-writing/references/no-ai-slop-source/LICENSE), [Kobak and González-Márquez notice](../skills/humanize-scientific-writing/references/source/LICENSE_kobak_data.txt) and [Matsui notice](../skills/humanize-scientific-writing/references/source/LICENSE_matsui_data.txt) accompany the source material. |
| `ai-figure-design` | [Included design skill](../skills/ai-figure-design/README.md) inspired by [PaperBanana](https://github.com/dwzhu-pku/PaperBanana). Selected explicitly. Reference datasets and published artwork are excluded. |
| [Quest2Paper SVG](../skills/quest2paper-svg/SKILL.md) | Bundled instructions for reconstructing approved artwork, preserving source evidence and inspecting the output. |

## Earlier resources and related work

Earlier versions used [Scientific SVG Redraw by ShiweiWu-545](https://github.com/ShiweiWu-545/Scientific-Svg-Redraw). This edition excludes its files and installer. See [license notes](THIRD_PARTY_LICENSES.md).

The original development library included [SciFig](https://github.com/lilingm963/scifig-ai-scientific-figure-skill) and additional K-Dense and Nature skills, including hypothesis generation. They are outside the default selection in this edition. The original project presentation also discussed [AI Scientist](https://github.com/SakanaAI/AI-Scientist), [AI Scientist v2](https://github.com/SakanaAI/AI-Scientist-v2), [Lean](https://github.com/leanprover/lean4) and [vLLM](https://github.com/vllm-project/vllm). These are background references, not installation requirements.

## Python tools and artwork

[Package requirements](../requirements.txt) cover configuration (PyYAML), numerical and statistical work (NumPy, SciPy, pandas, scikit-learn, statsmodels, SymPy), plots and images (Matplotlib, Pillow), documents and vector rendering (ReportLab, svglib, pypdfium2, pypdf, python-docx). pytest runs the offline checks. Typesetting also requires a compatible TeX environment.

Figures 1–4 adapt the workflow illustrations from slides 5–8 of the original project presentation for Quest2Paper. They document the design at that time. The second figure mentions the earlier bundled library. This edition includes the three project skills above and excludes external skill collections. The project creator confirmed authorship of all four diagrams and their embedded illustrations. These figures are included under the [Apache 2.0 license](../LICENSE). See the [artwork inventory](THIRD_PARTY_LICENSES.md#original-artwork).
