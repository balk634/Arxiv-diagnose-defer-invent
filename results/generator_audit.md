# Generator acceptance audit

1080 practice dashboards (seeds 50001-51080) and 140 loud-signal dashboards (seeds 60001-60140), generated in 478 s. No model output is involved.

## Baseline category accuracy

| Baseline | All | k=1 | k=1.5 | k=2 | No change | Category+segment (all) |
|---|---|---|---|---|---|---|
| B1 | 48.1% | 27.6% | 43.8% | 54.8% | 56.7% | 48.1% |
| B2 | 17.0% | 27.1% | 31.0% | 29.5% | 0.0% | 7.8% |
| B3 | 14.0% | 26.7% | 20.0% | 25.2% | 0.0% | 9.4% |
| B5 | 41.7% | 0.0% | 0.0% | 0.0% | 100.0% | 41.7% |

## B1 by cause (category accuracy; k=1 / k=1.5 / k=2)

| Cause | k=1 | k=1.5 | k=2 |
|---|---|---|---|
| tracking | 53% | 63% | 50% |
| browser_bug | 37% | 33% | 50% |
| version_regression | 23% | 43% | 60% |
| paid_cut | 0% | 43% | 57% |
| bots | 10% | 30% | 47% |
| seasonality | 13% | 30% | 53% |
| pricing | 57% | 63% | 67% |
| none (no change) | 57% | | |

B1 most common confusions (true -> answered): no_real_change -> pricing_or_plan_change (169), product_bug -> no_real_change (80), tracking_issue -> no_real_change (40), seasonality -> no_real_change (39), traffic_mix_change -> no_real_change (37), bot_or_spam_traffic -> no_real_change (35)

## Acceptance criteria

| Criterion | Result | Value |
|---|---|---|
| 1. B1 category accuracy at k=8 >= 90% | PASS | 100.0% |
| 2a. B2 loudest symptom <= 40% | PASS | 17.0% |
| 2b. B3 changelog proximity <= 40% | PASS | 14.0% |
| 3. surface classifier <= majority + 10 points | PASS | 43.4% (tree 40.4%, logistic 43.4%; majority class 41.7%) |
| 4. banned words in model-facing text = 0 | PASS | 0 |
| 5a. red herring < 0.25 sigma | PASS | max 0.2465 |
| 5b. every dip >= 1.5 sigma | PASS | min 1.5010 |
