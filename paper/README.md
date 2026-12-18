# Paper

- `main.pdf`: the paper.
- `main.tex`: the LaTeX source. Every number, table and figure comes from `generated/` and `figures/`, which
  `src/paper_assets.py` builds from the locked analysis output. The few fixed design facts typed into the text
  (word counts in Table 1, the practice-dashboard audit figures) were checked against the study files.
  Sections and tables marked post hoc come from `src/posthoc.py` (`results/posthoc/posthoc.json`).
- `refs.bib` and `main.bbl`: references. Every arXiv entry was checked against the arXiv API
  (`research/citations_arxiv.json`).

Rebuild: run `python src/paper_assets.py`, then compile `main.tex` with pdfLaTeX and BibTeX.
