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


def test_mixed_commodity_variety_unit_do_not_contaminate_and_preserve_ablation():
    """Mixed tomato, Local, and rs_per_kg rows must never contaminate matched comparisons,
    while Variety Gate OFF still catches same-commodity/same-unit variety flips."""
    base_records = _synthetic_fixture_records(num_open_days=65)
    cal = MarketCalendar()
    cfg = BacktestConfig(eval_days=30, min_prior_days=30)

    clean_res = run_walk_forward_backtest(base_records, config=cfg, calendar=cal)

    # Inject contaminating rows AFTER base rows (would previously overwrite dicts!)
    contaminated = list(base_records)
    for d in sorted({r.price_date for r in base_records}):
        contaminated.extend(
            [
                # Wrong commodity with extreme price on Lasalgaon & Pimpalgaon
                HistoricalRecord(d, "lasalgaon", "Lasalgaon", "tomato", "Red", 9999.0, 56.0),
                HistoricalRecord(d, "pimpalgaon", "Pimpalgaon Baswant", "tomato", "Red", 9999.0, 23.0),
                # Wrong unit on Yeola
                HistoricalRecord(d, "yeola", "Yeola", "onion", "Red", 25.0, 89.0, unit="rs_per_kg"),
                # Wrong variety on Lasalgaon (higher modal price, same commodity & unit)
                HistoricalRecord(d, "lasalgaon", "Lasalgaon", "onion", "Local", 4800.0, 56.0),
                # Rejected duplicate on Lasalgaon with bogus price
                HistoricalRecord(d, "lasalgaon", "Lasalgaon", "onion", "Red", 10.0, 56.0, data_status="rejected"),
            ]
        )

    contam_res = run_walk_forward_backtest(contaminated, config=cfg, calendar=cal)

    # Matched strategies, regrets, and rupee ablations must match clean run identically
    assert contam_res["evaluation_window"]["evaluated_trading_days"] == 30
    assert contam_res["evaluation_window"]["excluded_days_count"] == 0
    assert contam_res["strategies"] == clean_res["strategies"]
    assert contam_res["rupee_regret_ablations"] == clean_res["rupee_regret_ablations"]

    # Variety Gate OFF ablation must still detect the Local variety flip (and not tomato/rs_per_kg)
    vab = contam_res["variety_gate_integrity_ablation"]
    assert vab["flip_count"] == 30
    assert all(f["raw_variety"] == "Local" for f in vab["flips"])

    # Wrong commodity/unit alone must NOT trigger a variety flip
    only_wrong_cu = [
        r for r in base_records if r.mandi_id != "pune"
    ]
    for d in sorted({r.price_date for r in only_wrong_cu}):
        only_wrong_cu.append(HistoricalRecord(d, "pune", "Pune (Gultekdi)", "tomato", "Local", 9999.0, 210.0))
        only_wrong_cu.append(HistoricalRecord(d, "yeola", "Yeola", "onion", "Red", 50000.0, 89.0, unit="rs_per_kg"))
    cu_res = run_walk_forward_backtest(only_wrong_cu, config=cfg, calendar=cal)
    assert cu_res["variety_gate_integrity_ablation"]["flip_count"] == 0


