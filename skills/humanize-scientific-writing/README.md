# Humanize Scientific Writing

Quest2Paper uses this skill after draft approval. The editor records why each change improves clarity and a separate reviewer checks scientific meaning. See [the editing procedure](SKILL.md), [catalogue checks](references/catalogue-workflow.md) and [evidence notes](references/evidence-guide.md).

Use Python 3.11 or later. In a separate project directory, use the full path to this folder as `SUPPORT_ROOT`. Keep input text, revisions, decisions and receipts outside the installation. Review the [synthetic original](examples/demo-original.md), [revision](examples/demo-revised.md) and [audit](examples/demo-audit.json) together.

Run `python -B -m unittest discover -s tests` from this directory to exercise the helpers without model calls. The 185 lexical entries and 32 patterns support contextual review. They cannot establish authorship.

## Attribution

The editorial adaptation credits [Peter Yang’s no-ai-slop](https://github.com/petergyang/no-ai-slop) under its [MIT license](references/no-ai-slop-source/LICENSE). The evidence archive includes the original [Kobak and González-Márquez](references/source/LICENSE_kobak_data.txt) and [Matsui](references/source/LICENSE_matsui_data.txt) data notices. See the [bibliography](references/source/references.bib) for study-level attribution.
