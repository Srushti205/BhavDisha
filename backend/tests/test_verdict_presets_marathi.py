"""Tests for Gates 1-4, Private Buyer, Marathi template keys & Six Judge Presets."""

from datetime import date, timedelta
from typing import Dict

import pytest

from backend.engine.freshness import MarketCalendar
from backend.engine.verdict import (
    DEFAULT_MARATHI_TEMPLATES_PATH,
    REQUIRED_MARATHI_TEMPLATE_KEYS,
    ComparisonRequest,
    MandiQuoteInput,
    VerdictType,
    compare_private_buyer,
    compute_min_profit_lead,
    evaluate_comparison,
    evaluate_preset,
    get_presets,
    load_marathi_templates,
    validate_marathi_templates,
)


def _mock_marathi_templates() -> Dict[str, str]:
    """Isolated fixture for testing Marathi key wiring without editing Member 4's file."""
    return {k: f"MR[{k}]: {{mandi}}" for k in REQUIRED_MARATHI_TEMPLATE_KEYS}


def _make_hist(end_date: date, base_price: float, days: int = 25, step: float = 0.0, cal: MarketCalendar | None = None):
    c = cal or MarketCalendar()
    open_days = c.prior_trading_days(end_date, days)
    return {d: base_price + (i % 2) * step for i, d in enumerate(open_days)}


def test_min_profit_lead_formula():
    assert compute_min_profit_lead(20000.0) == 500.0
    assert compute_min_profit_lead(25000.0) == 500.0
    assert compute_min_profit_lead(30000.0) == 600.0


def test_gate2_aging_leader_without_v80_never_substitutes_zero():
    """Locked rule: Aging leader (G=2) with <7 jumps downgrades to Call Mandi Before Leaving."""
    cal = MarketCalendar(closed_weekdays=set())
    pdate = date(2026, 12, 15)
    ddate = date(2026, 12, 17)  # G = 2 (Aging)

    short_hist = {pdate - timedelta(days=i): 2400.0 for i in range(4)}  # only 3 jumps < 7
    req = ComparisonRequest(
        crop="onion",
        variety="Red",
        quantity_qtl=10.0,
        dispatch_date=ddate,
        calendar=cal,
        marathi_templates=_mock_marathi_templates(),
        mandis=[
            MandiQuoteInput("lasalgaon", "Lasalgaon", "onion", "Red", 2400.0, pdate, 56.0, price_history=short_hist),
            MandiQuoteInput("pimpalgaon", "Pimpalgaon", "onion", "Red", 2180.0, pdate, 23.0, price_history=short_hist),
        ],
    )
    res = evaluate_comparison(req)
    assert res.verdict == VerdictType.CALL_MANDI_BEFORE_LEAVING
    assert res.is_abstained is True
    assert "V80 Unavailable" in (res.verdict_sublabel or "")
    assert res.gate_logs[1].status == "ABSTAIN"


def test_gate2_aging_leader_with_valid_v80_deducts_buffer_before_gate3():
    cal = MarketCalendar(closed_weekdays=set())
    pdate = date(2026, 12, 15)
    ddate = date(2026, 12, 17)  # G = 2

    # 10 days alternating by 100 -> V80 = 100 -> B = 10 * 0.9804 * 100 = 980.40
    # Raw gap = 836.88; Gap_eff = 836.88 - 980.40 = -143.52 <= 500 -> Too Close to Call
    las_hist = _make_hist(pdate, 2400.0, days=10, step=100.0, cal=cal)
    pim_hist = _make_hist(pdate, 2180.0, days=10, step=0.0, cal=cal)
    req = ComparisonRequest(
        crop="onion",
        variety="Red",
        quantity_qtl=10.0,
        dispatch_date=ddate,
        calendar=cal,
        mandis=[
            MandiQuoteInput("lasalgaon", "Lasalgaon", "onion", "Red", 2400.0, pdate, 56.0, price_history=las_hist),
            MandiQuoteInput("pimpalgaon", "Pimpalgaon", "onion", "Red", 2180.0, pdate, 23.0, price_history=pim_hist),
        ],
    )
    res = evaluate_comparison(req)
    assert res.verdict == VerdictType.TOO_CLOSE_TO_CALL
    assert res.v80_buffer_applied_rs is not None
    assert round(res.v80_buffer_applied_rs, 2) == 980.40
    assert res.effective_gap_rs < res.raw_gap_rs


def test_gate2_stale_runner_up_triggers_call_mandi():
    cal = MarketCalendar(closed_weekdays=set())
    fresh_date = date(2026, 12, 16)
    stale_date = date(2026, 12, 13)  # G = 4 > 2
    ddate = date(2026, 12, 17)

    req = ComparisonRequest(
        crop="onion",
        variety="Red",
        quantity_qtl=10.0,
        dispatch_date=ddate,
        calendar=cal,
        mandis=[
            MandiQuoteInput("lasalgaon", "Lasalgaon", "onion", "Red", 2400.0, fresh_date, 56.0),
            MandiQuoteInput("pimpalgaon", "Pimpalgaon", "onion", "Red", 2180.0, stale_date, 23.0),
        ],
    )
    res = evaluate_comparison(req)
    assert res.verdict == VerdictType.CALL_MANDI_BEFORE_LEAVING
    assert res.is_abstained is True