def test_missing_realized_prices_never_substitute_hindsight_and_report_coverage():
    """Missing day-t realized prices exclude the day across all strategies and lower coverage."""
    base_records = _synthetic_fixture_records(num_open_days=65)
    cal = MarketCalendar()
    cfg = BacktestConfig(eval_days=30, min_prior_days=30)

    all_days = sorted({r.price_date for r in base_records})
    eval_window = all_days[-30:]
    drop_nearest_days = set(eval_window[:3])   # missing pimpalgaon on day t
    drop_lasalgaon_days = set(eval_window[5:7])  # missing lasalgaon on day t

    sparse = [
        r for r in base_records
        if not (
            (r.price_date in drop_nearest_days and r.mandi_id == "pimpalgaon")
            or (r.price_date in drop_lasalgaon_days and r.mandi_id == "lasalgaon")
        )
    ]

    res = run_walk_forward_backtest(sparse, config=cfg, calendar=cal)
    ew = res["evaluation_window"]
    assert ew["candidate_eval_days"] == 30
    assert ew["excluded_days_count"] >= 3
    assert ew["evaluated_trading_days"] == 30 - ew["excluded_days_count"]

    excluded_dates = {e["eval_day"] for e in ew["excluded_days"]}
    for d in drop_nearest_days:
        assert d.isoformat() in excluded_dates

    # Consistent evaluated_days across every strategy and ablation
    n_eval = ew["evaluated_trading_days"]
    for s in res["strategies"].values():
        assert s["evaluated_days"] == n_eval
        assert s["coverage_pct"] < 100.0
    for ab in res["rupee_regret_ablations"].values():
        assert ab["evaluated_days"] == n_eval

    # Full BhavDisha abstention fallback uses Pimpalgaon on evaluated days (never hindsight best)
    for row in res["replay"]:
        assert row["eval_day"] not in excluded_dates
        if row["full_abstained"]:
            assert row["full_chosen_mandi"] == "pimpalgaon"
            assert row["full_cash_rs"] == row["baseline_a_cash_rs"]

    # Coverage for Baseline A must be exactly 27/30 = 90.0%
    assert res["strategies"]["baseline_a_nearest"]["coverage_pct"] == pytest.approx(90.0, abs=0.01)


def test_insufficient_matched_history_ignores_other_commodities_and_varieties():
    """Dates containing only tomato or mismatched variety must not count toward min_prior_days."""
    cal = MarketCalendar()
    open_days = cal.prior_trading_days(date(2026, 12, 20), 40)
    records: List[HistoricalRecord] = []
    for i, d in enumerate(open_days):
        if i < 20:
            records.append(HistoricalRecord(d, "pimpalgaon", "Pimpalgaon Baswant", "onion", "Red", 2200.0, 23.0))
        else:
            records.append(HistoricalRecord(d, "pimpalgaon", "Pimpalgaon Baswant", "tomato", "Red", 1800.0, 23.0))
            records.append(HistoricalRecord(d, "lasalgaon", "Lasalgaon", "onion", "Local", 2600.0, 56.0))

    with pytest.raises(ValueError, match="matched trading dates"):
        run_walk_forward_backtest(records, config=BacktestConfig(min_prior_days=30), calendar=cal)


def test_duplicate_source_priority_resolution():
    """Validated data.gov.in beats conflict and lower-priority sources deterministically."""
    records = _synthetic_fixture_records(num_open_days=65)
    cal = MarketCalendar()
    cfg = BacktestConfig(eval_days=30, min_prior_days=30)
    eval_day = sorted({r.price_date for r in records})[-1]

    # Add lower-priority MSAMB & conflict CEDA rows for Lasalgaon on eval_day - 1
    prev_day = sorted({r.price_date for r in records})[-2]
    dups = list(records) + [
        HistoricalRecord(prev_day, "lasalgaon", "Lasalgaon", "onion", "Red", 9000.0, 56.0, source="MSAMB", data_status="validated"),
        HistoricalRecord(prev_day, "lasalgaon", "Lasalgaon", "onion", "Red", 9500.0, 56.0, source="CEDA", data_status="conflict"),
        HistoricalRecord(prev_day, "lasalgaon", "Lasalgaon", "onion", "Red", 2410.0, 56.0, source="data.gov.in", data_status="validated"),
    ]
    clean_dec = decide_single_day(eval_day, records, cfg, calendar=cal)
    dup_dec = decide_single_day(eval_day, dups, cfg, calendar=cal)
    assert dup_dec == clean_dec


