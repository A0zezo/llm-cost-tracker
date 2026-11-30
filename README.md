# llm-cost-tracker

Token and cost accounting for LLM calls: per model, per day, per feature tag, with daily budget
alerts and a JSONL ledger you can reload.

```
python demo.py
python -m pytest -q      # 8 passed in 0.01s
```

Prices are a table you supply, in dollars per million tokens. The defaults in `tracker.py` are
placeholders labelled as such: put your provider's current numbers in, because hard-coded prices
are stale the moment a vendor changes them.

## Real output (`python demo.py`)

```
model          calls        in       out    cost $
model-large        6     23119      4179    0.6602
model-medium      15     52742      8088    0.2795
model-small       33    100134     21818    0.0281
TOTAL             54    175995     34085    0.9679

day          calls    tokens    cost $
2026-11-25      18     68414    0.3012
2026-11-26      18     71857    0.2734
2026-11-27      18     69809    0.3933

budget alerts (daily budget $0.30)
  2026-11-25  crossed 50% of budget: spent $0.18
  2026-11-25  crossed 80% of budget: spent $0.30
  2026-11-25  crossed 100% of budget: spent $0.30
  2026-11-26  crossed 50% of budget: spent $0.16
  2026-11-26  crossed 80% of budget: spent $0.27
  2026-11-27  crossed 50% of budget: spent $0.15
  2026-11-27  crossed 80% of budget: spent $0.24
  2026-11-27  crossed 100% of budget: spent $0.38

by feature tag
  rag        calls= 19  cost=$0.5537  avg=$0.0291
  chat       calls= 23  cost=$0.2733  avg=$0.0119
  batch      calls= 12  cost=$0.1408  avg=$0.0117

ledger round trip: 54 calls, total $0.9679 (matches: True)
```

The alert lines are the point: a daily budget of $0.30 with thresholds at 50/80/100% fires once
per level per day, not once per call, so an alert means "we crossed a line today" rather than
noise on every request. Nov 27 crossed 100% at $0.38, which is the day to look at.

## API

`CostTracker(prices, daily_budget, alert_at)`, `.record(ts, model, input_tokens, output_tokens, tag)`
returning the call's cost plus any alerts, `.by_model()`, `.by_day()`, `.by_tag()`,
`.total_cost()`, `.save(path)`, `.load(path)`.

## Design notes

- Cost is computed at record time from the price table; changing a price later does not rewrite
  history, which is what you want for an audit trail.
- The ledger is one JSON object per line, with the cost frozen into each row.
- Alerts are deduplicated per `(day, level)`, so a retry storm cannot spam you.

## Limits

- One price per model, no cached-input or batch discounts, no long-context surcharges.
- Token counts come from your API response; this does not tokenize text itself.
- Daily only. Weekly or monthly budgets need a different rollup.
- No currency conversion, no tax.

## Files

| file | purpose |
| --- | --- |
| `tracker.py` | Call, Usage, CostTracker, text report |
| `demo.py` | three simulated days across three models, printed above |
| `tests/test_tracker.py` | arithmetic, alert dedupe and day reset, ledger round trip |
