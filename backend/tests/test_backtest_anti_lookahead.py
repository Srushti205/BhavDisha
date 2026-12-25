"""Tests for Pillar 8: 30-day walk-forward backtest, ablations & anti-lookahead."""

from datetime import date, timedelta
from pathlib import Path
from typing import List

import pytest

from backend.engine.backtest import (
    BacktestConfig,
    HistoricalRecord,
    decide_single_day,
    get_backtest_evidence,
    load_historical_records_csv,
    run_walk_forward_backtest,
    write_backtest_artifacts,
)
from backend.engine.freshness import MarketCalendar


def _synthetic_fixture_records(num_open_days: int = 70) -> List[HistoricalRecord]:
    """Isolated SYNTHETIC pytest fixture — never used as real backtest_results.json."""
    cal = MarketCalendar()
    start = date(2026, 9, 1)
    open_days: List[date] = []
    cur = start
    while len(open_days) < num_open_days:
        if cal.is_open(cur):
            open_days.append(cur)
        cur += timedelta(days=1)

    records: List[HistoricalRecord] = []
    for idx, d in enumerate(open_days):
        # Deterministic realistic variation: Lasalgaon mostly beats Pimpalgaon; Yeola quotes higher modal
        # but often loses on net cash due to freight; Pune is Local (mismatched) with highest modal price.
        swing = ((idx % 5) - 2) * 35.0
        pim_p = 2150.0 + (idx % 3) * 15.0
        las_p = 2410.0 + swing
        yeo_p = 2430.0 + (idx % 4) * 10.0
        pune_p = 3250.0 + (idx % 4) * 20.0  # Local onion high enough to trigger ungated flip in test fixture

        records.extend(
            [
                HistoricalRecord(d, "pimpalgaon", "Pimpalgaon Baswant", "onion", "Red", pim_p, 23.0, arrivals_tonnes=500.0 + idx),
                HistoricalRecord(d, "lasalgaon", "Lasalgaon", "onion", "Red", las_p, 56.0, arrivals_tonnes=900.0 + idx),
                HistoricalRecord(d, "yeola", "Yeola", "onion", "Red", yeo_p, 89.0, arrivals_tonnes=None),
                HistoricalRecord(d, "pune", "Pune (Gultekdi)", "onion", "Local", pune_p, 210.0, arrivals_tonnes=700.0),
            ]
        )
    return records


def test_strict_anti_lookahead_mutation_invariance():
    """Mutating any record dated >= t NEVER alters the decision for day t."""
    records = _synthetic_fixture_records(num_open_days=65)
    cal = MarketCalendar()
    cfg = BacktestConfig(eval_days=30, min_prior_days=30)

    open_days = sorted({r.price_date for r in records})
    eval_day = open_days[45]

    baseline_dec = decide_single_day(eval_day, records, cfg, calendar=cal)

    # Corrupt ALL records on eval_day and every future day violently
    mutated: List[HistoricalRecord] = []
    for r in records:
        if r.price_date >= eval_day:
            mutated.append(
                HistoricalRecord(
                    price_date=r.price_date,
                    mandi_id=r.mandi_id,
                    mandi_name=r.mandi_name,
                    commodity="tomato" if r.mandi_id == "lasalgaon" else r.commodity,
                    variety="Local",
                    modal_price=99999.0 if r.mandi_id == "yeola" else 1.0,
                    one_way_km=r.one_way_km,
                    arrivals_tonnes=999999.0,
                )
            )
        else:
            mutated.append(r)

    mutated_dec = decide_single_day(eval_day, mutated, cfg, calendar=cal)
    assert mutated_dec == baseline_dec


def test_walk_forward_backtest_strategies_ablations_and_artifacts(tmp_path: Path):
    records = _synthetic_fixture_records(num_open_days=65)
    cal = MarketCalendar()
    cfg = BacktestConfig(eval_days=30, min_prior_days=30)

    res = run_walk_forward_backtest(records, config=cfg, calendar=cal)

    assert res["anti_lookahead_enforced"] is True
    assert res["evaluation_window"]["evaluated_trading_days"] == 30
    assert len(res["replay"]) == 30

    # All 4 strategies present
    strats = res["strategies"]
    for key in ("baseline_a_nearest", "baseline_b_highest_modal", "baseline_c_net_cash_ungated", "full_bhavdisha"):
        assert key in strats
        assert strats[key]["evaluated_days"] == 30
        assert strats[key]["avg_regret_rs"] >= 0.0

    assert strats["full_bhavdisha"]["net_savings_full_vs_strategy_rs"] == 0.0
    assert strats["full_bhavdisha"]["actionable_recommendation_rate_pct"] == pytest.approx(
        100.0 - strats["full_bhavdisha"]["abstention_pct"], abs=0.01
    )

    # All 3 rupee-regret ablations + reference
    ab = res["rupee_regret_ablations"]
    assert set(ab.keys()) == {
        "full_bhavdisha_reference",
        "freshness_v80_off",
        "abstention_off",
        "per_quintal_freight",
    }
    assert ab["abstention_off"]["abstention_pct"] == 0.0

    # Non-rupee variety integrity ablation reports flips ONLY, never fake rupees
    vab = res["variety_gate_integrity_ablation"]
    assert vab["flip_count"] > 0
    assert vab["evaluated_days"] == 30
    assert "avg_regret_rs" not in vab
    assert "change_vs_full_rs" not in vab
    assert "Red onion lot" in vab["note"]

    # Highest-quote loses on net cash metric tracked
    hq = res["highest_quote_loses_on_net_cash"]
    assert hq["checked_days"] == 30
    assert hq["count"] >= 0

    # Artifact write/read round-trip in isolated tmp_path
    jpath, cpath = write_backtest_artifacts(
        res,
        results_json_path=tmp_path / "backtest_results.json",
        replay_csv_path=tmp_path / "backtest_replay.csv",
    )
    assert jpath.exists() and cpath.exists()
    loaded = get_backtest_evidence(jpath)
    assert loaded["evaluation_window"]["evaluated_trading_days"] == 30
    assert "replay" not in loaded  # replay stays in CSV


def test_load_historical_csv_and_insufficient_history(tmp_path: Path):
    csv_path = tmp_path / "snap.csv"
    csv_path.write_text(
        "price_date,mandi_id,mandi_name,commodity,variety,modal_price,one_way_km,arrivals_tonnes\n"
        "2026-12-01,pimpalgaon,Pimpalgaon Baswant,onion,Red,2180,23,450\n"
        "2026-12-01,lasalgaon,Lasalgaon,onion,Red,2400,56,900\n",
        encoding="utf-8",
    )
    recs = load_historical_records_csv(csv_path)
    assert len(recs) == 2
    assert recs[0].arrivals_tonnes == 450.0

    with pytest.raises(ValueError):
        run_walk_forward_backtest(recs, config=BacktestConfig(min_prior_days=30))
