"""Tests for Pillars 3, 4 & 5: variety_gate.py, freshness.py, activity.py."""

import math
from datetime import date, timedelta
from pathlib import Path

import pytest

from backend.engine.activity import ARRIVALS_UNAVAILABLE_STATUS, compute_arrivals_indicator
from backend.engine.freshness import (
    V80_UNAVAILABLE_MSG,
    FreshnessTier,
    MarketCalendar,
    compute_freshness,
    compute_paired_win_rate,
    compute_trailing_trend,
    compute_v80,
    compute_v80_buffer,
)
from backend.engine.variety_gate import (
    VarietyState,
    filter_records_by_variety,
    load_variety_aliases_csv,
    match_variety,
)


def test_variety_gate_csv_and_all_four_states(tmp_path: Path):
    alias_csv = tmp_path / "variety_aliases.csv"
    alias_csv.write_text(
        "commodity,raw_alias,canonical,match_type,close_with\n"
        "onion,Red,red,exact,\n"
        "onion,Lal,red,exact,\n"
        "onion,Nashik Red,red,close,\n"
        "onion,Pune Local,local,exact,\n"
        "onion,Local,local,exact,\n"
        "onion,Other,other,unknown,\n",
        encoding="utf-8",
    )
    rules = load_variety_aliases_csv(alias_csv)

    exact = match_variety(
        target_commodity="onion", target_variety="Red",
        raw_commodity="onion", raw_variety="Lal", alias_rules=rules,
    )
    assert exact.state == VarietyState.EXACT_MATCH
    assert exact.eligible is True and exact.blocked is False and exact.lower_confidence is False

    close = match_variety(
        target_commodity="onion", target_variety="Red",
        raw_commodity="onion", raw_variety="Nashik Red", alias_rules=rules,
    )
    assert close.state == VarietyState.CLOSE_MATCH
    assert close.eligible is True and close.lower_confidence is True

    mismatch = match_variety(
        target_commodity="onion", target_variety="Red",
        raw_commodity="onion", raw_variety="Pune Local", alias_rules=rules,
    )
    assert mismatch.state == VarietyState.MISMATCH
    assert mismatch.eligible is False and mismatch.blocked is True
    assert mismatch.raw_variety == "Pune Local"  # raw row preserved for audit

    missing = match_variety(
        target_commodity="onion", target_variety="Red",
        raw_commodity="onion", raw_variety=None, alias_rules=rules,
    )
    assert missing.state == VarietyState.UNKNOWN
    assert missing.eligible is False and missing.blocked is True

    unknown_alias = match_variety(
        target_commodity="onion", target_variety="Red",
        raw_commodity="onion", raw_variety="MysteryGrade99", alias_rules=rules,
    )
    assert unknown_alias.state == VarietyState.UNKNOWN
    assert unknown_alias.blocked is True


def test_variety_gate_commodity_unit_and_toggle():
    diff_crop = match_variety(
        target_commodity="onion", target_variety="Red",
        raw_commodity="tomato", raw_variety="Red",
    )
    assert diff_crop.state == VarietyState.MISMATCH
    assert diff_crop.blocked is True

    diff_unit = match_variety(
        target_commodity="onion", target_variety="Red",
        raw_commodity="onion", raw_variety="Red", raw_unit="rs_per_kg",
    )
    assert diff_unit.state == VarietyState.MISMATCH
    assert diff_unit.blocked is True

    bypassed = match_variety(
        target_commodity="onion", target_variety="Red",
        raw_commodity="onion", raw_variety="Pune Local", gate_enabled=False,
    )
    assert bypassed.state == VarietyState.MISMATCH
    assert bypassed.eligible is True and bypassed.bypassed is True and bypassed.lower_confidence is True

    elig, blk = filter_records_by_variety(
        [
            {"commodity": "onion", "variety": "Red", "unit": "rs_per_qtl", "id": "a"},
            {"commodity": "onion", "variety": "Pune Local", "unit": "rs_per_qtl", "id": "b"},
        ],
        target_commodity="onion", target_variety="Red", gate_enabled=True,
    )
    assert [r["id"] for r in elig] == ["a"]
    assert [r["id"] for r in blk] == ["b"]


