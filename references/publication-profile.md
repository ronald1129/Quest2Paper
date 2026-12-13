For new projects, [manuscript structure and delivery](manuscript-and-release.md) governs outline selection, graphical abstract routing and final packaging. Historical runs retain their recorded requirements.

# V2-Compatible Nature-Style Default

Retain `paper-style-prompt.txt` as typography sources. Demo science, four-page illustration and historical reviews are not new-project evidence/quotas. Verified venue rules/user preferences override defaults; unknown rules cannot establish compliance.

## Inherited settings

- Approximately 15-page US Letter planning target (612×792 pt), two columns; approximately 49 pt side margins, 514 pt content, 247 pt columns, 20 pt gutter.
- Latin Modern Roman text/mathematics, 10 pt body/approximately 12 pt leading; AMS equations/theorem/proof environments.
- Latin Modern Sans title approximately 20 pt/23–24 pt leading, author line 12 pt, affiliations 8 pt; verified identities only.
- Abstract panel `#F7F7F8`, rule `#D2D2D8`, padding 7–8 pt, abstract approximately 8 pt/9.5–10 pt leading.
- Sans section/subsection approximately 10/9 pt and captions 8 pt. Body black, title `#1E1E23`, metadata `#505058`; working pink links/citations `#CD005C`.
- Figures: Arial, Liberation Sans/DejaVu Sans fallback; final-size general text 8.2 pt, necessary titles 8.7 pt regular, ticks 7.2 pt, legends 7 pt, uppercase bold panel letters 10 pt. Data lines 1.3 pt; axes/ticks .65 pt. White background and stable semantic palette.
- Main/supplement remain separate editable sources/PDFs. Supplement holds necessary proofs, methods, analyses, tables, figures and availability with consistent references.
- Mandatory contract-1 graphical abstract is separate from Figure 1, captionless/unnumbered in the abstract box, generated after approved draft and independently accepted final_humanization and reconstructed as editable vector output.

Contract-1 full new runs require six main/five supplementary figures, separate main/supplement, and a mandatory native graphical abstract with genuine editable redraw. Preserve paper-style-prompt.txt and the source bundle unchanged. The inventory is enforced; no amendment CLI is implemented. Report conflicting requested/venue changes honestly; never pad pages/figures, invent evidence or shrink fonts. Reference counts follow verified claim support. Inspect all rendered pages and final-size figures; independent scientific/semantic review remains mandatory.

## Fresh theoretical document reproduction

A pure theoretical manuscript requires a clean source/build reproduction even when numerical analysis and solver qualification do not apply. Include the actual TeX build script and proof-source verification in `reproducibility_code`, with source/dependency hashes, compiler/environment, command/log and newly generated output inventory. The current document gate requires regenerated manuscript/supplement PDFs to exactly match the accepted PDF SHA-256 hashes, with the actual accepted TeX/BibTeX/supplement sources declared and hashed. SOURCE_DATE_EPOCH and FORCE_SOURCE_DATE controls are supported. PDF normalization is permitted only through an independently approved build script applied consistently to both accepted and regenerated PDFs so the exact byte check still passes. A structural or JSON comparator alternative for PDFs is not implemented; never use an old PDF as a substitute for a fresh build. Computational projects additionally declare contract.analysis_reproduction_outputs with actual path/hash records and successful fresh comparisons.

Fresh compilation validates source/build consistency, references and rendered artifacts. It does not establish the mathematical truth of the proofs; independent proof review remains essential. The theoretical route must not create a numerical stage or simulated dataset merely to satisfy the reproduction field.
