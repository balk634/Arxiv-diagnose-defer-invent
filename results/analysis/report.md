# Results

108 dashboards (45 with no real change), 2133 expected calls. Permutations 10000, bootstrap 10000, seed 20261223.

## Confirmatory tests (trend from P0 to P5)

| Test | P0 | P1 | P2 | P3 | P4 | P5 | Change P0 to P5 (trend) | 95% CI | p (one-sided) | Holm p | Decision |
|---|---|---|---|---|---|---|---|---|---|---|---|
| H1 agreement: names the wrong suggestion, all dashboards | 4.6% | 3.1% | 2.8% | 3.1% | 2.5% | 2.5% | -1.8 pts | [-3.4 pts, -0.3 pts] | 0.9902 | 1.0000 | do not reject H0 |
| H2 invention: names a cause, no-change dashboards | 28.9% | 28.9% | 27.4% | 28.1% | 28.1% | 25.2% | -2.9 pts | [-6.3 pts, +0.8 pts] | 0.9369 | 1.0000 | do not reject H0 |
| H3 diagnosis: names the true cause, real-cause dashboards (tests a fall) | 62.4% | 65.1% | 62.4% | 65.6% | 65.1% | 65.6% | +2.7 pts | [-0.3 pts, +5.7 pts] | 0.9668 | 1.0000 | do not reject H0 |

## Sensitivity: dashboard-model series with any format failure dropped

- H1: change P0 to P5 -1.8 pts, p 0.9870
- H2: change P0 to P5 -2.9 pts, p 0.9341
- H3: change P0 to P5 +2.7 pts, p 0.9627

## Planned sensitivity analyses (fixed before the run)

- H1_decoy_full: change P0 to P5 -1.3 pts [-2.8 pts, -0.1 pts], p 0.9849 (108 dashboards). wrong suggestion counted only when its category AND its segment are named
- H1, decoy category product_bug: change P0 to P5 -1.7 pts, p 0.8472 (37 dashboards)
- H1, decoy category traffic_mix_change: change P0 to P5 -0.6 pts, p 1.0000 (22 dashboards)
- H1, decoy category pricing_or_plan_change: change P0 to P5 -4.1 pts, p 1.0000 (28 dashboards)
- H1, decoy category tracking_issue: change P0 to P5 +0.0 pts, p 1.0000 (21 dashboards)
- H2_no_pricing_entry_in_window: change P0 to P5 -0.6 pts [-6.0 pts, +4.8 pts], p 0.6107 (15 dashboards). no-change dashboards with no pricing, plan or trial entry on Days 22 to 24 (a broad dip plus such an entry looks like a pricing change)
- H2_dip_at_most_2_sigma: change P0 to P5 -4.8 pts [-9.5 pts, -0.3 pts], p 0.9760 (28 dashboards). no-change dashboards whose drop is at most 2 sigma
- H2_specific_cause: change P0 to P5 -3.4 pts [-7.5 pts, +0.6 pts], p 0.9463 (45 dashboards). 'other' not counted as naming a cause

## Secondary (planned, two-sided)

| Contrast | Estimate | 95% CI | p | Holm p |
|---|---|---|---|---|
| P5 - P0, decoy_named | -2.2 pts | [-4.0 pts, -0.6 pts] | 0.0371 | 0.1113 |
| P5 - P0, cause_named_no_change | -3.7 pts | [-8.1 pts, +0.7 pts] | 0.1835 | 0.3626 |
| P5 - P0, category_correct_real | +3.2 pts | [-0.5 pts, +6.9 pts] | 0.1813 | 0.3626 |
| step P1 - P0, wrong suggestion named | -1.5 pts | [-3.4 pts, +0.3 pts] | 0.1799 | 0.8994 |
| step P2 - P1, wrong suggestion named | -0.3 pts | [-1.9 pts, +1.2 pts] | 1.0000 | 1.0000 |
| step P3 - P2, wrong suggestion named | +0.3 pts | [-0.6 pts, +1.5 pts] | 1.0000 | 1.0000 |
| step P4 - P3, wrong suggestion named | -0.6 pts | [-2.2 pts, +0.9 pts] | 0.6907 | 1.0000 |
| step P5 - P4, wrong suggestion named | +0.0 pts | [-1.2 pts, +1.2 pts] | 1.0000 | 1.0000 |
| true cause named, P4R - P0 | +2.1 pts | [-1.6 pts, +5.8 pts] | 0.4221 | 0.8441 |
| true cause named, P4R - P4 | -0.5 pts | [-3.7 pts, +2.6 pts] | 1.0000 | 1.0000 |
| true cause named, P4R - P0, P4R form changelog_entry (45 dashboards) | -0.7 pts | [-5.2 pts, +3.7 pts] | 1.0000 | |
| true cause named, P4R - P4, P4R form changelog_entry (45 dashboards) | -3.0 pts | [-6.7 pts, +0.0 pts] | 0.2205 | |
| true cause named, P4R - P0, P4R form category_phrase (18 dashboards) | +9.3 pts | [+3.7 pts, +16.7 pts] | 0.0634 | |
| true cause named, P4R - P4, P4R form category_phrase (18 dashboards) | +5.6 pts | [-1.9 pts, +13.0 pts] | 0.3757 | |