def test_calendar_freshness_holidays_vs_reporting_gaps(tmp_path: Path):
    cal_csv = tmp_path / "market_calendar.csv"
    cal_csv.write_text(
        "date,is_open,reason\n"
        "2026-12-18,closed,Festival Holiday\n"
        "2026-12-20,closed,Sunday\n",
        encoding="utf-8",
    )
    cal = MarketCalendar.from_csv(cal_csv)

    # Thu 17 Dec -> Sat 19 Dec with Fri 18 Dec verified holiday => G = 1 (Fresh!)
    res_holiday = compute_freshness(date(2026, 12, 17), date(2026, 12, 19), calendar=cal)
    assert res_holiday.trading_day_gap == 1
    assert res_holiday.tier == FreshnessTier.FRESH
    assert date(2026, 12, 18) in res_holiday.holiday_closed_dates
    assert res_holiday.reporting_gap_dates == ()

    # Sat 19 Dec -> Mon 21 Dec (Sun 20 Dec closed) => G = 1 (Fresh, no false aging)
    res_sun = compute_freshness(date(2026, 12, 19), date(2026, 12, 21), calendar=cal)
    assert res_sun.trading_day_gap == 1
    assert res_sun.is_fresh is True

    # Wed 16 Dec -> Mon 21 Dec with missing Sat 19 Dec quote (open day) => reporting gap detected
    res_gap = compute_freshness(
        date(2026, 12, 16), date(2026, 12, 21), calendar=cal,
        available_mandi_dates=[date(2026, 12, 16), date(2026, 12, 17)],
    )
    assert res_gap.trading_day_gap == 3  # Thu 17, Sat 19, Mon 21 (Fri 18 + Sun 20 closed)
    assert res_gap.tier == FreshnessTier.STALE
    assert date(2026, 12, 19) in res_gap.reporting_gap_dates
    assert date(2026, 12, 18) not in res_gap.reporting_gap_dates

    # Aging tier (G = 2)
    res_aging = compute_freshness(date(2026, 12, 15), date(2026, 12, 17), calendar=cal)
    assert res_aging.trading_day_gap == 2
    assert res_aging.tier == FreshnessTier.AGING

    # Future price_date raises ValueError
    with pytest.raises(ValueError):
        compute_freshness(date(2026, 12, 18), date(2026, 12, 17), calendar=cal)


def test_v80_percentile_min_jumps_and_buffer():
    cal = MarketCalendar(closed_weekdays=set())
    base = date(2026, 12, 14)

    # 8 consecutive days -> 7 valid jumps [10, 20, 30, 40, 50, 60, 70]
    prices = {}
    cur = 2000.0
    for i in range(8):
        d = base - timedelta(days=7 - i)
        if i > 0:
            cur += i * 10.0
        prices[d] = cur

    v80_ok = compute_v80(prices, as_of_date=base, calendar=cal)
    assert v80_ok.available is True
    assert v80_ok.sample_count == 7
    # 80th percentile of [10,20,30,40,50,60,70]: pos = 0.8 * 6 = 4.8 -> 50 + 0.8*10 = 58.0
    assert math.isclose(v80_ok.value, 58.0, abs_tol=1e-9)

    # Buffer for Fresh (G=1) is 0.0; Aging (G=2) is Q * (1 - s) * V80
    assert compute_v80_buffer(10.0, 0.0196, 1, v80_ok) == 0.0
    expected_buf = 10.0 * (1.0 - 0.0196) * 58.0
    assert math.isclose(compute_v80_buffer(10.0, 0.0196, 2, v80_ok), expected_buf, abs_tol=1e-9)

    # Only 7 days -> 6 jumps (< 7) => unavailable, NEVER 0
    short_prices = dict(list(prices.items())[:7])
    v80_short = compute_v80(short_prices, as_of_date=base - timedelta(days=1), calendar=cal)
    assert v80_short.available is False
    assert v80_short.value is None
    assert v80_short.status_message == V80_UNAVAILABLE_MSG
    assert compute_v80_buffer(10.0, 0.0196, 2, v80_short) is None


