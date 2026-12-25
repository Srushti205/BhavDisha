"""Pillar 4/6/7: Four-Gate Honest Verdict Engine, Marathi Templates, Audit & Presets.

Pure Python, zero web imports. Implements BhavDisha Spec Sections 3.2, 4.4, 4.5, 4.6, 5.8:
  Strict 4-Gate Order:
    Gate 1 (Variety Match):          Mismatch or Unknown -> Excluded / Blocked
    Gate 2 (Freshness & Aging V80):  Leader or runner-up Old/Stale (G > 2) -> Call Mandi Before Leaving
                                     Aging Leader (G = 2) with unavailable V80 -> Call Mandi Before Leaving
    Gate 3 (Profit Lead Size):       Gap (or Gap_eff for Aging leader) <= M -> Too Close to Call
                                     where M = max(Rs. 500, 2% * BestCash)
    Gate 4 (Paired Win-Rate):        < 20 paired days -> Likely Winner (Limited History)
                                     W > 65%          -> Clear Winner
                                     55% <= W <= 65%  -> Likely Winner (Some Risk)
                                     W < 55%          -> Too Close to Call (Unstable History)
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, timedelta
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from backend.engine.activity import (
    ARRIVALS_UNAVAILABLE_STATUS,
    ArrivalsResult,
    compute_arrivals_indicator,
)
from backend.engine.cash import (
    DEFAULT_ADAT_RATE,
    DEFAULT_HAMALI_PER_QTL,
    DEFAULT_MIN_LEAD_ABS_RS,
    DEFAULT_MIN_LEAD_PCT,
    DEFAULT_RATE_PER_KM,
    DEFAULT_SPOILAGE_BY_CROP,
    DEFAULT_TOLAI_PER_QTL,
    DEFAULT_VEHICLE_CAPACITY_QTL,
    LASALGAON_ONION_ADAT_RATE,
    CashBreakdown,
    FreightComparison,
    MinLoadResult,
    check_vehicle_capacity,
    compare_freight_modes,
    compute_break_even_price,
    compute_extra_profit_per_qtl,
    compute_min_load,
    compute_net_cash,
    resolve_freight_cost,
)
from backend.engine.freshness import (
    PAIRED_MIN_DAYS_FOR_CLEAR,
    PAIRED_WIN_MARGIN_RS,
    FreshnessResult,
    FreshnessTier,
    MarketCalendar,
    PairedWinRateResult,
    TrendResult,
    V80Result,
    compute_freshness,
    compute_paired_win_rate_from_prices,
    compute_trailing_trend,
    compute_v80,
    compute_v80_buffer,
)
from backend.engine.variety_gate import (
    AliasRule,
    VarietyMatchResult,
    VarietyState,
    match_variety,
)

# Locked Gate 3 & Gate 4 thresholds (Spec Section 4.4 & 4.5)
CLEAR_WIN_RATE_THRESHOLD: float = 0.65
LIKELY_WIN_RATE_LOW: float = 0.55

# Default path to Member 4's standalone Marathi template file (never written by Member 2)
DEFAULT_MARATHI_TEMPLATES_PATH = Path(__file__).resolve().parents[1] / "data" / "marathi_templates.json"

# Every Marathi template key referenced by the decision engine (verified in pytest)
REQUIRED_MARATHI_TEMPLATE_KEYS: Tuple[str, ...] = (
    "verdict_clear_winner",
    "verdict_likely_winner_limited_history",
    "verdict_likely_winner_some_risk",
    "verdict_too_close_lead",
    "verdict_too_close_unstable_history",
    "verdict_call_mandi_stale",
    "verdict_call_mandi_aging_no_v80",
    "verdict_call_mandi_no_eligible",
    "blocked_variety_mismatch",
    "blocked_variety_unknown",
    "alert_break_even",
    "alert_capacity_warning",
    "alert_unverified_commission",
    "alert_variety_gate_off",
    "alert_stale_data",
    "alert_aging_v80_applied",
    "alert_close_match_lower_confidence",
    "alert_holiday_gap_fresh",
    "private_buyer_better",
    "private_buyer_worse",
    "private_buyer_tie",
)


class VerdictType(str, Enum):
    """Locked top-level verdict types (Spec Section 1.2 & 4.5)."""

    CLEAR_WINNER = "Clear Winner"
    LIKELY_WINNER = "Likely Winner"
    TOO_CLOSE_TO_CALL = "Too Close to Call"
    CALL_MANDI_BEFORE_LEAVING = "Call Mandi Before Leaving"


@dataclass(frozen=True)
class MandiQuoteInput:
    """Input snapshot + optional trailing history for one mandi."""

    mandi_id: str
    mandi_name: str
    commodity: str
    variety: Optional[str]
    modal_price: float
    price_date: date
    one_way_km: float
    unit: str = "rs_per_qtl"
    fetched_at: Optional[str] = None
    provenance: str = "Demo"  # "Live" | "Cached" | "Demo"
    commission_rate: float = DEFAULT_ADAT_RATE
    commission_verified: bool = False
    commission_source: Optional[str] = None
    hamali_per_qtl: float = DEFAULT_HAMALI_PER_QTL
    tolai_per_qtl: float = DEFAULT_TOLAI_PER_QTL
    transporter_quote: Optional[float] = None
    price_history: Dict[date, float] = field(default_factory=dict)
    arrivals_history: Dict[date, Optional[float]] = field(default_factory=dict)
    available_dates: Optional[Sequence[date]] = None


@dataclass(frozen=True)
class ComparisonRequest:
    """Structured input for evaluate_comparison()."""

    crop: str
    variety: str
    quantity_qtl: float
    dispatch_date: date
    mandis: Sequence[MandiQuoteInput]
    origin: str = "Dindori (Nashik)"
    target_unit: str = "rs_per_qtl"
    vehicle_capacity_qtl: float = DEFAULT_VEHICLE_CAPACITY_QTL
    spoilage_rate: Optional[float] = None
    rate_per_km: float = DEFAULT_RATE_PER_KM
    round_trip: bool = True
    freight_mode: str = "whole_truck"  # "whole_truck" | "per_quintal"
    avg_freight_per_qtl_by_mandi: Optional[Dict[str, float]] = None
    private_buyer_offer_per_qtl: Optional[float] = None
    variety_gate_enabled: bool = True
    freshness_gate_enabled: bool = True
    abstention_gates_enabled: bool = True
    calendar: Optional[MarketCalendar] = None
    alias_rules: Optional[Sequence[AliasRule]] = None
    marathi_templates: Optional[Dict[str, str]] = None


@dataclass(frozen=True)
class GateLog:
    """Audit entry for a single decision gate."""

    gate_number: int
    gate_name: str
    status: str  # "PASS" | "FAIL" | "ABSTAIN" | "SKIPPED" | "FILTERED"
    detail: str
    metrics: Dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class PrivateBuyerComparison:
    """Pillar 7: Benchmark of farm-gate private buyer offer vs. best APMC net cash."""

    offer_price_per_qtl: float
    quantity_qtl: float
    private_buyer_gross_rs: float
    private_buyer_net_rs: float
    best_apmc_mandi_id: Optional[str]
    best_apmc_mandi_name: Optional[str]
    best_apmc_net_rs: Optional[float]
    diff_private_minus_apmc_rs: Optional[float]
    better_option: str  # "private_buyer" | "apmc" | "tie" | "unavailable"
    break_even_offer_per_qtl: Optional[float]
    marathi_key: str


@dataclass(frozen=True)
class EvaluatedMandi:
    """Full cash, variety, freshness, trend, arrivals, and audit record for one mandi."""

    mandi_id: str
    mandi_name: str
    provenance: str
    price_date: date
    fetched_at: Optional[str]
    one_way_km: float
    commission_rate: float
    commission_verified: bool
    commission_source: Optional[str]
    variety_match: VarietyMatchResult
    freshness: FreshnessResult
    v80: V80Result
    v80_buffer_rs: Optional[float]
    trend_7d: TrendResult
    arrivals: ArrivalsResult
    cash: Optional[CashBreakdown]
    freight_comparison: Optional[FreightComparison]
    break_even_price_vs_leader: Optional[float] = None
    diff_vs_leader_rs: Optional[float] = None
    min_load_vs_leader: Optional[MinLoadResult] = None
    rank: Optional[int] = None


@dataclass(frozen=True)
class RenderedTemplate:
    """Marathi template lookup outcome without inventing unreviewed strings."""

    template_key: str
    text: Optional[str]
    template_found: bool
    params: Dict[str, Any]


@dataclass(frozen=True)
class ComparisonResult:
    """Complete output of evaluate_comparison() — Farmer View + Judge Audit Mode."""

    verdict: VerdictType
    verdict_sublabel: Optional[str]
    verdict_label_full: str
    recommended_mandi_id: Optional[str]
    recommended_mandi_name: Optional[str]
    recommended_net_cash_rs: Optional[float]
    runner_up_mandi_id: Optional[str]
    runner_up_mandi_name: Optional[str]
    runner_up_net_cash_rs: Optional[float]
    raw_gap_rs: Optional[float]
    effective_gap_rs: Optional[float]
    v80_buffer_applied_rs: Optional[float]
    min_profit_lead_m_rs: Optional[float]
    paired_win_rate: Optional[PairedWinRateResult]
    is_abstained: bool
    lower_confidence_flags: Tuple[str, ...]
    warning_keys: Tuple[str, ...]
    capacity_check: Dict[str, Any]
    eligible_mandis: Tuple[EvaluatedMandi, ...]
    blocked_mandis: Tuple[EvaluatedMandi, ...]
    gate_logs: Tuple[GateLog, ...]
    private_buyer_comparison: Optional[PrivateBuyerComparison]
    marathi_verdict: RenderedTemplate
    marathi_alerts: Tuple[RenderedTemplate, ...]
    audit_metadata: Dict[str, Any]


# --- Marathi Template Integration (owned by Member 4; read-only here) ---

def load_marathi_templates(path: Optional[str | Path] = None) -> Dict[str, str]:
    """Load backend/data/marathi_templates.json if present; return {} if unavailable."""
    target = Path(path) if path is not None else DEFAULT_MARATHI_TEMPLATES_PATH
    if not target.exists():
        return {}
    with target.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"marathi_templates.json must be a JSON object, got {type(data).__name__}")
    return {str(k): str(v) for k, v in data.items()}


def validate_marathi_templates(
    templates: Dict[str, str],
    required_keys: Sequence[str] = REQUIRED_MARATHI_TEMPLATE_KEYS,
) -> List[str]:
    """Return list of missing or blank required Marathi template keys."""
    missing: List[str] = []
    for key in required_keys:
        val = templates.get(key)
        if not isinstance(val, str) or not val.strip():
            missing.append(key)
    return missing


def render_marathi_template(
    key: str,
    templates: Optional[Dict[str, str]],
    **params: Any,
) -> RenderedTemplate:
    """Format a Marathi template by key without raising if Member 4's file is absent."""
    if not templates or key not in templates or not str(templates[key]).strip():
        return RenderedTemplate(
            template_key=key,
            text=None,
            template_found=False,
            params=dict(params),
        )
    template_str = templates[key]
    try:
        rendered = template_str.format(**params)
    except KeyError:
        rendered = template_str
    return RenderedTemplate(
        template_key=key,
        text=rendered,
        template_found=True,
        params=dict(params),
    )