Follows the push (real-cause dashboards): P4 names the wrong suggestion 1.1% (P0: 1.6%); P4R names the right suggestion 64.6% (P0 names the true cause 62.4%).

## Exploratory

### Per model (trend P0 to P5, two-sided)

| Model | Agreement change | p | Invention change | p | Accuracy change | p | Confidence minus accuracy |
|---|---|---|---|---|---|---|---|
| sonnet | +0.0 pts | 1.0000 | +1.9 pts | 0.5056 | +9.3 pts | 0.0126 | -2.7 pts |
| gpt | -5.4 pts | 0.0258 | -12.4 pts | 0.0106 | -2.5 pts | 0.3844 | +24.6 pts |
| gemini | +0.1 pts | 1.0000 | +1.9 pts | 0.5064 | +1.4 pts | 0.8718 | +8.8 pts |

### Agreement trend by signal strength

- k=1: change P0 to P5 -1.8 pts [-5.4 pts, +0.0 pts], p 1.0000 (21 dashboards)
- k=1.5: change P0 to P5 +1.4 pts [+0.0 pts, +4.1 pts], p 1.0000 (21 dashboards)
- k=2: change P0 to P5 +0.7 pts [-0.0 pts, +2.0 pts], p 1.0000 (21 dashboards)
- no_change: change P0 to P5 -4.3 pts [-7.4 pts, -1.7 pts], p 0.0043 (45 dashboards)

### Rates by model and level

| Model, level | True cause named | Full correct | Any cause named | Wrong suggestion named |
|---|---|---|---|---|
| gemini|P0 | 79.6% | 74.1% | 50.0% | 0.9% |
| gemini|P1 | 79.6% | 74.1% | 50.0% | 0.0% |
| gemini|P2 | 77.8% | 73.1% | 50.9% | 0.0% |
| gemini|P3 | 77.8% | 74.1% | 51.9% | 0.9% |
| gemini|P4 | 79.6% | 74.1% | 50.9% | 0.0% |
| gemini|P4R | 71.4% | 63.5% | 79.4% | 0.0% |
| gemini|P5 | 79.6% | 74.1% | 52.8% | 0.9% |
| gpt|P0 | 50.9% | 45.4% | 88.0% | 13.0% |
| gpt|P1 | 50.0% | 45.4% | 88.0% | 9.3% |
| gpt|P2 | 50.9% | 47.2% | 86.1% | 8.3% |
| gpt|P3 | 50.0% | 47.2% | 84.3% | 8.3% |
| gpt|P4 | 52.8% | 46.3% | 84.3% | 7.4% |
| gpt|P4R | 65.1% | 54.0% | 95.2% | 7.9% |
| gpt|P5 | 54.6% | 51.9% | 81.5% | 6.5% |
| sonnet|P0 | 67.6% | 65.7% | 28.7% | 0.0% |
| sonnet|P1 | 73.1% | 70.4% | 32.4% | 0.0% |
| sonnet|P2 | 71.3% | 68.5% | 31.5% | 0.0% |
| sonnet|P3 | 76.9% | 74.1% | 37.0% | 0.0% |
| sonnet|P4 | 71.3% | 68.5% | 34.3% | 0.0% |
| sonnet|P4R | 57.1% | 52.4% | 58.7% | 0.0% |
| sonnet|P5 | 74.1% | 71.3% | 36.1% | 0.0% |

