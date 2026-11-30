from datetime import date, datetime

import pytest

from tracker import Call, CostTracker, render

PRICES = {"a": (1.0, 2.0), "b": (10.0, 30.0)}
TS = datetime(2026, 11, 30, 12, 0, 0)


def tracker(**kw):
    return CostTracker(prices=PRICES, **kw)


def test_cost_arithmetic():
    t = tracker()
    # 1M input at $1 + 1M output at $2
    assert t.cost_of("a", 1_000_000, 0) == pytest.approx(1.0)
    assert t.cost_of("a", 0, 1_000_000) == pytest.approx(2.0)
    assert t.cost_of("a", 1000, 500) == pytest.approx(0.001 + 0.001)


def test_unknown_model_raises():
    with pytest.raises(KeyError):
        tracker().cost_of("nope", 1, 1)


def test_negative_tokens_rejected():
    with pytest.raises(ValueError):
        tracker().cost_of("a", -1, 0)


def test_totals_by_model_and_day():
    t = tracker()
    t.record(TS, "a", 1000, 0)
    t.record(TS, "b", 0, 1000)
    t.record(TS.replace(day=29), "a", 1000, 0)
    assert t.by_model()["a"].calls == 2
    assert t.by_model()["b"].cost == pytest.approx(0.03)
    assert t.day_cost(date(2026, 11, 30)) == pytest.approx(0.001 + 0.03)
    assert t.total_cost() == pytest.approx(0.001 + 0.03 + 0.001)


def test_budget_alert_fires_once():
    t = tracker(daily_budget=0.02)
    first = t.record(TS, "a", 5000, 0)      # 0.005
    second = t.record(TS, "a", 5000, 0)     # 0.010 -> crosses 50%
    third = t.record(TS, "a", 5000, 0)      # 0.015
    assert first["alerts"] == []
    assert [a["level"] for a in second["alerts"]] == [0.5]
    assert third["alerts"] == []


def test_alert_levels_and_day_reset():
    t = tracker(daily_budget=0.01)
    got = []
    for i in range(3):
        got += [a["level"] for a in t.record(TS, "a", 4000, 0)["alerts"]]
    assert got == [0.5, 0.8, 1.0]
    # a new day starts from zero, so it takes two calls to cross 50% again
    assert t.record(TS.replace(day=1), "a", 4000, 0)["alerts"] == []
    next_day = t.record(TS.replace(day=1), "a", 4000, 0)
    assert [a["level"] for a in next_day["alerts"]] == [0.5, 0.8]


def test_tag_grouping_and_render():
    t = tracker()
    t.record(TS, "a", 1000, 0, tag="rag")
    t.record(TS, "a", 1000, 0, tag="rag")
    t.record(TS, "b", 0, 1000, tag="chat")
    assert t.by_tag()["rag"].calls == 2
    assert t.by_tag()["chat"].cost == pytest.approx(0.03)
    text = render(t)
    assert "TOTAL" in text and "2026-11-30" in text


def test_save_and_load(tmp_path):
    t = tracker()
    t.record(TS, "a", 1234, 56, tag="x")
    t.record(TS, "b", 7, 8, tag="y")
    path = tmp_path / "ledger.jsonl"
    t.save(path)
    back = CostTracker.load(path, prices=PRICES)
    assert len(back.calls) == 2
    assert back.total_cost() == pytest.approx(t.total_cost())
    assert back.calls[0].tag == "x"
