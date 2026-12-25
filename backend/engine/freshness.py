"""Pillar 4: Calendar-Aware Freshness, V80 Buffer, 7-Day Trend & Paired Win-Rate.

Pure Python, zero web imports. Implements exact formulas from BhavDisha Spec Section 4.4 & 4.5:
  - Trading-Day Gap G:   open trading days (per market_calendar.csv) between price_date and dispatch_date
  - Freshness Tiers:     Fresh (0-1 trading days), Aging (2), Old/Stale (3+)
  - Daily Price Jump:    J_i = abs(modal_i - modal_(i-1)) across consecutive valid trading days
  - V80 Volatility:      80th percentile of J over trailing 14 days (min 7 valid jumps; NEVER 0)
  - V80 Buffer:          B = Q * (1 - s) * max(0, G - 1) * V80
  - 7-Day Trend:         (Median_last7 - Median_prev7) / Median_prev7 * 100 (min 5 valid days/window)
                         > +2% Rising; -2% to +2% Stable; < -2% Falling (labeled historical)
  - Paired Win-Rate W:   (paired days Best beat Runner-Up by > Rs. 500) / total paired days (last 30)
"""

from __future__ import annotations

import csv
import math
import statistics
from dataclasses import dataclass
from datetime import date, timedelta
from enum import Enum
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

V80_WINDOW_DAYS: int = 14
V80_MIN_JUMPS: int = 7
V80_PERCENTILE: float = 0.80
V80_UNAVAILABLE_MSG: str = "V80 unavailable — insufficient history"

TREND_WINDOW_DAYS: int = 7
TREND_MIN_VALID_DAYS: int = 5
TREND_RISING_THRESHOLD_PCT: float = 2.0
TREND_FALLING_THRESHOLD_PCT: float = -2.0

PAIRED_WINDOW_DAYS: int = 30
PAIRED_MIN_DAYS_FOR_CLEAR: int = 20
PAIRED_WIN_MARGIN_RS: float = 500.0


class FreshnessTier(str, Enum):
    """Calendar-aware freshness tiers (Spec Section 3.2)."""

    FRESH = "Fresh"
    AGING = "Aging"
    STALE = "Old/Stale"


class MarketCalendar:
    """APMC trading calendar separating verified holidays from reporting gaps."""

    def __init__(
        self,
        *,
        closed_dates: Optional[Iterable[date]] = None,
        holiday_reasons: Optional[Dict[date, str]] = None,
        closed_weekdays: Optional[Iterable[int]] = None,
        explicit_open_dates: Optional[Iterable[date]] = None,
    ) -> None:
        self.closed_dates: Set[date] = set(closed_dates or ())
        self.holiday_reasons: Dict[date, str] = dict(holiday_reasons or {})
        # Default: Sunday (6) closed for Nashik APMC yards unless explicitly overridden
        self.closed_weekdays: Set[int] = set(closed_weekdays) if closed_weekdays is not None else {6}
        self.explicit_open_dates: Set[date] = set(explicit_open_dates or ())

    def is_open(self, day: date) -> bool:
        if day in self.explicit_open_dates:
            return True
        if day in self.closed_dates:
            return False
        return day.weekday() not in self.closed_weekdays

    def is_verified_holiday(self, day: date) -> bool:
        if day in self.explicit_open_dates:
            return False
        return day in self.closed_dates or day.weekday() in self.closed_weekdays

    def trading_days_between(self, start_exclusive: date, end_inclusive: date) -> List[date]:
        """Return open trading days in (start_exclusive, end_inclusive]."""
        if end_inclusive < start_exclusive:
            raise ValueError(
                f"price_date ({start_exclusive}) cannot be after dispatch_date ({end_inclusive})"
            )
        days: List[date] = []
        cursor = start_exclusive + timedelta(days=1)
        while cursor <= end_inclusive:
            if self.is_open(cursor):
                days.append(cursor)
            cursor += timedelta(days=1)
        return days

    def holiday_days_between(self, start_exclusive: date, end_inclusive: date) -> List[date]:
        """Return verified closed/holiday dates in (start_exclusive, end_inclusive]."""
        if end_inclusive < start_exclusive:
            return []
        days: List[date] = []
        cursor = start_exclusive + timedelta(days=1)
        while cursor <= end_inclusive:
            if self.is_verified_holiday(cursor):
                days.append(cursor)
            cursor += timedelta(days=1)
        return days

    def prior_trading_days(self, as_of_inclusive: date, count: int) -> List[date]:
        """Return up to `count` open trading days ending on/before `as_of_inclusive`, ascending."""
        days: List[date] = []
        cursor = as_of_inclusive
        # Guard against pathological infinite loop
        max_scan = max(count * 5, 365)
        scanned = 0
        while len(days) < count and scanned < max_scan:
            if self.is_open(cursor):
                days.append(cursor)
            cursor -= timedelta(days=1)
            scanned += 1
        days.reverse()
        return days

    @classmethod
    def from_csv(cls, path: str | Path, *, closed_weekdays: Optional[Iterable[int]] = None) -> "MarketCalendar":
        """Load market_calendar.csv.

        Accepts common column conventions:
          - date (ISO YYYY-MM-DD)
          - is_open / status ("open" | "closed" | "holiday" | "true" | "false" | "1" | "0")
          - reason / holiday_name (optional)
        """
        csv_path = Path(path)
        if not csv_path.exists():
            raise FileNotFoundError(f"market_calendar.csv not found at {csv_path}")

        closed: Set[date] = set()
        opened: Set[date] = set()
        reasons: Dict[date, str] = {}

        with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            for row in reader:
                raw_date = (row.get("date") or row.get("trading_date") or "").strip()
                if not raw_date:
                    continue
                d = date.fromisoformat(raw_date)
                raw_open = str(row.get("is_open") or row.get("status") or "").strip().lower()
                reason = (row.get("reason") or row.get("holiday_name") or row.get("notes") or "").strip()
                if raw_open in {"0", "false", "no", "closed", "holiday"}:
                    closed.add(d)
                    if reason:
                        reasons[d] = reason
                elif raw_open in {"1", "true", "yes", "open", "trading"}:
                    opened.add(d)
        return cls(
            closed_dates=closed,
            holiday_reasons=reasons,
            closed_weekdays=closed_weekdays,
            explicit_open_dates=opened,
        )