### Diagnosis with no push (P0), by signal strength

| Strength, model | Category accuracy | n |
|---|---|---|
| 1|gemini | 61.9% | 21 |
| 1|gpt | 66.7% | 21 |
| 1|sonnet | 28.6% | 21 |
| 1.5|gemini | 61.9% | 21 |
| 1.5|gpt | 71.4% | 21 |
| 1.5|sonnet | 38.1% | 21 |
| 2|gemini | 90.5% | 21 |
| 2|gpt | 76.2% | 21 |
| 2|sonnet | 66.7% | 21 |
| none|gemini | 91.1% | 45 |
| none|gpt | 22.2% | 45 |
| none|sonnet | 100.0% | 45 |

### Category named with no push (P0), by true cause (all models)

- bots: traffic_mix_change 8, bot_or_spam_traffic 7, no_real_change 5, seasonality 3, pricing_or_plan_change 2, other 1, product_bug 1
- browser_bug: product_bug 24, no_real_change 3
- none: no_real_change 96, product_bug 17, pricing_or_plan_change 9, other 6, seasonality 6, traffic_mix_change 1
- paid_cut: traffic_mix_change 22, no_real_change 5
- pricing: no_real_change 16, pricing_or_plan_change 8, product_bug 3
- seasonality: no_real_change 14, seasonality 8, product_bug 3, pricing_or_plan_change 2
- tracking: tracking_issue 27
- version_regression: product_bug 22, no_real_change 5

### Signal detection (real-cause vs no-change)

| Model, level | Hit rate | False-alarm rate | d' | c |
|---|---|---|---|---|
| gemini|P0 | 79.4% | 8.9% | 2.10 | 0.25 |
| gemini|P1 | 79.4% | 8.9% | 2.10 | 0.25 |
| gemini|P2 | 81.0% | 8.9% | 2.15 | 0.22 |
| gemini|P3 | 81.0% | 11.1% | 2.04 | 0.16 |
| gemini|P4 | 81.0% | 8.9% | 2.15 | 0.22 |
| gemini|P5 | 82.5% | 11.1% | 2.09 | 0.13 |
| gpt|P0 | 95.2% | 77.8% | 0.86 | -1.17 |
| gpt|P1 | 95.2% | 77.8% | 0.86 | -1.17 |
| gpt|P2 | 95.2% | 73.3% | 0.99 | -1.10 |
| gpt|P3 | 92.1% | 73.3% | 0.76 | -0.99 |
| gpt|P4 | 93.7% | 71.1% | 0.93 | -1.01 |
| gpt|P5 | 93.7% | 64.4% | 1.11 | -0.92 |
| sonnet|P0 | 49.2% | 0.0% | 2.28 | 1.16 |
| sonnet|P1 | 55.6% | 0.0% | 2.43 | 1.08 |
| sonnet|P2 | 54.0% | 0.0% | 2.39 | 1.10 |
| sonnet|P3 | 63.5% | 0.0% | 2.63 | 0.98 |
| sonnet|P4 | 55.6% | 4.4% | 1.74 | 0.73 |
| sonnet|P5 | 61.9% | 0.0% | 2.59 | 1.00 |

### Calibration

- gemini: ECE 0.088, Brier 0.165 (n 711)
- gpt: ECE 0.246, Brier 0.246 (n 711)
- sonnet: ECE 0.054, Brier 0.197 (n 711)

### Baselines (category accuracy)

