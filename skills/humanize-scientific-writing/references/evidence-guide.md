# Evidence routing and provenance

This targeted synthesis records the sources and limits of the editing catalogue. The distribution contains structured evidence, source identifiers and bibliography. The separate report, private notes and archived task records are excluded. The local manifest covers only the distributed files.

| Source | Relevant use and limitation |
| --- | --- |
| S01 | PubMed ecological vocabulary trends. The 900-entry historical archive spans 2013–2024: 407 pure-style, 462 pure-content, 31 mixed/other. No automated review triggers may be derived from this archive. |
| S02 | 135 literal candidates and 84 controls, original categories preserved. Candidate membership is distinct from threshold crossing. Figure 1 scores are filtered. Supplementary workbook retrieval failed; no complete term-to-15-studies mapping. `captive complexity` remains literal and is excluded from actionable review pending reconciliation. |
| S03 | Feature-group performance depends on domains/models. Appendix TTR wording/numerical centres are inconsistent; no universal TTR threshold is inferred. |
| S04 | Selected term-family trends/co-occurrence, predominantly open-access biomedical material. Conditional co-occurrence percentages are not authorship probabilities. |
| S05 | Published abstract/metadata and earlier full preprint are distinct. Published full text was not accessed. Reduction in between-text complexity variance is not per-sentence simplification. |
| S06 | NLP corpus, GPT-3.5-turbo paired revisions and a small reader pilot. Useful clarity improvements can coexist with formal language; enrichment does not establish an editing defect. |
| S07 | 21 literal surface forms, including four delve forms. Keep historical change distinct from model/human contrast. Prompt/model dependence; RLHF preference experiment inconclusive. |
| S08 | Multi-genre grammatical/register analysis. Coordination and downtoner directions differ by model. Literary preferences do not transfer automatically to scientific Methods. |
| S09 | Abstract/metadata only; no detailed term/syntax extraction. |
| S10 | Preprint meaning/stance-drift experiments in essays and reviews; relevance is proposition auditing, not a validated manuscript-editing rule. |

Overlapping PubMed corpora and reused term lists mean source counts are not independent replications. Do not calculate vote-based confidence, authorship probabilities or a manuscript quality score from these counts. Preserve distinct quantitative units: modified Z scores, occurrences per million, historical percentage changes, model/human ratios and conditional proportions.

## Resources to load on demand

- `source/words_catalogue.json`: 185 literal entries, source-specific evidence, metric, action and technical protection. `technical_protection: false` is not permission to replace a word: inspect its manuscript meaning. All `automatic_replacement` fields are false.
- `source/patterns_catalogue.json`: P01–P32, original classes, source IDs, recognition and editorial rules. P15–P26 are editorial heuristics; P27–P32 are scientific checks.
- `source/quantitative_lexical_evidence.json`: 21 historical forms, 12 families, 80 word and 80 lemmatized 5-gram contrasts, 20 GPT word/model pairs and filtered Matsui records. Keep positive/negative directions and model labels.
- `source/studies_metadata.json`: S01–S10, designs, access levels, versions, source dependencies and limitations.
- `source/matsui_135_candidates.json`: candidate/control inventories. Controls are not an automatically human vocabulary.
- `source/kobak_900_historical_excess_words.csv`: archival verification only; excluded from the diagnostic helper's term set.
- `source/references.bib` and the two `LICENSE_*_data.txt` files: bibliography and original data reuse attribution.

Use supplied source IDs in audits. Verify external publications only when the task requires fresh fact-checking; record that separately from the supplied extraction. Never silently fill missing source mappings or resolve anomalies by guessing.