def test_gate4_win_rate_exact_boundaries():
    cal = MarketCalendar(closed_weekdays=set())
    pdate = date(2026, 12, 16)
    ddate = date(2026, 12, 17)

    def run_with_wins(wins: int, total: int):
        open_days = cal.prior_trading_days(pdate, total)
        las_h = {}
        pim_h = {}
        for i, d in enumerate(open_days):
            pim_h[d] = 2180.0
            las_h[d] = 2400.0 if i < wins else 2180.0
        req = ComparisonRequest(
            crop="onion", variety="Red", quantity_qtl=10.0, dispatch_date=ddate, calendar=cal,
            mandis=[
                MandiQuoteInput("lasalgaon", "Lasalgaon", "onion", "Red", 2400.0, pdate, 56.0, price_history=las_h),
                MandiQuoteInput("pimpalgaon", "Pimpalgaon", "onion", "Red", 2180.0, pdate, 23.0, price_history=pim_h),
            ],
        )
        return evaluate_comparison(req)

    # < 20 paired days -> Likely Winner (Limited History)
    lim = run_with_wins(19, 19)
    assert lim.verdict == VerdictType.LIKELY_WINNER
    assert lim.verdict_sublabel == "Limited History"

    # 13/20 = 65.0% (NOT strictly > 65%) -> Likely Winner (Some Risk)
    some_risk_hi = run_with_wins(13, 20)
    assert some_risk_hi.verdict == VerdictType.LIKELY_WINNER
    assert some_risk_hi.verdict_sublabel == "Some Risk"

    # 14/20 = 70.0% > 65% -> Clear Winner
    clear = run_with_wins(14, 20)
    assert clear.verdict == VerdictType.CLEAR_WINNER
    assert clear.verdict_sublabel is None

    # 11/20 = 55.0% -> Likely Winner (Some Risk)
    some_risk_lo = run_with_wins(11, 20)
    assert some_risk_lo.verdict == VerdictType.LIKELY_WINNER
    assert some_risk_lo.verdict_sublabel == "Some Risk"

    # 10/20 = 50.0% < 55% -> Too Close to Call (Unstable History)
    unstable = run_with_wins(10, 20)
    assert unstable.verdict == VerdictType.TOO_CLOSE_TO_CALL
    assert unstable.verdict_sublabel == "Unstable History"
    assert unstable.is_abstained is True


def test_private_buyer_comparison():
    better = compare_private_buyer(2200.0, 10.0, best_apmc_net_rs=21231.60)
    assert better.better_option == "private_buyer"
    assert round(better.diff_private_minus_apmc_rs, 2) == 768.40
    assert better.marathi_key == "private_buyer_better"

    worse = compare_private_buyer(2000.0, 10.0, best_apmc_net_rs=21231.60)
    assert worse.better_option == "apmc"
    assert worse.marathi_key == "private_buyer_worse"
    assert round(worse.break_even_offer_per_qtl, 2) == 2123.16

    tie = compare_private_buyer(2123.16, 10.0, best_apmc_net_rs=21231.60)
    assert tie.better_option == "tie"
    assert tie.marathi_key == "private_buyer_tie"