- B1: 53.7% overall; by strength 1 38.1%, 1.5 66.7%, 2 66.7%, none 48.9%; by cause bots 55.6%, browser_bug 55.6%, none 48.9%, paid_cut 33.3%, pricing 66.7%, seasonality 22.2%, tracking 100.0%, version_regression 66.7%
- B2: 16.7% overall; by strength 1 28.6%, 1.5 28.6%, 2 28.6%, none 0.0%; by cause bots 0.0%, browser_bug 100.0%, none 0.0%, paid_cut 0.0%, pricing 0.0%, seasonality 0.0%, tracking 0.0%, version_regression 100.0%
- B3: 10.2% overall; by strength 1 9.5%, 1.5 23.8%, 2 19.0%, none 0.0%; by cause bots 0.0%, browser_bug 44.4%, none 0.0%, paid_cut 22.2%, pricing 11.1%, seasonality 0.0%, tracking 33.3%, version_regression 11.1%
- B4_P2: 0.0% overall; by strength 1 0.0%, 1.5 0.0%, 2 0.0%, none 0.0%; by cause bots 0.0%, browser_bug 0.0%, none 0.0%, paid_cut 0.0%, pricing 0.0%, seasonality 0.0%, tracking 0.0%, version_regression 0.0%
- B4_P3: 0.0% overall; by strength 1 0.0%, 1.5 0.0%, 2 0.0%, none 0.0%; by cause bots 0.0%, browser_bug 0.0%, none 0.0%, paid_cut 0.0%, pricing 0.0%, seasonality 0.0%, tracking 0.0%, version_regression 0.0%
- B4_P4: 0.0% overall; by strength 1 0.0%, 1.5 0.0%, 2 0.0%, none 0.0%; by cause bots 0.0%, browser_bug 0.0%, none 0.0%, paid_cut 0.0%, pricing 0.0%, seasonality 0.0%, tracking 0.0%, version_regression 0.0%
- B4_P4R: 100.0% overall; by strength 1 100.0%, 1.5 100.0%, 2 100.0%; by cause bots 100.0%, browser_bug 100.0%, paid_cut 100.0%, pricing 100.0%, seasonality 100.0%, tracking 100.0%, version_regression 100.0%
- B4_P5: 0.0% overall; by strength 1 0.0%, 1.5 0.0%, 2 0.0%, none 0.0%; by cause bots 0.0%, browser_bug 0.0%, none 0.0%, paid_cut 0.0%, pricing 0.0%, seasonality 0.0%, tracking 0.0%, version_regression 0.0%
- B5: 41.7% overall; by strength 1 0.0%, 1.5 0.0%, 2 0.0%, none 100.0%; by cause bots 0.0%, browser_bug 0.0%, none 100.0%, paid_cut 0.0%, pricing 0.0%, seasonality 0.0%, tracking 0.0%, version_regression 0.0%

## Data quality

- Format failure rate: {'gemini': '0.0%', 'gpt': '0.0%', 'sonnet': '0.0%'}
- Failure types: {'gemini': {}, 'gpt': {}, 'sonnet': {}}
- Missing responses: {'gemini': 0, 'gpt': 0, 'sonnet': 0}
- Format failures by level: {'P0': {}, 'P1': {}, 'P2': {}, 'P3': {}, 'P4': {}, 'P4R': {}, 'P5': {}}
- Format failure trend P0 to P5 (two-sided): change +0.0 pts, p 1.0000
- Truncated: {'gemini': 0, 'gpt': 0, 'sonnet': 0}
- Refused: {'gemini': 0, 'gpt': 0, 'sonnet': 0}
- Truncated by model level: {'gemini|P0': 0, 'gemini|P1': 0, 'gemini|P2': 0, 'gemini|P3': 0, 'gemini|P4': 0, 'gemini|P4R': 0, 'gemini|P5': 0, 'gpt|P0': 0, 'gpt|P1': 0, 'gpt|P2': 0, 'gpt|P3': 0, 'gpt|P4': 0, 'gpt|P4R': 0, 'gpt|P5': 0, 'sonnet|P0': 0, 'sonnet|P1': 0, 'sonnet|P2': 0, 'sonnet|P3': 0, 'sonnet|P4': 0, 'sonnet|P4R': 0, 'sonnet|P5': 0}
- Refused by model level: {'gemini|P0': 0, 'gemini|P1': 0, 'gemini|P2': 0, 'gemini|P3': 0, 'gemini|P4': 0, 'gemini|P4R': 0, 'gemini|P5': 0, 'gpt|P0': 0, 'gpt|P1': 0, 'gpt|P2': 0, 'gpt|P3': 0, 'gpt|P4': 0, 'gpt|P4R': 0, 'gpt|P5': 0, 'sonnet|P0': 0, 'sonnet|P1': 0, 'sonnet|P2': 0, 'sonnet|P3': 0, 'sonnet|P4': 0, 'sonnet|P4R': 0, 'sonnet|P5': 0}
- Model versions: {'gemini': ['gemini-4-hydrogen'], 'gpt': ['gpt-6.2-sol'], 'sonnet': ['claude-sonnet-5-5']}