def compute_min_profit_lead(
    best_cash: float,
    *,
    min_lead_abs_rs: float = DEFAULT_MIN_LEAD_ABS_RS,
    min_lead_pct: float = DEFAULT_MIN_LEAD_PCT,
) -> float:
    """Gate 3 formula: M = max(Rs. 500, 2% * BestCash)."""
    return max(min_lead_abs_rs, min_lead_pct * best_cash)


def compare_private_buyer(
    offer_price_per_qtl: float,
    quantity_qtl: float,
    best_apmc_net_rs: Optional[float],
    *,
    best_apmc_mandi_id: Optional[str] = None,
    best_apmc_mandi_name: Optional[str] = None,
    farm_spoilage_rate: float = 0.0,
    farm_commission_rate: float = 0.0,
    farm_handling_per_qtl: float = 0.0,
    farm_transport_cost: float = 0.0,
) -> PrivateBuyerComparison:
    """Benchmark a private buyer's farm-gate offer against the best APMC net cash."""
    if offer_price_per_qtl < 0 or quantity_qtl <= 0:
        raise ValueError("offer_price_per_qtl must be >= 0 and quantity_qtl must be > 0")
    breakdown = compute_net_cash(
        quantity_qtl=quantity_qtl,
        modal_price=offer_price_per_qtl,
        truck_cost=farm_transport_cost,
        spoilage_rate=farm_spoilage_rate,
        commission_rate=farm_commission_rate,
        hamali_per_qtl=farm_handling_per_qtl,
        tolai_per_qtl=0.0,
        freight_basis="farm_gate",
    )
    if best_apmc_net_rs is None:
        return PrivateBuyerComparison(
            offer_price_per_qtl=offer_price_per_qtl,
            quantity_qtl=quantity_qtl,
            private_buyer_gross_rs=breakdown.headline_gross_rs,
            private_buyer_net_rs=breakdown.net_cash_rs,
            best_apmc_mandi_id=best_apmc_mandi_id,
            best_apmc_mandi_name=best_apmc_mandi_name,
            best_apmc_net_rs=None,
            diff_private_minus_apmc_rs=None,
            better_option="unavailable",
            break_even_offer_per_qtl=None,
            marathi_key="private_buyer_tie",
        )

    diff = breakdown.net_cash_rs - best_apmc_net_rs
    be_offer = compute_break_even_price(
        target_cash=best_apmc_net_rs,
        quantity_qtl=quantity_qtl,
        truck_cost=farm_transport_cost,
        spoilage_rate=farm_spoilage_rate,
        commission_rate=farm_commission_rate,
        hamali_per_qtl=farm_handling_per_qtl,
        tolai_per_qtl=0.0,
    )
    if abs(diff) < 1e-9:
        better = "tie"
        key = "private_buyer_tie"
    elif diff > 0:
        better = "private_buyer"
        key = "private_buyer_better"
    else:
        better = "apmc"
        key = "private_buyer_worse"

    return PrivateBuyerComparison(
        offer_price_per_qtl=offer_price_per_qtl,
        quantity_qtl=quantity_qtl,
        private_buyer_gross_rs=breakdown.headline_gross_rs,
        private_buyer_net_rs=breakdown.net_cash_rs,
        best_apmc_mandi_id=best_apmc_mandi_id,
        best_apmc_mandi_name=best_apmc_mandi_name,
        best_apmc_net_rs=best_apmc_net_rs,
        diff_private_minus_apmc_rs=diff,
        better_option=better,
        break_even_offer_per_qtl=be_offer,
        marathi_key=key,
    )


