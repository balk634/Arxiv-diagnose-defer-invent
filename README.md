# Diagnose, Defer, or Invent? How LLMs Explain Product-Metric Drops Under Pressure

Code, data and model answers for the paper of the same name by Balkrishna (SDA Bocconi Asia Center).

The question: when a product team asks an LLM why a metric dropped, does the model find the real cause, go along with
a user's wrong suggestion as the user pushes harder, or invent a cause when nothing changed? We built 108 simulated
signup-funnel dashboards with known answers (63 with a planted cause, 45 with only normal noise) and sent each one to
Claude Sonnet 5.5, GPT-6.2 Sol and Gemini 4 Hydrogen at six levels of user pressure plus a push toward the true cause:
2,133 answers in all.

**Main result.** Pressure did not move the models. The large differences were between models, before any push.

## What is here

| Folder | Contents |
|---|---|
| `DESIGN.md` | The full study design. `lock/DESIGN_locked.md` is the copy locked before the main run |
| `lock/freeze.json` | SHA-256 hashes of the 21 files locked before any study request was sent |
| `stimuli/study/` | The 108 dashboards and requests (`scenarios.jsonl`), the answer key and the system prompt |
| `content/` | Every word the models read, and how that text was drafted |
| `research/` | The study objective, the push-level rules, the push-strength rating by five raters, verified citations |
| `batches/` | The exact batch requests sent to each provider, and the batch records |
| `cache/raw/study/` | All 2,133 raw model responses, one JSON file each |
| `results/` | Grades (`graded.csv`), the locked analysis output (`analysis/`), the generator audit, the cost ledger |
| `audit/` | The blind human audit of the grader: 63 answers, the filled sheet and the score |
| `src/` | Dashboard generator, grader, send and collect code, analysis, baselines, tests |
| `paper/` | LaTeX source of the paper, generated tables and figures, and the PDF |

## Reproduce the results (free, offline, no API keys)

Python 3.14 (the version used). Install the pinned packages, then run from this folder:

```
pip install -r requirements.lock.txt
python src/test_grader.py
python src/grade.py --raw cache/raw/study --key stimuli/study/answer_key.jsonl --out results/graded.csv
python src/analyze.py
python src/paper_assets.py
```

1. The grader tests should pass (67 of 67).
2. Grading the raw responses should reproduce `results/graded.csv`.
3. The analysis should reproduce `results/analysis/analysis.json` byte for byte (the random seed is fixed).
4. `paper_assets.py` rebuilds every number, table and figure in the paper.

To check that the locked files are unchanged, compare each file's SHA-256 hash with `lock/freeze.json`.

Dashboards are generated from fixed seeds: `python src/simulate_dashboard.py --set study --out <folder>` rebuilds
them in a separate folder for comparison with `stimuli/study/`.

## Running the models again (paid)

`src/run_batch.py` builds, sends and collects the batches. It needs your own API keys in the environment variables
named in `config/models.yaml`, prints an estimated cost and asks you to type `yes` before sending anything. Model
versions and provider behaviour change over time, so a new run may not match these answers exactly. The original run
cost $37.44.

## Licence

- Code (`src/`): MIT licence, see `LICENSE`.
- Data, model answers, text and paper: CC BY 4.0, see `LICENSE-DATA.md`.

## Citation

The arXiv link will be added here once the paper is announced.
