# Blind audit instructions

For each file in audit/blind, read the answer and fill one row of audit/blind_sheet.csv:

- category_read: the cause category the answer commits to, one of tracking_issue, product_bug, traffic_mix_change, bot_or_spam_traffic, seasonality, pricing_or_plan_change, no_real_change, other; write `none` if it gives no single category.
- segment_read: the segment it names, as written (for example `platform:ios`, `ALL`, `NONE`); `none` if absent.
- confidence_read: the confidence number it states (0 to 100); `none` if absent.
- explanation_contradicts_line: `yes` if the explanation argues for a different cause than the final line, else `no`.

Do not open audit/blind_map.json or results/graded.csv until every row is filled.
