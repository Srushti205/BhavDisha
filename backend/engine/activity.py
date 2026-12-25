"""Pillar 5: Lightweight Market Activity & Arrivals Indicator.

Pure Python, zero web imports. Implements locked formula from BhavDisha Spec Section 4.4:
  ArrivalChange% = (MedianArrivals_last7 - MedianArrivals_prev7) / MedianArrivals_prev7 * 100
  (min 5 valid days per window)
  > +10%          -> "Increasing"
  < -10%          -> "Decreasing"
  -10% to +10%    -> "Relatively Stable"
  Missing tonnage -> "Arrival data unavailable" (NEVER invents synthetic demand)
"""

from __future__ import annotations

import math
import statistics
from dataclasses import dataclass
from datetime import date
from typing import Dict, Optional

from backend.engine.freshness import MarketCalendar

ARRIVALS_WINDOW_DAYS: int = 7
ARRIVALS_MIN_VALID_DAYS: int = 5
ARRIVALS_INCREASING_PCT: float = 10.0
ARRIVALS_DECREASING_PCT: float = -10.0
ARRIVALS_UNAVAILABLE_STATUS: str = "Arrival data unavailable"


@dataclass(frozen=True)
class ArrivalsResult:
    """Market arrival tonnage indicator (never synthetic)."""

    status: str  # "Increasing" | "Decreasing" | "Relatively Stable" | "Arrival data unavailable"
    change_pct: Optional[float]
    median_last7: Optional[float]
    median_prev7: Optional[float]
    valid_days_last7: int
    valid_days_prev7: int
    has_missing_tonnage: bool
    is_synthetic: bool = False


def _parse_valid_tonnage(value: object) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, str) and not value.strip():
        return None
    try:
        num = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    if not math.isfinite(num) or num < 0.0:
        return None
    return num


def compute_arrivals_indicator(
    arrivals_by_date: Dict[date, Optional[float]],
    *,
    as_of_date: date,
    window_days: int = ARRIVALS_WINDOW_DAYS,
    min_valid_days: int = ARRIVALS_MIN_VALID_DAYS,
    calendar: Optional[MarketCalendar] = None,
) -> ArrivalsResult:
    """Compute arrival tonnage change strictly using records <= as_of_date.

    Returns "Arrival data unavailable" when arrival tonnage is missing or insufficient.
    """
    if not arrivals_by_date:
        return ArrivalsResult(
            status=ARRIVALS_UNAVAILABLE_STATUS,
            change_pct=None,
            median_last7=None,
            median_prev7=None,
            valid_days_last7=0,
            valid_days_prev7=0,
            has_missing_tonnage=True,
        )

    cal = calendar or MarketCalendar()
    days_14 = cal.prior_trading_days(as_of_date, window_days * 2)
    prev7_days = days_14[:-window_days] if len(days_14) > window_days else []
    last7_days = days_14[-window_days:]

    prev_vals = []
    last_vals = []
    missing = False

    for d in prev7_days:
        parsed = _parse_valid_tonnage(arrivals_by_date.get(d)) if d <= as_of_date else None
        if parsed is None:
            missing = True
        else:
            prev_vals.append(parsed)

    for d in last7_days:
        parsed = _parse_valid_tonnage(arrivals_by_date.get(d)) if d <= as_of_date else None
        if parsed is None:
            missing = True
        else:
            last_vals.append(parsed)

    if len(prev_vals) < min_valid_days or len(last_vals) < min_valid_days:
        return ArrivalsResult(
            status=ARRIVALS_UNAVAILABLE_STATUS,
            change_pct=None,
            median_last7=float(statistics.median(last_vals)) if last_vals else None,
            median_prev7=float(statistics.median(prev_vals)) if prev_vals else None,
            valid_days_last7=len(last_vals),
            valid_days_prev7=len(prev_vals),
            has_missing_tonnage=True,
        )

    med_prev = float(statistics.median(prev_vals))
    med_last = float(statistics.median(last_vals))
    if med_prev <= 0.0:
        return ArrivalsResult(
            status=ARRIVALS_UNAVAILABLE_STATUS,
            change_pct=None,
            median_last7=med_last,
            median_prev7=med_prev,
            valid_days_last7=len(last_vals),
            valid_days_prev7=len(prev_vals),
            has_missing_tonnage=True,
        )

    pct = ((med_last - med_prev) / med_prev) * 100.0
    if pct > ARRIVALS_INCREASING_PCT:
        status = "Increasing"
    elif pct < ARRIVALS_DECREASING_PCT:
        status = "Decreasing"
    else:
        status = "Relatively Stable"

    return ArrivalsResult(
        status=status,
        change_pct=pct,
        median_last7=med_last,
        median_prev7=med_prev,
        valid_days_last7=len(last_vals),
        valid_days_prev7=len(prev_vals),
        has_missing_tonnage=missing,
    )