def test_all_six_golden_judge_presets():
    presets = get_presets(marathi_templates=_mock_marathi_templates())
    assert len(presets) == 6
    by_id = {p["id"]: p["result"] for p in presets}

    def _cash_by_mandi(res):
        return {m.mandi_id: round(m.cash.net_cash_rs, 2) for m in res.eligible_mandis}

    # 1. Clear Winner (10 qtl, 0% adat)
    cw = by_id["clear_winner"]
    assert cw.verdict == VerdictType.CLEAR_WINNER
    assert cw.verdict_sublabel is None
    assert cw.is_abstained is False
    assert cw.recommended_mandi_id == "lasalgaon"
    assert cw.runner_up_mandi_id == "pimpalgaon"
    assert round(cw.recommended_net_cash_rs, 2) == 21231.60
    assert round(cw.runner_up_net_cash_rs, 2) == 20394.72
    assert round(cw.raw_gap_rs, 2) == 836.88
    assert round(cw.min_profit_lead_m_rs, 2) == 500.00
    assert _cash_by_mandi(cw) == {
        "lasalgaon": 21231.60,
        "pimpalgaon": 20394.72,
        "yeola": 20107.68,
    }
    assert cw.marathi_verdict.template_found is True

    # 2. Below Q_min Flip (5 qtl flips to Pimpalgaon; gap Rs. 241.56 <= Rs. 500 -> Too Close to Call)
    bq = by_id["below_qmin_flip"]
    assert bq.verdict == VerdictType.TOO_CLOSE_TO_CALL
    assert bq.verdict_sublabel is None
    assert bq.is_abstained is True
    assert bq.recommended_mandi_id == "pimpalgaon"
    assert bq.runner_up_mandi_id == "lasalgaon"
    assert round(bq.recommended_net_cash_rs, 2) == 9737.36
    assert round(bq.runner_up_net_cash_rs, 2) == 9495.80
    assert round(bq.raw_gap_rs, 2) == 241.56
    assert round(bq.min_profit_lead_m_rs, 2) == 500.00
    assert _cash_by_mandi(bq) == {
        "pimpalgaon": 9737.36,
        "lasalgaon": 9495.80,
        "yeola": 8273.84,
    }

    # 3. Lasalgaon 4% Adat Flip (10 qtl, 4% adat -> Pimpalgaon leads by Rs. 104.30 -> Too Close to Call)
    af = by_id["lasalgaon_adat_flip"]
    assert af.verdict == VerdictType.TOO_CLOSE_TO_CALL
    assert af.verdict_sublabel is None
    assert af.is_abstained is True
    assert af.recommended_mandi_id == "pimpalgaon"
    assert af.runner_up_mandi_id == "lasalgaon"
    assert round(af.recommended_net_cash_rs, 2) == 20394.72
    assert round(af.runner_up_net_cash_rs, 2) == 20290.42
    assert round(af.raw_gap_rs, 2) == 104.30
    assert round(af.min_profit_lead_m_rs, 2) == 500.00
    assert _cash_by_mandi(af) == {
        "pimpalgaon": 20394.72,
        "lasalgaon": 20290.42,
        "yeola": 20107.68,
    }
    assert "alert_unverified_commission" in af.warning_keys

    # 4. Variety Blocked (Pune Local Rs. 2,600/qtl blocked at Gate 1)
    vb = by_id["variety_blocked"]
    assert vb.verdict == VerdictType.CLEAR_WINNER
    assert vb.is_abstained is False
    assert vb.recommended_mandi_id == "lasalgaon"
    assert round(vb.recommended_net_cash_rs, 2) == 21231.60
    assert round(vb.runner_up_net_cash_rs, 2) == 20394.72
    assert round(vb.raw_gap_rs, 2) == 836.88
    assert any(m.mandi_id == "pune" for m in vb.blocked_mandis)
    assert all(m.mandi_id != "pune" for m in vb.eligible_mandis)

    # 5. Sunday / Holiday Gap keeps quote Fresh (G = 1)
    sh = by_id["sunday_holiday_gap"]
    assert sh.eligible_mandis[0].freshness.trading_day_gap == 1
    assert sh.eligible_mandis[0].freshness.is_fresh is True
    assert sh.verdict == VerdictType.CLEAR_WINNER
    assert sh.is_abstained is False
    assert sh.recommended_mandi_id == "lasalgaon"
    assert round(sh.recommended_net_cash_rs, 2) == 21231.60
    assert round(sh.runner_up_net_cash_rs, 2) == 20394.72
    assert round(sh.raw_gap_rs, 2) == 836.88

    # 6. Stale Data + V80 (G = 4 trading days -> Call Mandi Before Leaving)
    st = by_id["stale_data_v80"]
    assert st.verdict == VerdictType.CALL_MANDI_BEFORE_LEAVING
    assert st.verdict_sublabel == "Stale Data"
    assert st.is_abstained is True
    assert st.eligible_mandis[0].freshness.trading_day_gap == 4
    assert round(st.recommended_net_cash_rs, 2) == 21231.60
    assert round(st.runner_up_net_cash_rs, 2) == 20394.72
    assert round(st.raw_gap_rs, 2) == 836.88
    assert evaluate_preset("stale_data_v80").verdict == VerdictType.CALL_MANDI_BEFORE_LEAVING


def test_marathi_template_keys_validation():
    mock = _mock_marathi_templates()
    assert validate_marathi_templates(mock) == []

    incomplete = dict(mock)
    incomplete.pop("alert_break_even")
    assert validate_marathi_templates(incomplete) == ["alert_break_even"]

    # Every key emitted across all 6 presets belongs to REQUIRED_MARATHI_TEMPLATE_KEYS
    for preset in get_presets(marathi_templates=mock):
        res = preset["result"]
        assert res.marathi_verdict.template_key in REQUIRED_MARATHI_TEMPLATE_KEYS
        assert res.marathi_verdict.template_found is True
        for alert in res.marathi_alerts:
            assert alert.template_key in REQUIRED_MARATHI_TEMPLATE_KEYS
            assert alert.template_found is True

    # If Member 4's marathi_templates.json is present in the repo, validate every key directly
    if DEFAULT_MARATHI_TEMPLATES_PATH.exists():
        real_templates = load_marathi_templates(DEFAULT_MARATHI_TEMPLATES_PATH)
        assert validate_marathi_templates(real_templates) == []
