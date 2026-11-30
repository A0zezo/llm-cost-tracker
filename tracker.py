"""Track LLM token spend per model and per day, with budget alerts.

Prices live in a table you supply. The defaults are illustrative placeholders
labelled as such, not a claim about any provider's current rates: put your own
numbers in `PRICES` (or pass `prices=`), in dollars per 1M tokens.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from datetime import date, datetime
from pathlib import Path

# dollars per 1,000,000 tokens: (input, output). EDIT THESE.
PRICES: dict[str, tuple[float, float]] = {
    "model-small": (0.15, 0.60),
    "model-medium": (3.00, 15.00),
    "model-large": (15.00, 75.00),
}


@dataclass(frozen=True)
class Call:
    ts: datetime
    model: str
    input_tokens: int
    output_tokens: int
    tag: str = ""

    @property
    def day(self) -> date:
        return self.ts.date()


@dataclass
class Usage:
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost: float = 0.0

    @property
    def tokens(self) -> int:
        return self.input_tokens + self.output_tokens


class CostTracker:
    def __init__(self, prices: dict[str, tuple[float, float]] | None = None,
                 daily_budget: float | None = None,
                 alert_at: tuple[float, ...] = (0.5, 0.8, 1.0)):
        self.prices = prices or PRICES
        self.daily_budget = daily_budget
        self.alert_at = tuple(sorted(alert_at))
        self.calls: list[Call] = []
        self.fired: set[tuple[date, float]] = set()

    def cost_of(self, model: str, input_tokens: int, output_tokens: int) -> float:
        if model not in self.prices:
            raise KeyError(f"unknown model {model!r}; add it to PRICES")
        if input_tokens < 0 or output_tokens < 0:
            raise ValueError("token counts cannot be negative")
        pin, pout = self.prices[model]
        return (input_tokens * pin + output_tokens * pout) / 1_000_000

    def record(self, ts: datetime, model: str, input_tokens: int, output_tokens: int,
               tag: str = "") -> dict:
        """Record one call. Returns any budget alerts this call triggered."""
        call = Call(ts, model, input_tokens, output_tokens, tag)
        cost = self.cost_of(model, input_tokens, output_tokens)
        before = self.day_cost(call.day)
        self.calls.append(call)
        after = before + cost

        alerts = []
        if self.daily_budget:
            for level in self.alert_at:
                key = (call.day, level)
                if after >= self.daily_budget * level and before < self.daily_budget * level and key not in self.fired:
                    self.fired.add(key)
                    alerts.append({"day": call.day.isoformat(), "level": level,
                                   "spent": round(after, 4), "budget": self.daily_budget})
        return {"cost": cost, "alerts": alerts}

    def by_model(self) -> dict[str, Usage]:
        out: dict[str, Usage] = {}
        for c in self.calls:
            u = out.setdefault(c.model, Usage())
            u.calls += 1
            u.input_tokens += c.input_tokens
            u.output_tokens += c.output_tokens
            u.cost += self.cost_of(c.model, c.input_tokens, c.output_tokens)
        return out

    def by_day(self) -> dict[date, Usage]:
        out: dict[date, Usage] = {}
        for c in self.calls:
            u = out.setdefault(c.day, Usage())
            u.calls += 1
            u.input_tokens += c.input_tokens
            u.output_tokens += c.output_tokens
            u.cost += self.cost_of(c.model, c.input_tokens, c.output_tokens)
        return out

    def by_tag(self) -> dict[str, Usage]:
        out: dict[str, Usage] = {}
        for c in self.calls:
            u = out.setdefault(c.tag or "(untagged)", Usage())
            u.calls += 1
            u.input_tokens += c.input_tokens
            u.output_tokens += c.output_tokens
            u.cost += self.cost_of(c.model, c.input_tokens, c.output_tokens)
        return out

    def day_cost(self, d: date) -> float:
        return sum(self.cost_of(c.model, c.input_tokens, c.output_tokens)
                   for c in self.calls if c.day == d)

    def total_cost(self) -> float:
        return sum(self.cost_of(c.model, c.input_tokens, c.output_tokens) for c in self.calls)

    def save(self, path: str | Path) -> None:
        with open(path, "w", encoding="utf-8") as fh:
            for c in self.calls:
                row = asdict(c)
                row["ts"] = c.ts.isoformat()
                row["cost"] = round(self.cost_of(c.model, c.input_tokens, c.output_tokens), 8)
                fh.write(json.dumps(row) + "\n")

    @classmethod
    def load(cls, path: str | Path, **kwargs) -> "CostTracker":
        tracker = cls(**kwargs)
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                row = json.loads(line)
                tracker.calls.append(Call(datetime.fromisoformat(row["ts"]), row["model"],
                                          row["input_tokens"], row["output_tokens"], row.get("tag", "")))
        return tracker


def render(tracker: CostTracker) -> str:
    lines = []
    models = tracker.by_model()
    lines.append(f"{'model':<14}{'calls':>6}{'in':>10}{'out':>10}{'cost $':>10}")
    for name, u in sorted(models.items(), key=lambda kv: -kv[1].cost):
        lines.append(f"{name:<14}{u.calls:>6}{u.input_tokens:>10}{u.output_tokens:>10}{u.cost:>10.4f}")
    lines.append(f"{'TOTAL':<14}{sum(u.calls for u in models.values()):>6}"
                 f"{sum(u.input_tokens for u in models.values()):>10}"
                 f"{sum(u.output_tokens for u in models.values()):>10}"
                 f"{tracker.total_cost():>10.4f}")

    lines.append("")
    lines.append(f"{'day':<12}{'calls':>6}{'tokens':>10}{'cost $':>10}")
    for d, u in sorted(tracker.by_day().items()):
        lines.append(f"{d.isoformat():<12}{u.calls:>6}{u.tokens:>10}{u.cost:>10.4f}")
    return "\n".join(lines)
