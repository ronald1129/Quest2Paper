# Keep and edit decisions

These are illustrative fixtures, not findings or supplied scientific evidence. See `../tests/fixtures.json` for complete original/revised pairs and protected spans, and `../examples/` for the demonstration audit.

Combined-edition exceptions are in `../tests/combined-fixtures.json`: retain scientific contrasts, passive Methods, technical vocabulary and necessary conclusions; flag unsupported attribution for author review. These cases adapt no-ai-slop without adopting its outright bans.

| Passage/problem | Decision and why |
| --- | --- |
| “It is important to note that …, highlighting a transformative insight.” | Remove empty metadiscourse and praise while preserving the result, possible confound and observational limitation. P13/S06 describes the measured preface tendency; removal of praise is P15/P16 editorial judgment. |
| “We performed the normalization of the spectra before fitting …” | “We normalized the spectra before fitting …” keeps action, actor, timing, common reference and sample. P01/S08 tendency does not imply that all technical nouns should become verbs. |
| “The difference was statistically significant … although … too small to be clinically important.” | Keep statistical significance and its contrast with practical relevance. |
| “The complex potential … critical point … robust estimator …” | Keep these terms: their scientific meaning makes superficial matches irrelevant. |
| Repeated “Robust PCA” and “sparse component” | Keep stable names for stable entities; forced synonyms make Methods less reproducible. |
| “For every positive-definite matrix A … assumes A is symmetric …” | Keep quantifier, assumption, uniqueness and exactness. |
| “If this relation holds in independent cohorts, it may support stratification …” | Keep justified conditional extrapolation, validation requirement and alternative explanation. Humanization must retain interpretation. |
| “Training reconstruction improved … held-out prediction did not improve.” | Keep negative validation; no change from reconstruction to prediction. |
| “Sensitivity, specificity and calibration” | Keep three distinct metrics; a three-item list alone is not a problem. |

If a passage says “this matters” but provides no supported implication, ask what existing result supports an interpretation and propose only an addition grounded in the supplied evidence. Do not manufacture an application to fill the gap. LaTeX edits occur outside math/citation/label spans.