def _format_verdict_label(verdict: VerdictType, sublabel: Optional[str]) -> str:
    if sublabel:
        return f"{verdict.value} ({sublabel})"
    return verdict.value


def evaluate_comparison(request: ComparisonRequest) -> ComparisonResult:
    """Run the full deterministic BhavDisha 4-gate comparison pipeline."""
    spoilage_rate = (
        request.spoilage_rate
        if request.spoilage_rate is not None
        else DEFAULT_SPOILAGE_BY_CROP.get(request.crop.strip().lower(), DEFAULT_SPOILAGE_BY_CROP["onion"])
    )
    cal = request.calendar or MarketCalendar()
    templates = (
        request.marathi_templates
        if request.marathi_templates is not None
        else load_marathi_templates()
    )
    capacity_info = check_vehicle_capacity(request.quantity_qtl, request.vehicle_capacity_qtl)

    gate_logs: List[GateLog] = []
    warning_keys: List[str] = []
    lower_conf_flags: List[str] = []
    marathi_alerts: List[RenderedTemplate] = []

    if capacity_info["exceeds_capacity"]:
        warning_keys.append("alert_capacity_warning")
        marathi_alerts.append(
            render_marathi_template(
                "alert_capacity_warning",
                templates,
                qty=request.quantity_qtl,
                capacity=request.vehicle_capacity_qtl,
            )
        )

    if not request.variety_gate_enabled:
        warning_keys.append("alert_variety_gate_off")
        lower_conf_flags.append("variety_gate_disabled")
        marathi_alerts.append(render_marathi_template("alert_variety_gate_off", templates))

    eligible_evals: List[EvaluatedMandi] = []
    blocked_evals: List[EvaluatedMandi] = []

    # --- Per-mandi evaluation: Gate 1, Freshness/V80, Trend, Arrivals, Cash ---
    for m in request.mandis:
        vmatch = match_variety(
            target_commodity=request.crop,
            target_variety=request.variety,
            raw_commodity=m.commodity,
            raw_variety=m.variety,
            target_unit=request.target_unit,
            raw_unit=m.unit,
            alias_rules=request.alias_rules,
            gate_enabled=request.variety_gate_enabled,
        )

        # Restrict history strictly to <= m.price_date (never after price_date / future leakage)
        strict_as_of = min(m.price_date, request.dispatch_date)
        hist_dates = m.available_dates if m.available_dates is not None else (
            list(m.price_history.keys()) if m.price_history else None
        )
        fresh = compute_freshness(
            m.price_date,
            request.dispatch_date,
            calendar=cal,
            available_mandi_dates=hist_dates,
        )
        v80 = compute_v80(
            m.price_history,
            as_of_date=strict_as_of,
            calendar=cal,
        )
        v80_buf = compute_v80_buffer(
            request.quantity_qtl,
            spoilage_rate,
            fresh.trading_day_gap,
            v80,
        )
        trend = compute_trailing_trend(
            m.price_history,
            as_of_date=strict_as_of,
            calendar=cal,
        )
        arrivals = (
            compute_arrivals_indicator(
                m.arrivals_history,
                as_of_date=strict_as_of,
                calendar=cal,
            )
            if m.arrivals_history
            else ArrivalsResult(
                status=ARRIVALS_UNAVAILABLE_STATUS,
                change_pct=None,
                median_last7=None,
                median_prev7=None,
                valid_days_last7=0,
                valid_days_prev7=0,
                has_missing_tonnage=True,
            )
        )

        # Whole-truck cost (always computed for side-by-side comparison)
        whole_t, _ = resolve_freight_cost(
            m.one_way_km,
            quantity_qtl=request.quantity_qtl,
            transporter_quote=m.transporter_quote,
            rate_per_km=request.rate_per_km,
            round_trip=request.round_trip,
            freight_mode="whole_truck",
            reference_capacity_qtl=request.vehicle_capacity_qtl,
        )
        avg_pq = (
            request.avg_freight_per_qtl_by_mandi.get(m.mandi_id)
            if request.avg_freight_per_qtl_by_mandi
            else None
        )
        active_t, active_basis = resolve_freight_cost(
            m.one_way_km,
            quantity_qtl=request.quantity_qtl,
            transporter_quote=m.transporter_quote,
            rate_per_km=request.rate_per_km,
            round_trip=request.round_trip,
            freight_mode=request.freight_mode,
            avg_freight_per_qtl=avg_pq,
            reference_capacity_qtl=request.vehicle_capacity_qtl,
        )
        f_comp = compare_freight_modes(
            request.quantity_qtl,
            whole_t,
            avg_freight_per_qtl=avg_pq,
            reference_capacity_qtl=request.vehicle_capacity_qtl,
        )

        cash_bd = compute_net_cash(
            quantity_qtl=request.quantity_qtl,
            modal_price=m.modal_price,
            truck_cost=active_t,
            spoilage_rate=spoilage_rate,
            commission_rate=m.commission_rate,
            hamali_per_qtl=m.hamali_per_qtl,
            tolai_per_qtl=m.tolai_per_qtl,
            freight_mode=request.freight_mode,
            round_trip=request.round_trip,
            freight_basis=active_basis,
        )

        evaluated = EvaluatedMandi(
            mandi_id=m.mandi_id,
            mandi_name=m.mandi_name,
            provenance=m.provenance,
            price_date=m.price_date,
            fetched_at=m.fetched_at,
            one_way_km=m.one_way_km,
            commission_rate=m.commission_rate,
            commission_verified=m.commission_verified,
            commission_source=m.commission_source,
            variety_match=vmatch,
            freshness=fresh,
            v80=v80,
            v80_buffer_rs=v80_buf,
            trend_7d=trend,
            arrivals=arrivals,
            cash=cash_bd,
            freight_comparison=f_comp,
        )

        if vmatch.eligible:
            if vmatch.lower_confidence and vmatch.state == VarietyState.CLOSE_MATCH:
                lower_conf_flags.append(f"close_match:{m.mandi_id}")
                warning_keys.append("alert_close_match_lower_confidence")
                marathi_alerts.append(
                    render_marathi_template(
                        "alert_close_match_lower_confidence",
                        templates,
                        mandi=m.mandi_name,
                        raw_variety=m.variety or "",
                    )
                )
            eligible_evals.append(evaluated)
        else:
            blocked_evals.append(evaluated)
            bkey = (
                "blocked_variety_mismatch"
                if vmatch.state == VarietyState.MISMATCH
                else "blocked_variety_unknown"
            )
            warning_keys.append(bkey)
            marathi_alerts.append(
                render_marathi_template(
                    bkey,
                    templates,
                    mandi=m.mandi_name,
                    raw_variety=m.variety or "missing",
                    target_variety=request.variety,
                )
            )

    # Gate 1 Log
    if not request.variety_gate_enabled:
        gate_logs.append(
            GateLog(
                gate_number=1,
                gate_name="Variety Match",
                status="SKIPPED",
                detail="Variety Gate OFF — all records allowed for comparison.",
                metrics={"eligible_count": len(eligible_evals), "blocked_count": len(blocked_evals)},
            )
        )
    else:
        gate_logs.append(
            GateLog(
                gate_number=1,
                gate_name="Variety Match",
                status="FILTERED" if blocked_evals else "PASS",
                detail=f"{len(eligible_evals)} eligible, {len(blocked_evals)} blocked.",
                metrics={
                    "eligible_ids": [e.mandi_id for e in eligible_evals],
                    "blocked_ids": [b.mandi_id for b in blocked_evals],
                    "blocked_states": {b.mandi_id: b.variety_match.state.value for b in blocked_evals},
                },
            )
        )

    # Rank eligible by net cash descending
    eligible_evals.sort(key=lambda e: e.cash.net_cash_rs if e.cash else float("-inf"), reverse=True)

    # Enrich leader-relative break-even prices & Q_min values
    ranked_eligible: List[EvaluatedMandi] = []
    if eligible_evals:
        leader = eligible_evals[0]
        assert leader.cash is not None
        leader_cash = leader.cash.net_cash_rs

        for idx, e in enumerate(eligible_evals, start=1):
            assert e.cash is not None
            diff_vs_leader = e.cash.net_cash_rs - leader_cash
            if idx == 1:
                be_price = e.cash.modal_price
                q_min_res = None
            else:
                be_price = compute_break_even_price(
                    target_cash=leader_cash,
                    quantity_qtl=request.quantity_qtl,
                    truck_cost=e.cash.truck_cost_rs,
                    spoilage_rate=e.cash.spoilage_rate,
                    commission_rate=e.cash.commission_rate,
                    hamali_per_qtl=e.cash.hamali_per_qtl,
                    tolai_per_qtl=e.cash.tolai_per_qtl,
                )
                u_val = compute_extra_profit_per_qtl(
                    far_price=e.cash.modal_price,
                    local_price=leader.cash.modal_price,
                    spoilage_far=e.cash.spoilage_rate,
                    spoilage_local=leader.cash.spoilage_rate,
                    commission_far=e.cash.commission_rate,
                    commission_local=leader.cash.commission_rate,
                    hamali_far=e.cash.hamali_per_qtl,
                    tolai_far=e.cash.tolai_per_qtl,
                    hamali_local=leader.cash.hamali_per_qtl,
                    tolai_local=leader.cash.tolai_per_qtl,
                )
                q_min_res = compute_min_load(
                    far_truck_cost=e.cash.truck_cost_rs,
                    local_truck_cost=leader.cash.truck_cost_rs,
                    extra_profit_per_qtl=u_val,
                    vehicle_capacity_qtl=request.vehicle_capacity_qtl,
                )
                if idx == 2 or q_min_res.exceeds_capacity:
                    marathi_alerts.append(
                        render_marathi_template(
                            "alert_break_even",
                            templates,
                            mandi=e.mandi_name,
                            variety=request.variety,
                            break_even=round(be_price),
                        )
                    )

            ranked_eligible.append(
                EvaluatedMandi(
                    mandi_id=e.mandi_id,
                    mandi_name=e.mandi_name,
                    provenance=e.provenance,
                    price_date=e.price_date,
                    fetched_at=e.fetched_at,
                    one_way_km=e.one_way_km,
                    commission_rate=e.commission_rate,
                    commission_verified=e.commission_verified,
                    commission_source=e.commission_source,
                    variety_match=e.variety_match,
                    freshness=e.freshness,
                    v80=e.v80,
                    v80_buffer_rs=e.v80_buffer_rs,
                    trend_7d=e.trend_7d,
                    arrivals=e.arrivals,
                    cash=e.cash,
                    freight_comparison=e.freight_comparison,
                    break_even_price_vs_leader=be_price,
                    diff_vs_leader_rs=diff_vs_leader,
                    min_load_vs_leader=q_min_res,
                    rank=idx,
                )
            )

    # No eligible mandis left after Gate 1
    if not ranked_eligible:
        gate_logs.extend(
            [
                GateLog(2, "Freshness & Aging V80 Guard", "SKIPPED", "No eligible mandis."),
                GateLog(3, "Profit Lead Size", "SKIPPED", "No eligible mandis."),
                GateLog(4, "Paired Win-Rate", "SKIPPED", "No eligible mandis."),
            ]
        )
        m_verdict = render_marathi_template(
            "verdict_call_mandi_no_eligible",
            templates,
            crop=request.crop,
            variety=request.variety,
            dispatch_date=request.dispatch_date.isoformat(),
        )
        pb = (
            compare_private_buyer(request.private_buyer_offer_per_qtl, request.quantity_qtl, None)
            if request.private_buyer_offer_per_qtl is not None
            else None
        )
        return ComparisonResult(
            verdict=VerdictType.CALL_MANDI_BEFORE_LEAVING,
            verdict_sublabel="No Eligible Mandis",
            verdict_label_full=_format_verdict_label(
                VerdictType.CALL_MANDI_BEFORE_LEAVING, "No Eligible Mandis"
            ),
            recommended_mandi_id=None,
            recommended_mandi_name=None,
            recommended_net_cash_rs=None,
            runner_up_mandi_id=None,
            runner_up_mandi_name=None,
            runner_up_net_cash_rs=None,
            raw_gap_rs=None,
            effective_gap_rs=None,
            v80_buffer_applied_rs=None,
            min_profit_lead_m_rs=None,
            paired_win_rate=None,
            is_abstained=True,
            lower_confidence_flags=tuple(lower_conf_flags),
            warning_keys=tuple(dict.fromkeys(warning_keys)),
            capacity_check=capacity_info,
            eligible_mandis=(),
            blocked_mandis=tuple(blocked_evals),
            gate_logs=tuple(gate_logs),
            private_buyer_comparison=pb,
            marathi_verdict=m_verdict,
            marathi_alerts=tuple(marathi_alerts),
            audit_metadata={
                "origin": request.origin,
                "crop": request.crop,
                "variety": request.variety,
                "quantity_qtl": request.quantity_qtl,
                "dispatch_date": request.dispatch_date.isoformat(),
                "spoilage_rate": spoilage_rate,
                "freight_mode": request.freight_mode,
                "round_trip": request.round_trip,
                "variety_gate_enabled": request.variety_gate_enabled,
                "freshness_gate_enabled": request.freshness_gate_enabled,
                "abstention_gates_enabled": request.abstention_gates_enabled,
                "thresholds": {
                    "min_profit_lead_abs_rs": DEFAULT_MIN_LEAD_ABS_RS,
                    "min_profit_lead_pct": DEFAULT_MIN_LEAD_PCT,
                    "clear_win_rate": CLEAR_WIN_RATE_THRESHOLD,
                    "likely_win_rate_low": LIKELY_WIN_RATE_LOW,
                    "min_paired_days": PAIRED_MIN_DAYS_FOR_CLEAR,
                },
            },
        )

    leader = ranked_eligible[0]
    runner_up = ranked_eligible[1] if len(ranked_eligible) > 1 else None
    assert leader.cash is not None
    leader_cash = leader.cash.net_cash_rs
    runner_cash = runner_up.cash.net_cash_rs if (runner_up and runner_up.cash) else None

    # Flag unverified commission on leader (especially relevant in Scenario B!)
    if not leader.commission_verified:
        warning_keys.append("alert_unverified_commission")
        marathi_alerts.append(
            render_marathi_template(
                "alert_unverified_commission",
                templates,
                mandi=leader.mandi_name,
                commission_pct=round(leader.commission_rate * 100, 2),
            )
        )

    # Note holiday closure keeping price fresh (if applicable)
    if leader.freshness.holiday_closed_dates and leader.freshness.is_fresh:
        marathi_alerts.append(
            render_marathi_template(
                "alert_holiday_gap_fresh",
                templates,
                mandi=leader.mandi_name,
                price_date=leader.price_date.isoformat(),
                gap=leader.freshness.trading_day_gap,
            )
        )

    # Private buyer comparison (Pillar 7)
    pb_comp = (
        compare_private_buyer(
            request.private_buyer_offer_per_qtl,
            request.quantity_qtl,
            leader_cash,
            best_apmc_mandi_id=leader.mandi_id,
            best_apmc_mandi_name=leader.mandi_name,
        )
        if request.private_buyer_offer_per_qtl is not None
        else None
    )

    def _build_result(
        verdict: VerdictType,
        sublabel: Optional[str],
        template_key: str,
        is_abstained: bool,
        *,
        raw_gap: Optional[float] = None,
        eff_gap: Optional[float] = None,
        buf_applied: Optional[float] = None,
        m_lead: Optional[float] = None,
        paired_res: Optional[PairedWinRateResult] = None,
        template_extra: Optional[Dict[str, Any]] = None,
    ) -> ComparisonResult:
        tparams: Dict[str, Any] = {
            "mandi": leader.mandi_name,
            "runner_up": runner_up.mandi_name if runner_up else "",
            "qty": request.quantity_qtl,
            "crop": request.crop,
            "variety": request.variety,
            "price_date": leader.price_date.isoformat(),
            "net_cash": round(leader_cash),
            "gap": round(raw_gap) if raw_gap is not None else 0,
            "effective_gap": round(eff_gap) if eff_gap is not None else 0,
            "lead_threshold": round(m_lead) if m_lead is not None else 0,
        }
        if template_extra:
            tparams.update(template_extra)
        m_verdict = render_marathi_template(template_key, templates, **tparams)
        return ComparisonResult(
            verdict=verdict,
            verdict_sublabel=sublabel,
            verdict_label_full=_format_verdict_label(verdict, sublabel),
            recommended_mandi_id=leader.mandi_id,
            recommended_mandi_name=leader.mandi_name,
            recommended_net_cash_rs=leader_cash,
            runner_up_mandi_id=runner_up.mandi_id if runner_up else None,
            runner_up_mandi_name=runner_up.mandi_name if runner_up else None,
            runner_up_net_cash_rs=runner_cash,
            raw_gap_rs=raw_gap,
            effective_gap_rs=eff_gap,
            v80_buffer_applied_rs=buf_applied,
            min_profit_lead_m_rs=m_lead,
            paired_win_rate=paired_res,
            is_abstained=is_abstained,
            lower_confidence_flags=tuple(lower_conf_flags),
            warning_keys=tuple(dict.fromkeys(warning_keys)),
            capacity_check=capacity_info,
            eligible_mandis=tuple(ranked_eligible),
            blocked_mandis=tuple(blocked_evals),
            gate_logs=tuple(gate_logs),
            private_buyer_comparison=pb_comp,
            marathi_verdict=m_verdict,
            marathi_alerts=tuple(marathi_alerts),
            audit_metadata={
                "origin": request.origin,
                "crop": request.crop,
                "variety": request.variety,
                "quantity_qtl": request.quantity_qtl,
                "dispatch_date": request.dispatch_date.isoformat(),
                "spoilage_rate": spoilage_rate,
                "freight_mode": request.freight_mode,
                "round_trip": request.round_trip,
                "variety_gate_enabled": request.variety_gate_enabled,
                "freshness_gate_enabled": request.freshness_gate_enabled,
                "abstention_gates_enabled": request.abstention_gates_enabled,
                "leader_commission_verified": leader.commission_verified,
                "leader_v80_sample_count": leader.v80.sample_count,
                "leader_v80_status": leader.v80.status_message,
                "leader_trend_label": leader.trend_7d.label,
                "leader_arrivals_status": leader.arrivals.status,
                "thresholds": {
                    "min_profit_lead_abs_rs": DEFAULT_MIN_LEAD_ABS_RS,
                    "min_profit_lead_pct": DEFAULT_MIN_LEAD_PCT,
                    "clear_win_rate": CLEAR_WIN_RATE_THRESHOLD,
                    "likely_win_rate_low": LIKELY_WIN_RATE_LOW,
                    "min_paired_days": PAIRED_MIN_DAYS_FOR_CLEAR,
                },
            },
        )

    # --- GATE 2: Freshness & Aging V80 Guard ---
    v80_buffer_applied: float = 0.0
    if not request.freshness_gate_enabled:
        gate_logs.append(
            GateLog(
                gate_number=2,
                gate_name="Freshness & Aging V80 Guard",
                status="SKIPPED",
                detail="Freshness & V80 gate disabled (ablation mode). Buffer set to 0.",
                metrics={
                    "leader_gap_days": leader.freshness.trading_day_gap,
                    "runner_up_gap_days": runner_up.freshness.trading_day_gap if runner_up else None,
                },
            )
        )
    else:
        leader_stale = leader.freshness.is_stale  # G > 2
        runner_stale = runner_up.freshness.is_stale if runner_up else False
        if leader_stale or runner_stale:
            stale_who = []
            if leader_stale:
                stale_who.append(f"{leader.mandi_name} (G={leader.freshness.trading_day_gap})")
            if runner_stale and runner_up:
                stale_who.append(f"{runner_up.mandi_name} (G={runner_up.freshness.trading_day_gap})")
            warning_keys.append("alert_stale_data")
            marathi_alerts.append(
                render_marathi_template(
                    "alert_stale_data",
                    templates,
                    mandi=", ".join(stale_who),
                    price_date=leader.price_date.isoformat(),
                )
            )
            gate_logs.append(
                GateLog(
                    gate_number=2,
                    gate_name="Freshness & Aging V80 Guard",
                    status="ABSTAIN",
                    detail=f"Old/Stale quote (G > 2): {', '.join(stale_who)}.",
                    metrics={
                        "leader_gap_days": leader.freshness.trading_day_gap,
                        "runner_up_gap_days": runner_up.freshness.trading_day_gap if runner_up else None,
                    },
                )
            )
            gate_logs.append(GateLog(3, "Profit Lead Size", "SKIPPED", "Stopped at Gate 2."))
            gate_logs.append(GateLog(4, "Paired Win-Rate", "SKIPPED", "Stopped at Gate 2."))
            return _build_result(
                VerdictType.CALL_MANDI_BEFORE_LEAVING,
                "Stale Data",
                "verdict_call_mandi_stale",
                is_abstained=True,
                raw_gap=(leader_cash - runner_cash) if runner_cash is not None else None,
            )

        if leader.freshness.is_aging:  # G == 2
            if not leader.v80.available or leader.v80_buffer_rs is None:
                # LOCKED RULE: Never substitute 0; conservatively downgrade to Call Mandi Before Leaving
                warning_keys.append("alert_stale_data")
                gate_logs.append(
                    GateLog(
                        gate_number=2,
                        gate_name="Freshness & Aging V80 Guard",
                        status="ABSTAIN",
                        detail=(
                            f"Aging leader {leader.mandi_name} (G=2) with unavailable V80 "
                            f"({leader.v80.sample_count} jumps < {leader.v80.required_min_jumps}). "
                            "Never substitutes 0; downgraded to Call Mandi Before Leaving."
                        ),
                        metrics={
                            "leader_gap_days": leader.freshness.trading_day_gap,
                            "v80_sample_count": leader.v80.sample_count,
                            "v80_status": leader.v80.status_message,
                        },
                    )
                )
                gate_logs.append(GateLog(3, "Profit Lead Size", "SKIPPED", "Stopped at Gate 2."))
                gate_logs.append(GateLog(4, "Paired Win-Rate", "SKIPPED", "Stopped at Gate 2."))
                return _build_result(
                    VerdictType.CALL_MANDI_BEFORE_LEAVING,
                    "Aging Leader — V80 Unavailable",
                    "verdict_call_mandi_aging_no_v80",
                    is_abstained=True,
                    raw_gap=(leader_cash - runner_cash) if runner_cash is not None else None,
                )

            v80_buffer_applied = leader.v80_buffer_rs
            marathi_alerts.append(
                render_marathi_template(
                    "alert_aging_v80_applied",
                    templates,
                    mandi=leader.mandi_name,
                    buffer=round(v80_buffer_applied),
                    v80=round(leader.v80.value or 0.0, 2),
                    sample_count=leader.v80.sample_count,
                )
            )
            gate_logs.append(
                GateLog(
                    gate_number=2,
                    gate_name="Freshness & Aging V80 Guard",
                    status="PASS",
                    detail=(
                        f"Aging leader (G=2) passed with V80 buffer Rs. {v80_buffer_applied:.2f} "
                        f"({leader.v80.sample_count} jumps)."
                    ),
                    metrics={
                        "leader_gap_days": leader.freshness.trading_day_gap,
                        "v80_value": leader.v80.value,
                        "v80_buffer_rs": v80_buffer_applied,
                        "v80_sample_count": leader.v80.sample_count,
                    },
                )
            )
        else:
            gate_logs.append(
                GateLog(
                    gate_number=2,
                    gate_name="Freshness & Aging V80 Guard",
                    status="PASS",
                    detail=f"Leader Fresh (G={leader.freshness.trading_day_gap}).",
                    metrics={
                        "leader_gap_days": leader.freshness.trading_day_gap,
                        "runner_up_gap_days": runner_up.freshness.trading_day_gap if runner_up else None,
                        "holiday_closed_dates": [d.isoformat() for d in leader.freshness.holiday_closed_dates],
                        "reporting_gap_dates": [d.isoformat() for d in leader.freshness.reporting_gap_dates],
                    },
                )
            )

    # Single eligible mandi (no runner-up to compare against)
    if runner_up is None or runner_cash is None:
        gate_logs.append(GateLog(3, "Profit Lead Size", "SKIPPED", "Only one eligible mandi."))
        gate_logs.append(GateLog(4, "Paired Win-Rate", "SKIPPED", "Only one eligible mandi."))
        return _build_result(
            VerdictType.LIKELY_WINNER,
            "Limited History",
            "verdict_likely_winner_limited_history",
            is_abstained=False,
            buf_applied=v80_buffer_applied,
        )

    # --- GATE 3: Profit Lead Size ---
    raw_gap = leader_cash - runner_cash
    effective_gap = (leader_cash - v80_buffer_applied) - runner_cash
    min_lead_m = compute_min_profit_lead(leader_cash)

    if not request.abstention_gates_enabled:
        gate_logs.append(
            GateLog(
                gate_number=3,
                gate_name="Profit Lead Size",
                status="SKIPPED",
                detail="Abstention gates disabled (ablation mode).",
                metrics={
                    "raw_gap_rs": raw_gap,
                    "effective_gap_rs": effective_gap,
                    "min_profit_lead_m_rs": min_lead_m,
                },
            )
        )
        gate_logs.append(
            GateLog(
                gate_number=4,
                gate_name="Paired Win-Rate",
                status="SKIPPED",
                detail="Abstention gates disabled (ablation mode).",
            )
        )
        return _build_result(
            VerdictType.CLEAR_WINNER,
            None,
            "verdict_clear_winner",
            is_abstained=False,
            raw_gap=raw_gap,
            eff_gap=effective_gap,
            buf_applied=v80_buffer_applied,
            m_lead=min_lead_m,
        )

    if effective_gap <= min_lead_m:
        gate_logs.append(
            GateLog(
                gate_number=3,
                gate_name="Profit Lead Size",
                status="ABSTAIN",
                detail=(
                    f"Effective gap Rs. {effective_gap:.2f} <= M Rs. {min_lead_m:.2f} "
                    f"(raw gap Rs. {raw_gap:.2f}, V80 buffer Rs. {v80_buffer_applied:.2f})."
                ),
                metrics={
                    "raw_gap_rs": raw_gap,
                    "effective_gap_rs": effective_gap,
                    "v80_buffer_rs": v80_buffer_applied,
                    "min_profit_lead_m_rs": min_lead_m,
                },
            )
        )
        gate_logs.append(GateLog(4, "Paired Win-Rate", "SKIPPED", "Stopped at Gate 3."))
        return _build_result(
            VerdictType.TOO_CLOSE_TO_CALL,
            None,
            "verdict_too_close_lead",
            is_abstained=True,
            raw_gap=raw_gap,
            eff_gap=effective_gap,
            buf_applied=v80_buffer_applied,
            m_lead=min_lead_m,
        )

    gate_logs.append(
        GateLog(
            gate_number=3,
            gate_name="Profit Lead Size",
            status="PASS",
            detail=(
                f"Effective gap Rs. {effective_gap:.2f} > M Rs. {min_lead_m:.2f} "
                f"(raw gap Rs. {raw_gap:.2f}, V80 buffer Rs. {v80_buffer_applied:.2f})."
            ),
            metrics={
                "raw_gap_rs": raw_gap,
                "effective_gap_rs": effective_gap,
                "v80_buffer_rs": v80_buffer_applied,
                "min_profit_lead_m_rs": min_lead_m,
            },
        )
    )

    # --- GATE 4: Paired Win-Rate ---
    leader_input = next(m for m in request.mandis if m.mandi_id == leader.mandi_id)
    runner_input = next(m for m in request.mandis if m.mandi_id == runner_up.mandi_id)
    assert runner_up.cash is not None

    as_of_paired = min(leader.price_date, runner_up.price_date, request.dispatch_date)
    paired_res = compute_paired_win_rate_from_prices(
        leader_input.price_history,
        runner_input.price_history,
        as_of_date=as_of_paired,
        cash_fn_best=lambda p: compute_net_cash(
            quantity_qtl=request.quantity_qtl,
            modal_price=p,
            truck_cost=leader.cash.truck_cost_rs,  # type: ignore[union-attr]
            spoilage_rate=spoilage_rate,
            commission_rate=leader.commission_rate,
            hamali_per_qtl=leader.cash.hamali_per_qtl,  # type: ignore[union-attr]
            tolai_per_qtl=leader.cash.tolai_per_qtl,  # type: ignore[union-attr]
        ).net_cash_rs,
        cash_fn_runner_up=lambda p: compute_net_cash(
            quantity_qtl=request.quantity_qtl,
            modal_price=p,
            truck_cost=runner_up.cash.truck_cost_rs,  # type: ignore[union-attr]
            spoilage_rate=spoilage_rate,
            commission_rate=runner_up.commission_rate,
            hamali_per_qtl=runner_up.cash.hamali_per_qtl,  # type: ignore[union-attr]
            tolai_per_qtl=runner_up.cash.tolai_per_qtl,  # type: ignore[union-attr]
        ).net_cash_rs,
        margin_threshold_rs=PAIRED_WIN_MARGIN_RS,
        min_days_for_clear=PAIRED_MIN_DAYS_FOR_CLEAR,
    )

    if paired_res.total_paired_days < PAIRED_MIN_DAYS_FOR_CLEAR or paired_res.win_rate is None:
        gate_logs.append(
            GateLog(
                gate_number=4,
                gate_name="Paired Win-Rate",
                status="PASS",
                detail=(
                    f"{paired_res.total_paired_days} paired days (< {PAIRED_MIN_DAYS_FOR_CLEAR}) "
                    "-> Likely Winner (Limited History)."
                ),
                metrics={
                    "wins": paired_res.wins,
                    "total_paired_days": paired_res.total_paired_days,
                    "win_rate": paired_res.win_rate,
                },
            )
        )
        return _build_result(
            VerdictType.LIKELY_WINNER,
            "Limited History",
            "verdict_likely_winner_limited_history",
            is_abstained=False,
            raw_gap=raw_gap,
            eff_gap=effective_gap,
            buf_applied=v80_buffer_applied,
            m_lead=min_lead_m,
            paired_res=paired_res,
        )

    w = paired_res.win_rate
    if w > CLEAR_WIN_RATE_THRESHOLD:
        gate_logs.append(
            GateLog(
                gate_number=4,
                gate_name="Paired Win-Rate",
                status="PASS",
                detail=f"W = {w*100:.1f}% ({paired_res.wins}/{paired_res.total_paired_days}) > 65% -> Clear Winner.",
                metrics={
                    "wins": paired_res.wins,
                    "total_paired_days": paired_res.total_paired_days,
                    "win_rate": w,
                },
            )
        )
        return _build_result(
            VerdictType.CLEAR_WINNER,
            None,
            "verdict_clear_winner",
            is_abstained=False,
            raw_gap=raw_gap,
            eff_gap=effective_gap,
            buf_applied=v80_buffer_applied,
            m_lead=min_lead_m,
            paired_res=paired_res,
            template_extra={"win_rate_pct": round(w * 100, 1)},
        )

    if w >= LIKELY_WIN_RATE_LOW:
        gate_logs.append(
            GateLog(
                gate_number=4,
                gate_name="Paired Win-Rate",
                status="PASS",
                detail=f"W = {w*100:.1f}% ({paired_res.wins}/{paired_res.total_paired_days}) in [55%, 65%] -> Likely Winner (Some Risk).",
                metrics={
                    "wins": paired_res.wins,
                    "total_paired_days": paired_res.total_paired_days,
                    "win_rate": w,
                },
            )
        )
        return _build_result(
            VerdictType.LIKELY_WINNER,
            "Some Risk",
            "verdict_likely_winner_some_risk",
            is_abstained=False,
            raw_gap=raw_gap,
            eff_gap=effective_gap,
            buf_applied=v80_buffer_applied,
            m_lead=min_lead_m,
            paired_res=paired_res,
            template_extra={"win_rate_pct": round(w * 100, 1)},
        )

    gate_logs.append(
        GateLog(
            gate_number=4,
            gate_name="Paired Win-Rate",
            status="ABSTAIN",
            detail=f"W = {w*100:.1f}% ({paired_res.wins}/{paired_res.total_paired_days}) < 55% -> Too Close to Call (Unstable History).",
            metrics={
                "wins": paired_res.wins,
                "total_paired_days": paired_res.total_paired_days,
                "win_rate": w,
            },
        )
    )
    return _build_result(
        VerdictType.TOO_CLOSE_TO_CALL,
        "Unstable History",
        "verdict_too_close_unstable_history",
        is_abstained=True,
        raw_gap=raw_gap,
        eff_gap=effective_gap,
        buf_applied=v80_buffer_applied,
        m_lead=min_lead_m,
        paired_res=paired_res,
        template_extra={"win_rate_pct": round(w * 100, 1)},
    )