def test_express_adapter_consumes_api_format_and_master_aliases():
    from backend.engine.express_adapter import alias_rules_from_master, records_from_express_history
    from backend.engine.variety_gate import VarietyState, match_variety

    master = {
        "mandis": [
            {"canonical_id": "pimpalgaon", "canonical_name": "Pimpalgaon Baswant", "distance_km": 23, "aliases": ["pimpalgaon"], "is_target_market": True},
            {"canonical_id": "yeola", "canonical_name": "Yeola", "distance_km": 89, "aliases": ["yeola"], "is_target_market": True},
        ],
        "varieties": [
            {"commodity": "Onion", "canonical_variety": "Red", "aliases": ["red", "nasik red", "lal"]},
            {"commodity": "Onion", "canonical_variety": "Pole", "aliases": ["pole"]},
            {"commodity": "Onion", "canonical_variety": "Other", "aliases": ["other", "unclassified", "faq"]},
        ],
    }
    history = {
        "prices": [
            {
                "market": "Pimpalgaon Baswant", "market_id": "pimpalgaon", "commodity": "Onion",
                "variety": "Pole", "modal_price": 1600, "unit": "INR/quintal",
                "price_date": "2026-12-26", "source": "data.gov.in", "data_status": "validated",
                "fetched_at": "2026-12-26T12:19:12.281Z",
            },
            {
                "market": "Yeola", "market_id": "yeola", "commodity": "Onion",
                "variety": "Red", "modal_price": 1550, "unit": "INR/quintal",
                "price_date": "2026-12-26", "source": "data.gov.in", "data_status": "validated",
                "fetched_at": "2026-12-26T12:19:12.281Z",
            },
            {
                "market": "Yeola", "market_id": "yeola", "commodity": "Onion",
                "variety": "Red", "modal_price": 1, "unit": "INR/quintal",
                "price_date": "2026-12-26", "source": "MSAMB", "data_status": "rejected",
            },
        ],
        "arrivals": [
            {
                "market": "Yeola", "market_id": "yeola", "commodity": "Onion",
                "arrival_quantity": 500, "unit": "quintals", "arrival_date": "2026-12-26",
                "source": "CEDA", "data_status": "validated",
            },
        ],
    }

    rules = alias_rules_from_master(master)
    recs = records_from_express_history(history, master_payload=master)
    assert len(recs) == 2
    by_mid = {r.mandi_id: r for r in recs}
    assert by_mid["pimpalgaon"].one_way_km == 23.0
    assert by_mid["yeola"].one_way_km == 89.0
    assert by_mid["yeola"].arrivals_tonnes == 50.0  # 500 quintals = 50 tonnes
    assert by_mid["pimpalgaon"].arrivals_tonnes is None

    # INR/quintal normalizes cleanly; Red matches, Pole mismatches, Other stays Unknown
    assert match_variety(
        target_commodity="onion", target_variety="Red",
        raw_commodity=by_mid["yeola"].commodity, raw_variety=by_mid["yeola"].variety,
        raw_unit=by_mid["yeola"].unit, alias_rules=rules,
    ).state == VarietyState.EXACT_MATCH

    assert match_variety(
        target_commodity="onion", target_variety="Red",
        raw_commodity=by_mid["pimpalgaon"].commodity, raw_variety=by_mid["pimpalgaon"].variety,
        raw_unit=by_mid["pimpalgaon"].unit, alias_rules=rules,
    ).state == VarietyState.MISMATCH

    assert match_variety(
        target_commodity="onion", target_variety="Red",
        raw_commodity="Onion", raw_variety="Other",
        raw_unit="INR/quintal", alias_rules=rules,
    ).state == VarietyState.UNKNOWN

    assert match_variety(
        target_commodity="onion", target_variety="Red",
        raw_commodity="Onion", raw_variety="Nasik Red",
        raw_unit="INR/quintal", alias_rules=rules,
    ).state == VarietyState.CLOSE_MATCH
