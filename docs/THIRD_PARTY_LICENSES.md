# Scope of the Apache 2.0 license

The [license](../LICENSE) covers original Quest2Paper code, skill instructions, examples and documentation. Preserve [NOTICE](../NOTICE) and the following notices with redistributed copies. The project license grants no rights to third-party services, project inputs or third-party artwork.

## Included materials

| Material | Terms and credit |
|---|---|
| Adapted editorial guidance and retained source | [MIT notice for no-ai-slop](../skills/humanize-scientific-writing/references/no-ai-slop-source/LICENSE) |
| Vocabulary data and derived editorial checks | [Kobak and González-Márquez MIT notice](../skills/humanize-scientific-writing/references/source/LICENSE_kobak_data.txt) and [Matsui MIT notice](../skills/humanize-scientific-writing/references/source/LICENSE_matsui_data.txt) |

## Original artwork

The project creator confirmed on 13 December 2026 that they created the four ResearchOS diagrams and all embedded artwork. The adapted Quest2Paper figures are included under [Apache 2.0](../LICENSE). Each embedded PNG matched its source in the reviewed ResearchOS presentation byte for byte.

| Quest2Paper illustration | Source slide | Embedded PNGs |
|---|---:|---:|
| [Workflow](figures/workflow.svg) | 5 | 10 |
| [Investigation](figures/investigation.svg) | 6 | 13 |
| [Editing](figures/editing.svg) | 7 | 6 |
| [Graphical abstract](figures/graphical-abstract.svg) | 8 | 10 |

This statement covers the four included SVG files. It does not extend to the entire slide deck, external reference libraries or future research outputs.

## Installed separately

- The [source map](CREDITS.md) lists the selected skills. Setup asks before fetching [K-Dense](https://github.com/K-Dense-AI/scientific-agent-skills/blob/49c6e97775eaa18ba791bebe23162a70ae601c18/LICENSE.md) (MIT) or [Nature Skills](https://github.com/Yuan1z0825/nature-skills/blob/fac88c419fa0ad642014609e3084f52629cfee52/LICENSE) (Apache 2.0). Preserve component notices and inspect any additional resources separately.
- The [Python dependencies](../requirements.txt) are installed separately. The preview renderer uses [pypdfium2](https://github.com/pypdfium2-team/pypdfium2#licensing) with PDFium. Check the installed wheel’s LICENSES and BUILD_LICENSES for PDFium and additional components before packaging binaries. [svglib](https://pypi.org/project/svglib/1.5.1/) is LGPLv3. No wheels, fonts or Python environment ship in the source archive.
- Codex, image generation, TeX, models and reference collections have separate terms. Verify data permissions before any use.

## Removed dependencies

PyMuPDF is absent from the runtime and installation requirements. No redistribution license was verified for [Scientific SVG Redraw at the earlier revision](https://github.com/ShiweiWu-545/Scientific-Svg-Redraw/tree/ae2a9e8b582deada4206fab254810be1070bad1d). Quest2Paper ships its own [SVG instructions](../skills/quest2paper-svg/SKILL.md) and never downloads the previous skill. Rebuild visual packets created with the earlier dependency and repeat their review.