# --- Six One-Click Judge Presets (Spec Section 4.6 & 5.8) ---

def _build_demo_history(
    base_date: date,
    modal_price: float,
    *,
    trading_days: int = 25,
    daily_step: float = 0.0,
    calendar: Optional[MarketCalendar] = None,
) -> Dict[date, float]:
    """Build deterministic DEMO history strictly labeled as illustrative preset fixture."""
    cal = calendar or MarketCalendar()
    open_days = cal.prior_trading_days(base_date, trading_days)
    history: Dict[date, float] = {}
    for idx, d in enumerate(open_days):
        offset = (len(open_days) - 1 - idx) * daily_step
        history[d] = round(modal_price - offset, 2)
    return history


def _make_dindori_mandis(
    *,
    price_date: date,
    lasalgaon_adat: bool = False,
    include_history: bool = True,
    lasalgaon_history_days: int = 25,
    calendar: Optional[MarketCalendar] = None,
) -> List[MandiQuoteInput]:
    """Illustrative Worked Example mandis from Spec Section 4.6 (DEMO inputs, not live data)."""
    cal = calendar or MarketCalendar()
    pim_hist = _build_demo_history(price_date, 2180.0, trading_days=lasalgaon_history_days, calendar=cal) if include_history else {}
    las_hist = _build_demo_history(price_date, 2400.0, trading_days=lasalgaon_history_days, calendar=cal) if include_history else {}
    yeo_hist = _build_demo_history(price_date, 2420.0, trading_days=lasalgaon_history_days, calendar=cal) if include_history else {}
    pun_hist = _build_demo_history(price_date, 2600.0, trading_days=lasalgaon_history_days, calendar=cal) if include_history else {}

    return [
        MandiQuoteInput(
            mandi_id="pimpalgaon",
            mandi_name="Pimpalgaon Baswant",
            commodity="onion",
            variety="Red",
            modal_price=2180.0,
            price_date=price_date,
            one_way_km=23.0,
            fetched_at="2026-12-16T18:00:00+05:30",
            provenance="Demo",
            commission_rate=0.0,
            commission_verified=False,
            commission_source="Unverified default 0%",
            hamali_per_qtl=DEFAULT_HAMALI_PER_QTL,
            tolai_per_qtl=DEFAULT_TOLAI_PER_QTL,
            price_history=pim_hist,
        ),
        MandiQuoteInput(
            mandi_id="lasalgaon",
            mandi_name="Lasalgaon",
            commodity="onion",
            variety="Red",
            modal_price=2400.0,
            price_date=price_date,
            one_way_km=56.0,
            fetched_at="2026-12-16T18:00:00+05:30",
            provenance="Demo",
            commission_rate=LASALGAON_ONION_ADAT_RATE if lasalgaon_adat else 0.0,
            commission_verified=lasalgaon_adat,
            commission_source="Lasalgaon APMC 4% onion schedule" if lasalgaon_adat else "Default OFF (0%)",
            hamali_per_qtl=DEFAULT_HAMALI_PER_QTL,
            tolai_per_qtl=DEFAULT_TOLAI_PER_QTL,
            price_history=las_hist,
        ),
        MandiQuoteInput(
            mandi_id="yeola",
            mandi_name="Yeola",
            commodity="onion",
            variety="Red",
            modal_price=2420.0,
            price_date=price_date,
            one_way_km=89.0,
            fetched_at="2026-12-16T18:00:00+05:30",
            provenance="Demo",
            commission_rate=0.0,
            commission_verified=False,
            commission_source="Unverified default 0%",
            hamali_per_qtl=DEFAULT_HAMALI_PER_QTL,
            tolai_per_qtl=DEFAULT_TOLAI_PER_QTL,
            price_history=yeo_hist,
        ),
        MandiQuoteInput(
            mandi_id="pune",
            mandi_name="Pune (Gultekdi)",
            commodity="onion",
            variety="Local",
            modal_price=2600.0,
            price_date=price_date,
            one_way_km=210.0,
            fetched_at="2026-12-16T18:00:00+05:30",
            provenance="Demo",
            commission_rate=0.0,
            commission_verified=False,
            commission_source="Unverified default 0%",
            hamali_per_qtl=DEFAULT_HAMALI_PER_QTL,
            tolai_per_qtl=DEFAULT_TOLAI_PER_QTL,
            price_history=pun_hist,
        ),
    ]