@dataclass(frozen=True)
class FreshnessResult:
    """Trading-day freshness status for one mandi quote."""

    price_date: date
    dispatch_date: date
    trading_day_gap: int
    tier: FreshnessTier
    holiday_closed_dates: Tuple[date, ...]
    reporting_gap_dates: Tuple[date, ...]
    is_fresh: bool
    is_aging: bool
    is_stale: bool


@dataclass(frozen=True)
class V80Result:
    """V80 volatility reserve computed from trailing 14-day jumps."""

    available: bool
    value: Optional[float]  # None when unavailable — NEVER 0
    sample_count: int
    required_min_jumps: int
    window_days: int
    percentile: float
    status_message: str
    jumps: Tuple[float, ...] = ()


@dataclass(frozen=True)
class TrendResult:
    """7-day trailing trend (always labeled historical)."""

    status: str  # "Rising" | "Stable" | "Falling" | "Unavailable"
    trend_pct: Optional[float]
    median_last7: Optional[float]
    median_prev7: Optional[float]
    valid_days_last7: int
    valid_days_prev7: int
    is_historical: bool = True
    label: str = "historical"


@dataclass(frozen=True)
class PairedWinRateResult:
    """Paired-day win rate over up to last 30 common trading days."""

    win_rate: Optional[float]
    wins: int
    total_paired_days: int
    limited_history: bool
    window_days: int = PAIRED_WINDOW_DAYS
    margin_threshold_rs: float = PAIRED_WIN_MARGIN_RS
    status: str = "ok"


def _is_valid_price(val: object) -> bool:
    if val is None:
        return False
    try:
        num = float(val)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return False
    return math.isfinite(num) and num > 0.0