def test_trailing_trend_boundaries_and_historical_label():
    cal = MarketCalendar(closed_weekdays=set())
    end = date(2026, 12, 14)

    def make_series(prev_val: float, last_val: float, count_each: int = 7):
        s = {}
        for i in range(14):
            d = end - timedelta(days=13 - i)
            if i < 7 and i < count_each:
                s[d] = prev_val
            elif i >= 7 and (i - 7) < count_each:
                s[d] = last_val
        return s

    rising = compute_trailing_trend(make_series(1000.0, 1021.0), as_of_date=end, calendar=cal)
    assert rising.status == "Rising" and rising.is_historical is True and rising.label == "historical"

    stable_hi = compute_trailing_trend(make_series(1000.0, 1020.0), as_of_date=end, calendar=cal)
    assert stable_hi.status == "Stable"

    stable_lo = compute_trailing_trend(make_series(1000.0, 980.0), as_of_date=end, calendar=cal)
    assert stable_lo.status == "Stable"

    falling = compute_trailing_trend(make_series(1000.0, 979.0), as_of_date=end, calendar=cal)
    assert falling.status == "Falling"

    insuff = compute_trailing_trend(make_series(1000.0, 1100.0, count_each=4), as_of_date=end, calendar=cal)
    assert insuff.status == "Unavailable" and insuff.trend_pct is None


def test_paired_win_rate_strict_500_threshold_and_window():
    base = date(2026, 12, 30)
    best = {}
    runner = {}
    # 35 days; oldest 5 lose badly and must be ignored by 30-day cap
    for i in range(35):
        d = base - timedelta(days=34 - i)
        runner[d] = 20000.0
        if i < 5:
            best[d] = 15000.0  # outside 30-day window
        elif i == 5:
            best[d] = 20500.0  # exactly +500 -> NOT a win (strict > 500)
        elif i < 25:
            best[d] = 20501.0  # win (19 wins)
        else:
            best[d] = 20400.0  # not a win (10 non-wins)

    res = compute_paired_win_rate(best, runner, as_of_date=base)
    assert res.total_paired_days == 30
    assert res.wins == 19
    assert math.isclose(res.win_rate, 19 / 30, abs_tol=1e-9)
    assert res.limited_history is False


def test_arrivals_indicator_locked_thresholds_and_missing():
    cal = MarketCalendar(closed_weekdays=set())
    end = date(2026, 12, 14)

    def make_arr(prev_val, last_val, count_each=7):
        s = {}
        for i in range(14):
            d = end - timedelta(days=13 - i)
            if i < 7 and i < count_each:
                s[d] = prev_val
            elif i >= 7 and (i - 7) < count_each:
                s[d] = last_val
        return s

    inc = compute_arrivals_indicator(make_arr(100.0, 111.0), as_of_date=end, calendar=cal)
    assert inc.status == "Increasing" and inc.is_synthetic is False

    stb_hi = compute_arrivals_indicator(make_arr(100.0, 110.0), as_of_date=end, calendar=cal)
    assert stb_hi.status == "Relatively Stable"

    stb_lo = compute_arrivals_indicator(make_arr(100.0, 90.0), as_of_date=end, calendar=cal)
    assert stb_lo.status == "Relatively Stable"

    dec = compute_arrivals_indicator(make_arr(100.0, 89.0), as_of_date=end, calendar=cal)
    assert dec.status == "Decreasing"

    missing = compute_arrivals_indicator({}, as_of_date=end, calendar=cal)
    assert missing.status == ARRIVALS_UNAVAILABLE_STATUS
    assert missing.change_pct is None and missing.is_synthetic is False

    sparse = compute_arrivals_indicator(make_arr(100.0, 150.0, count_each=4), as_of_date=end, calendar=cal)
    assert sparse.status == ARRIVALS_UNAVAILABLE_STATUS
