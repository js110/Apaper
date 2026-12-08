# Apaper manuscripts

## Pervasive and Mobile Computing manuscript

**Privacy-Preserving Report-Bound Spatiotemporal Verification for Vehicular Crowdsensing**

- [Latest English manuscript with updated Figures 1–3 (PDF)](paper_a/pmc_english_submission/readability/imagegen_figures/PMC_manuscript_imagegen_figures.pdf)
- [Complete Elsevier LaTeX source (ZIP)](paper_a/pmc_english_submission/readability/imagegen_figures/PMC_LaTeX_imagegen_figures.zip)
- [Chinese manuscript (Word)](chinese_draft/报告绑定时空验证_PMC中文投稿版.docx)
- [Highlights](paper_a/pmc_english_submission/PMC_Highlights.docx) and [reproducibility materials](paper_a/pmc_english_submission/PMC_supplementary_code_and_results.zip)

Extract the LaTeX source archive and run `latexmk -pdf -interaction=nonstopmode -halt-on-error manuscript.tex`.

## Journal of Network and Computer Applications manuscript

Main manuscript: [paper_a/venue_jnca/manuscript.tex](paper_a/venue_jnca/manuscript.tex). The final Chinese-revised science and English translation are preserved, with JNCA bibliography additions and minimal table formatting changes.

Standalone source code and experiments: https://github.com/js110/ZCRSC-PAPER

The JNCA directory contains the English LaTeX chapters, eight figures, bibliography, Highlights, cover letter and CI build. The complete earlier JISA and Cybersecurity material, analysis assets and duplicated experiments remain in [archive/pre-jnca-20261018](https://github.com/js110/Apaper/tree/archive/pre-jnca-20261018), and are recoverable through Git history.

Build: `cd paper_a/venue_jnca && latexmk -pdf -interaction=nonstopmode -halt-on-error manuscript.tex`. Requires standard TeX Live with elsarticle.cls, elsarticle-harv.bst and mathematics/graphics packages. CI produces manuscript.pdf and a submission source ZIP. Compiling the source ZIP requires the standard Elsevier elsarticle TeX Live package.

Before actual submission, independently confirm the corresponding author's email, funder grant identifiers (including ambiguous characters in D2O25O185), author approval and required publication declarations.

Figures 1–3 use vector PDF artwork with companion SVG files. Image-model redraws, exact-label corrections and reproducible tracing instructions are documented in [figure_sources/README.md](paper_a/venue_jnca/figure_sources/README.md). The submission source archive includes all three required figure PDFs.