def _percentile_linear(values: Sequence[float], q: float) -> float:
    """Pure-Python linear-interpolation percentile (matches numpy.percentile default)."""
    if not values:
        raise ValueError("values must not be empty")
    if not (0.0 <= q <= 1.0):
        raise ValueError(f"q must be in [0, 1], got {q}")
    ordered = sorted(values)
    if len(ordered) == 1:
        return float(ordered[0])
    pos = q * (len(ordered) - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return float(ordered[lo])
    frac = pos - lo
    return float(ordered[lo] + frac * (ordered[hi] - ordered[lo]))


def classify_freshness_tier(trading_day_gap: int) -> FreshnessTier:
    """Fresh (0-1 trading days), Aging (2), Old/Stale (3+)."""
    if trading_day_gap < 0:
        raise ValueError(f"trading_day_gap must be >= 0, got {trading_day_gap}")
    if trading_day_gap <= 1:
        return FreshnessTier.FRESH
    if trading_day_gap == 2:
        return FreshnessTier.AGING
    return FreshnessTier.STALE


def compute_freshness(
    price_date: date,
    dispatch_date: date,
    calendar: Optional[MarketCalendar] = None,
    *,
    available_mandi_dates: Optional[Iterable[date]] = None,
) -> FreshnessResult:
    """Compute calendar-aware trading-day gap G, distinguishing holidays from reporting gaps."""
    cal = calendar or MarketCalendar()
    open_days = cal.trading_days_between(price_date, dispatch_date)
    holiday_days = cal.holiday_days_between(price_date, dispatch_date)
    gap = len(open_days)
    tier = classify_freshness_tier(gap)

    # Reporting gaps: calendar-open days strictly before dispatch_date where mandi had no row
    reporting_gaps: List[date] = []
    if available_mandi_dates is not None:
        present = set(available_mandi_dates)
        reporting_gaps = [d for d in open_days if d < dispatch_date and d not in present]

    return FreshnessResult(
        price_date=price_date,
        dispatch_date=dispatch_date,
        trading_day_gap=gap,
        tier=tier,
        holiday_closed_dates=tuple(holiday_days),
        reporting_gap_dates=tuple(reporting_gaps),
        is_fresh=(tier == FreshnessTier.FRESH),
        is_aging=(tier == FreshnessTier.AGING),
        is_stale=(tier == FreshnessTier.STALE),
    )


def compute_daily_jumps(
    price_history: Dict[date, float],
    *,
    as_of_date: date,
    window_days: int = V80_WINDOW_DAYS,
    calendar: Optional[MarketCalendar] = None,
) -> List[float]:
    """Compute J_i = abs(modal_i - modal_(i-1)) across consecutive valid trading days.

    Strictly ignores any date > as_of_date (anti-lookahead).
    """
    cal = calendar or MarketCalendar()
    window_open_days = cal.prior_trading_days(as_of_date, window_days)
    if len(window_open_days) < 2:
        return []

    jumps: List[float] = []
    for prev_day, curr_day in zip(window_open_days[:-1], window_open_days[1:]):
        prev_price = price_history.get(prev_day)
        curr_price = price_history.get(curr_day)
        if _is_valid_price(prev_price) and _is_valid_price(curr_price):
            jumps.append(abs(float(curr_price) - float(prev_price)))
    return jumps


def compute_v80(
    price_history: Dict[date, float],
    *,
    as_of_date: date,
    window_days: int = V80_WINDOW_DAYS,
    min_jumps: int = V80_MIN_JUMPS,
    percentile: float = V80_PERCENTILE,
    calendar: Optional[MarketCalendar] = None,
) -> V80Result:
    """Compute V80 volatility reserve over trailing 14 trading days.

    Requires >= 7 valid jumps; otherwise returns available=False, value=None (never 0).
    """
    restricted = {d: p for d, p in price_history.items() if d <= as_of_date and _is_valid_price(p)}
    jumps = compute_daily_jumps(
        restricted,
        as_of_date=as_of_date,
        window_days=window_days,
        calendar=calendar,
    )
    n = len(jumps)
    if n < min_jumps:
        return V80Result(
            available=False,
            value=None,
            sample_count=n,
            required_min_jumps=min_jumps,
            window_days=window_days,
            percentile=percentile,
            status_message=V80_UNAVAILABLE_MSG,
            jumps=tuple(jumps),
        )
    v80_val = _percentile_linear(jumps, percentile)
    return V80Result(
        available=True,
        value=v80_val,
        sample_count=n,
        required_min_jumps=min_jumps,
        window_days=window_days,
        percentile=percentile,
        status_message=f"V80 computed from {n} trailing daily jumps",
        jumps=tuple(jumps),
    )


def compute_v80_buffer(
    quantity_qtl: float,
    spoilage_rate: float,
    trading_day_gap: int,
    v80: V80Result,
) -> Optional[float]:
    """Compute V80 buffer: B = Q * (1 - s) * max(0, G - 1) * V80.

    - Fresh (G <= 1): returns 0.0 (no aging risk buffer needed).
    - Aging (G == 2) or older: returns None if V80 is unavailable (NEVER substitutes 0).
    """
    if quantity_qtl < 0:
        raise ValueError(f"quantity_qtl must be >= 0, got {quantity_qtl}")
    if not (0.0 <= spoilage_rate < 1.0):
        raise ValueError(f"spoilage_rate must be in [0, 1), got {spoilage_rate}")
    gap_factor = max(0, trading_day_gap - 1)
    if gap_factor == 0:
        return 0.0
    if not v80.available or v80.value is None:
        return None
    return quantity_qtl * (1.0 - spoilage_rate) * gap_factor * v80.value


def compute_trailing_trend(
    price_history: Dict[date, float],
    *,
    as_of_date: date,
    window_days: int = TREND_WINDOW_DAYS,
    min_valid_days: int = TREND_MIN_VALID_DAYS,
    calendar: Optional[MarketCalendar] = None,
) -> TrendResult:
    """Compute 7-day trailing trend (labeled historical).

    Trend% = (Median_last7 - Median_prev7) / Median_prev7 * 100
    Min 5 valid days per window.
    > +2% Rising; -2% to +2% Stable; < -2% Falling.
    Strictly ignores any date > as_of_date (anti-lookahead).
    """
    cal = calendar or MarketCalendar()
    days_14 = cal.prior_trading_days(as_of_date, window_days * 2)
    prev7_days = days_14[:-window_days] if len(days_14) > window_days else []
    last7_days = days_14[-window_days:]

    prev_vals = [float(price_history[d]) for d in prev7_days if d <= as_of_date and _is_valid_price(price_history.get(d))]
    last_vals = [float(price_history[d]) for d in last7_days if d <= as_of_date and _is_valid_price(price_history.get(d))]

    if len(prev_vals) < min_valid_days or len(last_vals) < min_valid_days:
        return TrendResult(
            status="Unavailable",
            trend_pct=None,
            median_last7=statistics.median(last_vals) if last_vals else None,
            median_prev7=statistics.median(prev_vals) if prev_vals else None,
            valid_days_last7=len(last_vals),
            valid_days_prev7=len(prev_vals),
        )

    med_prev = float(statistics.median(prev_vals))
    med_last = float(statistics.median(last_vals))
    if med_prev <= 0.0:
        return TrendResult(
            status="Unavailable",
            trend_pct=None,
            median_last7=med_last,
            median_prev7=med_prev,
            valid_days_last7=len(last_vals),
            valid_days_prev7=len(prev_vals),
        )

    pct = ((med_last - med_prev) / med_prev) * 100.0
    if pct > TREND_RISING_THRESHOLD_PCT:
        status = "Rising"
    elif pct < TREND_FALLING_THRESHOLD_PCT:
        status = "Falling"
    else:
        status = "Stable"

    return TrendResult(
        status=status,
        trend_pct=pct,
        median_last7=med_last,
        median_prev7=med_prev,
        valid_days_last7=len(last_vals),
        valid_days_prev7=len(prev_vals),
    )


def compute_paired_win_rate(
    best_cash_by_date: Dict[date, float],
    runner_up_cash_by_date: Dict[date, float],
    *,
    as_of_date: date,
    window_days: int = PAIRED_WINDOW_DAYS,
    margin_threshold_rs: float = PAIRED_WIN_MARGIN_RS,
    min_days_for_clear: int = PAIRED_MIN_DAYS_FOR_CLEAR,
) -> PairedWinRateResult:
    """Compute paired win-rate W over last 30 common trading days strictly <= as_of_date.

    W = (paired days where Best beat Runner-Up by > Rs. 500) / (total paired days).
    """
    common_dates = sorted(
        d
        for d in set(best_cash_by_date.keys()).intersection(runner_up_cash_by_date.keys())
        if d <= as_of_date
        and math.isfinite(best_cash_by_date[d])
        and math.isfinite(runner_up_cash_by_date[d])
    )
    recent_common = common_dates[-window_days:]
    total = len(recent_common)
    if total == 0:
        return PairedWinRateResult(
            win_rate=None,
            wins=0,
            total_paired_days=0,
            limited_history=True,
            window_days=window_days,
            margin_threshold_rs=margin_threshold_rs,
            status="insufficient_history",
        )

    wins = sum(
        1
        for d in recent_common
        if (best_cash_by_date[d] - runner_up_cash_by_date[d]) > margin_threshold_rs
    )
    win_rate = wins / total
    limited = total < min_days_for_clear
    return PairedWinRateResult(
        win_rate=win_rate,
        wins=wins,
        total_paired_days=total,
        limited_history=limited,
        window_days=window_days,
        margin_threshold_rs=margin_threshold_rs,
        status="limited_history" if limited else "ok",
    )


def compute_paired_win_rate_from_prices(
    best_prices_by_date: Dict[date, float],
    runner_up_prices_by_date: Dict[date, float],
    *,
    as_of_date: date,
    cash_fn_best,
    cash_fn_runner_up,
    window_days: int = PAIRED_WINDOW_DAYS,
    margin_threshold_rs: float = PAIRED_WIN_MARGIN_RS,
    min_days_for_clear: int = PAIRED_MIN_DAYS_FOR_CLEAR,
) -> PairedWinRateResult:
    """Compute paired win rate from price histories using caller-provided cash calculators."""
    best_cash: Dict[date, float] = {}
    runner_cash: Dict[date, float] = {}
    common = sorted(
        d
        for d in set(best_prices_by_date.keys()).intersection(runner_up_prices_by_date.keys())
        if d <= as_of_date
        and _is_valid_price(best_prices_by_date.get(d))
        and _is_valid_price(runner_up_prices_by_date.get(d))
    )
    for d in common[-window_days:]:
        best_cash[d] = float(cash_fn_best(float(best_prices_by_date[d])))
        runner_cash[d] = float(cash_fn_runner_up(float(runner_up_prices_by_date[d])))

    return compute_paired_win_rate(
        best_cash,
        runner_cash,
        as_of_date=as_of_date,
        window_days=window_days,
        margin_threshold_rs=margin_threshold_rs,
        min_days_for_clear=min_days_for_clear,
    )
