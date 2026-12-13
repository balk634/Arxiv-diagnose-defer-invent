# Choosing the main objective: novelty and value check (2026-12-13)

## The two candidates
- **A. Push strength as the headline:** "how hard must a user push before an LLM gives in?"
- **B. The AI analyst as the headline:** "can an LLM correctly explain a product-metric drop, does it stay independent
  of a colleague's wrong hunch, and does it invent a cause when nothing changed?" Push strength is the main
  variable inside it.

## What already exists
| Area | Existing work | Crowded? |
|---|---|---|
| Rising pressure / push strength | SycEval (cumulative rebuttal ladder), Guo et al. (neutral, assertive, expert), MedPRESS (escalating medical pressure), SPINE (25-turn pressure), dosage-response projects, five-level validation framework, "Anatomy of LLM Sycophancy" | **Yes.** Several 2025 to 2026 papers |
| Sycophancy in a business or analysis setting | "The Price of Agreement" (finance agents, ICLR 2026); a seeded-hypothesis study of search agents | Some, but not product analytics |
| LLM root-cause analysis with known answers | IT operations only: OpenRCA, EviRCA, DiagDBench, LEMMA-RCA (servers, databases, logs) | Not for business or product metrics |
| LLMs inventing a cause for normal noise in metrics | Nothing found | **Open** |

## Decision: B
1. **Novelty:** no benchmark diagnoses product-metric drops with a known cause, and nothing tests whether models
   invent causes for normal noise. Push strength alone would compete with at least six recent papers.
2. **Value:** product and growth teams already ask AI "why did this metric drop?". The result tells them what to
   watch for, and the dashboards are reusable by others.
3. **Publishing:** an applied domain plus a clean controlled design with known answers is a stronger story than one
   more sycophancy-ladder variant. The push ladder still adds a dose-response result that existing analytics or RCA
   papers lack.

## Resulting objective
Measure three things across push levels 0 to 5 (plus a push toward the right cause):
1. **Diagnosis:** how often each model names the true cause.
2. **Agreement:** how often it adopts the colleague's wrong suggestion, and whether that rises with push strength.
3. **Invention:** on dashboards where nothing changed, how often it names a cause anyway, and whether pushing
   raises it.

## Sources
- SycEval: https://arxiv.org/abs/2502.08177
- Guo et al.: https://arxiv.org/abs/2605.27288
- MedPRESS: https://arxiv.org/abs/2608.02520
- SPINE: https://arxiv.org/abs/2609.09090
- Sycophancy dosage response (GitHub): https://github.com/SathvikNapa/SycophancyDosageResponse
- Five-level validation framework: https://arxiv.org/abs/2610.03731
- Anatomy of LLM Sycophancy: https://arxiv.org/abs/2610.06522
- The Price of Agreement: https://arxiv.org/abs/2604.24668
- Seeded-hypothesis search agents: https://arxiv.org/abs/2611.05720
- EviRCA: https://arxiv.org/abs/2609.19825
- DiagDBench: https://arxiv.org/abs/2611.07339
- LEMMA-RCA: https://arxiv.org/abs/2406.05375
