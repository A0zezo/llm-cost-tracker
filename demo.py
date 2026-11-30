import random
from datetime import datetime, timedelta

from tracker import CostTracker, render

rng = random.Random(4)
tracker = CostTracker(daily_budget=0.30)

start = datetime(2026, 11, 25, 9, 0, 0)
alerts = []
for day in range(3):
    for _ in range(18):
        ts = start + timedelta(days=day, minutes=rng.randint(0, 600))
        model = rng.choices(
            ["model-small", "model-medium", "model-large"], weights=[7, 2, 1]
        )[0]
        inp = rng.randint(400, 6000)
        out = rng.randint(80, 1200)
        tag = rng.choice(["chat", "rag", "batch"])
        res = tracker.record(ts, model, inp, out, tag)
        alerts.extend(res["alerts"])

print(render(tracker))
print("\nbudget alerts (daily budget $0.30)")
for a in alerts:
    print(f"  {a['day']}  crossed {a['level']:.0%} of budget: spent ${a['spent']:.2f}")
if not alerts:
    print("  none")

print("\nby feature tag")
for tag, u in sorted(tracker.by_tag().items(), key=lambda kv: -kv[1].cost):
    print(f"  {tag:<10} calls={u.calls:>3}  cost=${u.cost:.4f}  avg=${u.cost/u.calls:.4f}")

tracker.save("/tmp/llm_ledger.jsonl")
reloaded = CostTracker.load("/tmp/llm_ledger.jsonl", daily_budget=2.00)
print(f"\nledger round trip: {len(reloaded.calls)} calls, total ${reloaded.total_cost():.4f} "
      f"(matches: {abs(reloaded.total_cost() - tracker.total_cost()) < 1e-9})")