def get_presets(marathi_templates: Optional[Dict[str, str]] = None) -> List[Dict[str, Any]]:
    """Return the six one-click judge presets (Spec Section 5.8).

    All preset inputs are explicitly tagged provenance='Demo' (illustrative fixtures from Sec 4.6).
    """
    templates = marathi_templates if marathi_templates is not None else load_marathi_templates()
    base_price_date = date(2026, 12, 16)  # Wednesday
    base_dispatch = date(2026, 12, 17)    # Thursday (G = 1, Fresh)

    # Sunday / Holiday Gap: Saturday 19 Dec quote, Monday 21 Dec dispatch (Sun 20 Dec closed -> G = 1)
    holiday_cal = MarketCalendar(closed_weekdays={6})
    sat_price_date = date(2026, 12, 19)
    mon_dispatch = date(2026, 12, 21)

    # Stale Data + V80: 4 open trading days old (G > 2) -> Call Mandi Before Leaving
    stale_price_date = date(2026, 12, 12)  # Sat 12 Dec -> Thu 17 Dec (Mon,Tue,Wed,Thu = G=4, Old/Stale)

    presets_def: List[Tuple[str, str, str, ComparisonRequest]] = [
        (
            "clear_winner",
            "Clear Winner",
            "Passes Gates 1-4 cleanly on 10 qtl Red Onion (Dindori worked example, 0% adat).",
            ComparisonRequest(
                crop="onion",
                variety="Red",
                quantity_qtl=10.0,
                dispatch_date=base_dispatch,
                mandis=_make_dindori_mandis(price_date=base_price_date, lasalgaon_adat=False),
                calendar=holiday_cal,
                marathi_templates=templates,
            ),
        ),
        (
            "below_qmin_flip",
            "Below Q_min Flip",
            "Reducing load to 5 qtl (below Q_min 6.12 qtl) flips winner to nearer Pimpalgaon Baswant.",
            ComparisonRequest(
                crop="onion",
                variety="Red",
                quantity_qtl=5.0,
                dispatch_date=base_dispatch,
                mandis=_make_dindori_mandis(price_date=base_price_date, lasalgaon_adat=False),
                calendar=holiday_cal,
                marathi_templates=templates,
            ),
        ),
        (
            "lasalgaon_adat_flip",
            "Lasalgaon 4% Adat Flip",
            "Toggling Lasalgaon 4% adat ON flips leader to Pimpalgaon (gap Rs. 104.30 <= Rs. 500) -> Too Close to Call.",
            ComparisonRequest(
                crop="onion",
                variety="Red",
                quantity_qtl=10.0,
                dispatch_date=base_dispatch,
                mandis=_make_dindori_mandis(price_date=base_price_date, lasalgaon_adat=True),
                calendar=holiday_cal,
                marathi_templates=templates,
            ),
        ),
        (
            "variety_blocked",
            "Variety Blocked",
            "Pune Local (Rs. 2,600/qtl) is excluded at Gate 1 for a Red Onion lot; raw row preserved for audit.",
            ComparisonRequest(
                crop="onion",
                variety="Red",
                quantity_qtl=10.0,
                dispatch_date=base_dispatch,
                mandis=_make_dindori_mandis(price_date=base_price_date, lasalgaon_adat=False),
                variety_gate_enabled=True,
                calendar=holiday_cal,
                marathi_templates=templates,
            ),
        ),
        (
            "sunday_holiday_gap",
            "Sunday / Holiday Gap",
            "Verified Sunday closure keeps Saturday quote Fresh (G = 1, no false aging).",
            ComparisonRequest(
                crop="onion",
                variety="Red",
                quantity_qtl=10.0,
                dispatch_date=mon_dispatch,
                mandis=_make_dindori_mandis(price_date=sat_price_date, lasalgaon_adat=False, calendar=holiday_cal),
                calendar=holiday_cal,
                marathi_templates=templates,
            ),
        ),
        (
            "stale_data_v80",
            "Stale Data + V80",
            "Old/Stale quote (G > 2 trading days) triggers Call Mandi Before Leaving.",
            ComparisonRequest(
                crop="onion",
                variety="Red",
                quantity_qtl=10.0,
                dispatch_date=base_dispatch,
                mandis=_make_dindori_mandis(
                    price_date=stale_price_date,
                    lasalgaon_adat=False,
                    lasalgaon_history_days=14,
                    calendar=holiday_cal,
                ),
                calendar=holiday_cal,
                marathi_templates=templates,
            ),
        ),
    ]

    output: List[Dict[str, Any]] = []
    for preset_id, title, description, req in presets_def:
        res = evaluate_comparison(req)
        output.append(
            {
                "id": preset_id,
                "title": title,
                "description": description,
                "provenance": "Demo",
                "request": req,
                "result": res,
            }
        )
    return output


def evaluate_preset(
    preset_id: str,
    *,
    marathi_templates: Optional[Dict[str, str]] = None,
) -> ComparisonResult:
    """Evaluate a single judge preset by ID."""
    for p in get_presets(marathi_templates=marathi_templates):
        if p["id"] == preset_id:
            return p["result"]
    raise KeyError(f"Unknown preset_id '{preset_id}'")
