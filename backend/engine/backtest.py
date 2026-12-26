"""Pillar 8: 30-Day Walk-Forward Backtest & Ablation Engine.

Pure Python, zero web imports. Implements BhavDisha Spec Section 5:
  Strict Anti-Lookahead Protocol:
    - For each evaluation day t, reads ONLY records with price_date <= t - 1 (ZERO day-t visibility).
    - Evaluates realized cash on day t using day-t modal prices and identical cost assumptions.
    - Abstained days (Too Close to Call / Call Mandi Before Leaving) fall back to nearest mandi
      (Pimpalgaon Baswant) and that fallback is scored.
    - Hindsight best = highest realized cash among variety-eligible mandis on day t.

  Strategies Compared (Section 5.4):
    - Baseline A (Always Nearest):               always Pimpalgaon Baswant
    - Baseline B (Always Highest Modal):         variety-eligible mandi with highest previous modal
    - Baseline C (Net-Cash Only, ungated):       variety-eligible mandi with highest net cash (no gates 2-4)
    - Full BhavDisha:                            strict 4-gate pipeline; abstentions -> Pimpalgaon

  Ablations (Section 5.6):
    - Rupee-Regret: Freshness & V80 OFF, Abstention OFF, Per-Quintal Freight Mode
    - Non-Rupee Integrity: Variety Gate OFF -> Mismatched-Variety Recommendation Flips ONLY (never Rs.)
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from backend.engine.cash import (
    DEFAULT_ADAT_RATE,
    DEFAULT_HAMALI_PER_QTL,
    DEFAULT_MIN_LEAD_ABS_RS,
    DEFAULT_MIN_LEAD_PCT,
    DEFAULT_RATE_PER_KM,
    DEFAULT_SPOILAGE_BY_CROP,
    DEFAULT_TOLAI_PER_QTL,
    DEFAULT_VEHICLE_CAPACITY_QTL,
    compute_net_cash,
    resolve_freight_cost,
)
from backend.engine.freshness import (
    PAIRED_MIN_DAYS_FOR_CLEAR,
    MarketCalendar,
)
from backend.engine.variety_gate import (
    AliasRule,
    VarietyState,
    load_variety_aliases_csv,
    match_variety,
    normalize_commodity,
    normalize_unit,
)
from backend.engine.verdict import (
    CLEAR_WIN_RATE_THRESHOLD,
    LIKELY_WIN_RATE_LOW,
    ComparisonRequest,
    MandiQuoteInput,
    evaluate_comparison,
)

DEFAULT_NEAREST_MANDI_ID: str = "pimpalgaon"
DEFAULT_EVAL_DAYS: int = 30
DEFAULT_MIN_PRIOR_DAYS: int = 30
DEFAULT_SOURCE_PRIORITY: Tuple[str, ...] = ("data.gov.in", "CEDA", "MSAMB")


@dataclass(frozen=True)
class HistoricalRecord:
    """One historical mandi price observation from the 90+ trading-day snapshot."""

    price_date: date
    mandi_id: str
    mandi_name: str
    commodity: str
    variety: Optional[str]
    modal_price: float
    one_way_km: float
    unit: str = "rs_per_qtl"
    arrivals_tonnes: Optional[float] = None
    fetched_at: Optional[str] = None
    provenance: str = "Cached"
    commission_rate: float = DEFAULT_ADAT_RATE
    commission_verified: bool = False
    hamali_per_qtl: float = DEFAULT_HAMALI_PER_QTL
    tolai_per_qtl: float = DEFAULT_TOLAI_PER_QTL
    source: Optional[str] = None
    data_status: str = "validated"


@dataclass(frozen=True)
class BacktestConfig:
    """Frozen configuration logged in backtest_results.json before the run."""

    crop: str = "onion"
    variety: str = "Red"
    target_unit: str = "rs_per_qtl"
    quantity_qtl: float = 10.0
    vehicle_capacity_qtl: float = DEFAULT_VEHICLE_CAPACITY_QTL
    spoilage_rate: float = DEFAULT_SPOILAGE_BY_CROP["onion"]
    rate_per_km: float = DEFAULT_RATE_PER_KM
    round_trip: bool = True
    nearest_mandi_id: str = DEFAULT_NEAREST_MANDI_ID
    eval_days: int = DEFAULT_EVAL_DAYS
    min_prior_days: int = DEFAULT_MIN_PRIOR_DAYS

    def to_frozen_dict(self) -> Dict[str, Any]:
        return {
            "crop": self.crop,
            "variety": self.variety,
            "target_unit": self.target_unit,
            "quantity_qtl": self.quantity_qtl,
            "vehicle_capacity_qtl": self.vehicle_capacity_qtl,
            "spoilage_rate": self.spoilage_rate,
            "rate_per_km": self.rate_per_km,
            "round_trip": self.round_trip,
            "nearest_mandi_id": self.nearest_mandi_id,
            "eval_days": self.eval_days,
            "min_prior_days": self.min_prior_days,
            "thresholds": {
                "min_profit_lead_abs_rs": DEFAULT_MIN_LEAD_ABS_RS,
                "min_profit_lead_pct": DEFAULT_MIN_LEAD_PCT,
                "clear_win_rate": CLEAR_WIN_RATE_THRESHOLD,
                "likely_win_rate_low": LIKELY_WIN_RATE_LOW,
                "min_paired_days": PAIRED_MIN_DAYS_FOR_CLEAR,
            },
        }


def load_historical_records_csv(
    path: str | Path,
    *,
    mandi_distances_km: Optional[Dict[str, float]] = None,
) -> List[HistoricalRecord]:
    """Load real historical snapshot CSV into HistoricalRecord objects."""
    csv_path = Path(path)
    if not csv_path.exists():
        raise FileNotFoundError(f"Historical dataset CSV not found at {csv_path}")

    distances = mandi_distances_km or {
        "pimpalgaon": 23.0,
        "lasalgaon": 56.0,
        "yeola": 89.0,
        "pune": 210.0,
    }
    records: List[HistoricalRecord] = []
    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            raw_date = (row.get("price_date") or row.get("date") or "").strip()
            if not raw_date:
                continue
            raw_modal = row.get("modal_price") or row.get("modal") or ""
            try:
                modal_price = float(raw_modal)
            except (TypeError, ValueError):
                continue
            if modal_price <= 0:
                continue

            mandi_name = (row.get("mandi_name") or row.get("market") or row.get("mandi") or "").strip()
            mandi_id = (row.get("mandi_id") or mandi_name.lower().split()[0]).strip().lower()
            raw_km = row.get("one_way_km")
            one_way_km = float(raw_km) if raw_km not in (None, "") else distances.get(mandi_id, 0.0)
            raw_arr = row.get("arrivals_tonnes") or row.get("arrivals")
            arr_val: Optional[float] = None
            if raw_arr not in (None, ""):
                try:
                    arr_val = float(raw_arr)
                except ValueError:
                    arr_val = None

            records.append(
                HistoricalRecord(
                    price_date=date.fromisoformat(raw_date),
                    mandi_id=mandi_id,
                    mandi_name=mandi_name or mandi_id.title(),
                    commodity=(row.get("commodity") or row.get("crop") or "onion").strip(),
                    variety=(row.get("variety") or None),
                    modal_price=modal_price,
                    one_way_km=one_way_km,
                    unit=(row.get("unit") or "rs_per_qtl").strip(),
                    arrivals_tonnes=arr_val,
                    fetched_at=(row.get("fetched_at") or None),
                    provenance=(row.get("provenance") or "Cached").strip(),
                    commission_rate=float(row["commission_rate"]) if row.get("commission_rate") not in (None, "") else DEFAULT_ADAT_RATE,
                    commission_verified=str(row.get("commission_verified", "")).strip().lower() in {"1", "true", "yes"},
                    hamali_per_qtl=float(row["hamali_per_qtl"]) if row.get("hamali_per_qtl") not in (None, "") else DEFAULT_HAMALI_PER_QTL,
                    tolai_per_qtl=float(row["tolai_per_qtl"]) if row.get("tolai_per_qtl") not in (None, "") else DEFAULT_TOLAI_PER_QTL,
                    source=(row.get("source") or None),
                    data_status=(row.get("data_status") or "validated").strip(),
                )
            )
    return records


def _realized_cash(rec: HistoricalRecord, cfg: BacktestConfig) -> float:
    """Compute realized day-t cash using whole-truck cost and identical cost assumptions."""
    truck_t, _ = resolve_freight_cost(
        rec.one_way_km,
        quantity_qtl=cfg.quantity_qtl,
        rate_per_km=cfg.rate_per_km,
        round_trip=cfg.round_trip,
        freight_mode="whole_truck",
        reference_capacity_qtl=cfg.vehicle_capacity_qtl,
    )
    return compute_net_cash(
        quantity_qtl=cfg.quantity_qtl,
        modal_price=rec.modal_price,
        truck_cost=truck_t,
        spoilage_rate=cfg.spoilage_rate,
        commission_rate=rec.commission_rate,
        hamali_per_qtl=rec.hamali_per_qtl,
        tolai_per_qtl=rec.tolai_per_qtl,
        freight_mode="whole_truck",
        round_trip=cfg.round_trip,
    ).net_cash_rs


def _is_valid_record(rec: HistoricalRecord) -> bool:
    if (rec.data_status or "validated").strip().lower() == "rejected":
        return False
    return math.isfinite(rec.modal_price) and rec.modal_price > 0.0


def _fetched_at_sort_key(raw: Optional[str]) -> Tuple[int, float, str]:
    if not raw or not str(raw).strip():
        return (0, 0.0, "")
    text = str(raw).strip()
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return (1, dt.timestamp(), text)
    except ValueError:
        return (0, 0.0, text)


def _source_rank(rec: HistoricalRecord, source_priority: Sequence[str]) -> int:
    priority_lower = [s.strip().lower() for s in source_priority]
    for candidate in (rec.source, rec.provenance):
        if candidate and candidate.strip().lower() in priority_lower:
            return priority_lower.index(candidate.strip().lower())
    return len(priority_lower)


def _status_rank(rec: HistoricalRecord) -> int:
    st = (rec.data_status or "validated").strip().lower()
    if st == "validated":
        return 0
    if st == "conflict":
        return 1
    return 2


def _pick_preferred_record(
    candidates: Sequence[HistoricalRecord],
    *,
    match_rank_fn=None,
    source_priority: Sequence[str] = DEFAULT_SOURCE_PRIORITY,
    prefer_highest_modal: bool = False,
) -> HistoricalRecord:
    """Deterministically choose one record when duplicates share a key."""
    def _key(rec: HistoricalRecord) -> Tuple[Any, ...]:
        m_rank = match_rank_fn(rec) if match_rank_fn is not None else 0
        s_rank = _status_rank(rec)
        src_rank = _source_rank(rec, source_priority)
        f_flag, f_ts, f_str = _fetched_at_sort_key(rec.fetched_at)
        price_tie = -rec.modal_price if prefer_highest_modal else 0.0
        return (
            m_rank,
            price_tie,
            s_rank,
            src_rank,
            -f_flag,
            -f_ts,
            f_str,
            rec.mandi_id,
            rec.price_date.isoformat(),
            rec.commodity,
            rec.variety or "",
            rec.unit,
            -rec.modal_price,
        )

    return min(candidates, key=_key)


def _strict_variety_match(
    rec: HistoricalRecord,
    cfg: BacktestConfig,
    alias_rules: Optional[Sequence[AliasRule]],
):
    return match_variety(
        target_commodity=cfg.crop,
        target_variety=cfg.variety,
        raw_commodity=rec.commodity,
        raw_variety=rec.variety,
        target_unit=cfg.target_unit,
        raw_unit=rec.unit,
        alias_rules=alias_rules,
        gate_enabled=True,
    )


def _norm_series_key(rec: HistoricalRecord, alias_rules: Optional[Sequence[AliasRule]]) -> Tuple[str, str, str]:
    comm = normalize_commodity(rec.commodity) or rec.commodity.strip().lower()
    unit = normalize_unit(rec.unit) or rec.unit.strip().lower()
    raw_var = (rec.variety or "").strip().lower()
    canonical_var = raw_var
    if raw_var and alias_rules:
        for rule in alias_rules:
            if rule.commodity == comm and rule.raw_alias == raw_var and rule.canonical:
                canonical_var = rule.canonical
                break
    return (comm, unit, canonical_var)


def _build_mandi_inputs_strict_past(
    past_records: Sequence[HistoricalRecord],
    eval_day: date,
    *,
    config: Optional[BacktestConfig] = None,
    alias_rules: Optional[Sequence[AliasRule]] = None,
    variety_gate_enabled: bool = True,
    source_priority: Sequence[str] = DEFAULT_SOURCE_PRIORITY,
) -> List[MandiQuoteInput]:
    """Build MandiQuoteInput per mandi using STRICTLY records with price_date < eval_day.

    Prevents mixed commodities, varieties, and units from contaminating latest quotes
    or trailing histories while preserving variety-gate ablation semantics.
    """
    by_mandi: Dict[str, List[HistoricalRecord]] = {}
    for rec in past_records:
        if rec.price_date >= eval_day:
            # Defense-in-depth anti-lookahead guard
            raise AssertionError(
                f"Lookahead leakage detected: record date {rec.price_date} >= eval_day {eval_day}"
            )
        if not _is_valid_record(rec):
            continue
        by_mandi.setdefault(rec.mandi_id, []).append(rec)

    target_comm_norm = normalize_commodity(config.crop) if config else None
    target_unit_norm = normalize_unit(config.target_unit) if config else None

    inputs: List[MandiQuoteInput] = []
    for mandi_id in sorted(by_mandi.keys()):
        rows = by_mandi[mandi_id]

        if config is None:
            # Legacy compatibility path when caller does not specify config
            dedup: Dict[date, HistoricalRecord] = {}
            by_date: Dict[date, List[HistoricalRecord]] = {}
            for r in rows:
                by_date.setdefault(r.price_date, []).append(r)
            for d, cands in by_date.items():
                dedup[d] = _pick_preferred_record(cands, source_priority=source_priority)
            ordered = [dedup[d] for d in sorted(dedup.keys())]
            latest = ordered[-1]
            price_hist = {r.price_date: r.modal_price for r in ordered}
            arr_hist = {r.price_date: r.arrivals_tonnes for r in ordered}
        else:
            def _same_comm_unit(rec: HistoricalRecord) -> bool:
                rc = normalize_commodity(rec.commodity)
                ru = normalize_unit(rec.unit)
                return (
                    target_comm_norm is not None
                    and target_unit_norm is not None
                    and rc == target_comm_norm
                    and ru == target_unit_norm
                )

            def _match_rank(rec: HistoricalRecord) -> int:
                vm = _strict_variety_match(rec, config, alias_rules)
                if vm.state == VarietyState.EXACT_MATCH:
                    return 0
                if vm.state == VarietyState.CLOSE_MATCH:
                    return 1
                if vm.state == VarietyState.MISMATCH:
                    return 2
                return 3

            if variety_gate_enabled:
                matched_rows = [r for r in rows if _strict_variety_match(r, config, alias_rules).eligible]
                if matched_rows:
                    by_date = {}
                    for r in matched_rows:
                        by_date.setdefault(r.price_date, []).append(r)
                    dedup = {
                        d: _pick_preferred_record(
                            cands, match_rank_fn=_match_rank, source_priority=source_priority
                        )
                        for d, cands in by_date.items()
                    }
                    ordered = [dedup[d] for d in sorted(dedup.keys())]
                    latest = ordered[-1]
                    price_hist = {r.price_date: r.modal_price for r in ordered}
                    arr_hist = {r.price_date: r.arrivals_tonnes for r in ordered}
                else:
                    # Preserve mandi row for Gate 1 audit blocking without polluting matched series
                    same_cu = [r for r in rows if _same_comm_unit(r)]
                    pool = same_cu if same_cu else rows
                    latest_date = max(r.price_date for r in pool)
                    latest = _pick_preferred_record(
                        [r for r in pool if r.price_date == latest_date],
                        match_rank_fn=_match_rank,
                        source_priority=source_priority,
                    )
                    skey = _norm_series_key(latest, alias_rules)
                    same_series = [r for r in pool if _norm_series_key(r, alias_rules) == skey]
                    by_date = {}
                    for r in same_series:
                        by_date.setdefault(r.price_date, []).append(r)
                    dedup = {
                        d: _pick_preferred_record(cands, source_priority=source_priority)
                        for d, cands in by_date.items()
                    }
                    ordered = [dedup[d] for d in sorted(dedup.keys())]
                    price_hist = {r.price_date: r.modal_price for r in ordered}
                    arr_hist = {r.price_date: r.arrivals_tonnes for r in ordered}
            else:
                # Variety Gate OFF ablation: STILL block mismatched commodity/unit contamination,
                # while allowing different/unknown varieties of the same commodity & unit.
                same_cu = [r for r in rows if _same_comm_unit(r)]
                if not same_cu:
                    continue
                latest_date = max(r.price_date for r in same_cu)
                latest = _pick_preferred_record(
                    [r for r in same_cu if r.price_date == latest_date],
                    source_priority=source_priority,
                    prefer_highest_modal=True,
                )
                # Keep trailing history within the selected mandi row's own (commodity, unit, variety)
                skey = _norm_series_key(latest, alias_rules)
                same_series = [r for r in same_cu if _norm_series_key(r, alias_rules) == skey]
                by_date = {}
                for r in same_series:
                    by_date.setdefault(r.price_date, []).append(r)
                dedup = {
                    d: _pick_preferred_record(cands, source_priority=source_priority)
                    for d, cands in by_date.items()
                }
                ordered = [dedup[d] for d in sorted(dedup.keys())]
                price_hist = {r.price_date: r.modal_price for r in ordered}
                arr_hist = {r.price_date: r.arrivals_tonnes for r in ordered}

        inputs.append(
            MandiQuoteInput(
                mandi_id=latest.mandi_id,
                mandi_name=latest.mandi_name,
                commodity=latest.commodity,
                variety=latest.variety,
                modal_price=latest.modal_price,
                price_date=latest.price_date,
                one_way_km=latest.one_way_km,
                unit=latest.unit,
                fetched_at=latest.fetched_at,
                provenance=latest.provenance,
                commission_rate=latest.commission_rate,
                commission_verified=latest.commission_verified,
                hamali_per_qtl=latest.hamali_per_qtl,
                tolai_per_qtl=latest.tolai_per_qtl,
                price_history=price_hist,
                arrivals_history=arr_hist,
                available_dates=list(price_hist.keys()),
            )
        )
    return inputs


def decide_single_day(
    eval_day: date,
    all_records: Sequence[HistoricalRecord],
    config: BacktestConfig,
    *,
    calendar: Optional[MarketCalendar] = None,
    alias_rules: Optional[Sequence[AliasRule]] = None,
    variety_gate_enabled: bool = True,
    freshness_gate_enabled: bool = True,
    abstention_gates_enabled: bool = True,
    freight_mode: str = "whole_truck",
    source_priority: Sequence[str] = DEFAULT_SOURCE_PRIORITY,
) -> Dict[str, Any]:
    """Compute decisions for day `eval_day` using STRICTLY price_date <= eval_day - 1.

    Exposed separately so anti-lookahead tests can mutate any date >= eval_day and verify
    identical decision output bit-for-bit.
    """
    strict_past = [r for r in all_records if r.price_date < eval_day]
    mandi_inputs = _build_mandi_inputs_strict_past(
        strict_past,
        eval_day,
        config=config,
        alias_rules=alias_rules,
        variety_gate_enabled=variety_gate_enabled,
        source_priority=source_priority,
    )

    req = ComparisonRequest(
        crop=config.crop,
        variety=config.variety,
        quantity_qtl=config.quantity_qtl,
        dispatch_date=eval_day,
        mandis=mandi_inputs,
        target_unit=config.target_unit,
        vehicle_capacity_qtl=config.vehicle_capacity_qtl,
        spoilage_rate=config.spoilage_rate,
        rate_per_km=config.rate_per_km,
        round_trip=config.round_trip,
        freight_mode=freight_mode,
        variety_gate_enabled=variety_gate_enabled,
        freshness_gate_enabled=freshness_gate_enabled,
        abstention_gates_enabled=abstention_gates_enabled,
        calendar=calendar,
        alias_rules=alias_rules,
    )
    res = evaluate_comparison(req)

    # Strictly variety-eligible subset for Baselines B and C (never bypasses Gate 1)
    if variety_gate_enabled:
        strict_inputs = mandi_inputs
    else:
        strict_inputs = _build_mandi_inputs_strict_past(
            strict_past,
            eval_day,
            config=config,
            alias_rules=alias_rules,
            variety_gate_enabled=True,
            source_priority=source_priority,
        )

    eligible_past = [
        m for m in strict_inputs
        if match_variety(
            target_commodity=config.crop,
            target_variety=config.variety,
            raw_commodity=m.commodity,
            raw_variety=m.variety,
            target_unit=config.target_unit,
            raw_unit=m.unit,
            alias_rules=alias_rules,
            gate_enabled=True,
        ).eligible
    ]

    # Baseline A: Always Nearest
    baseline_a_mandi = config.nearest_mandi_id

    # Baseline B: Always Highest Previous Modal Price (variety-eligible)
    baseline_b_mandi = (
        max(eligible_past, key=lambda m: (m.modal_price, -m.one_way_km)).mandi_id
        if eligible_past
        else None
    )

    # Baseline C: Net-Cash Only, ungated (variety-eligible, zero freshness/V80/lead/win-rate gates)
    baseline_c_mandi = None
    if eligible_past:
        best_c_cash = float("-inf")
        for m in eligible_past:
            t_c, _ = resolve_freight_cost(
                m.one_way_km,
                quantity_qtl=config.quantity_qtl,
                rate_per_km=config.rate_per_km,
                round_trip=config.round_trip,
                freight_mode="whole_truck",
                reference_capacity_qtl=config.vehicle_capacity_qtl,
            )
            c_cash = compute_net_cash(
                quantity_qtl=config.quantity_qtl,
                modal_price=m.modal_price,
                truck_cost=t_c,
                spoilage_rate=config.spoilage_rate,
                commission_rate=m.commission_rate,
                hamali_per_qtl=m.hamali_per_qtl,
                tolai_per_qtl=m.tolai_per_qtl,
                freight_mode="whole_truck",
                round_trip=config.round_trip,
            ).net_cash_rs
            if c_cash > best_c_cash:
                best_c_cash = c_cash
                baseline_c_mandi = m.mandi_id

    chosen_mandi = (
        config.nearest_mandi_id
        if res.is_abstained or res.recommended_mandi_id is None
        else res.recommended_mandi_id
    )
    leader_eval = res.eligible_mandis[0] if res.eligible_mandis else None
    raw_leader_mandi = res.recommended_mandi_id
    leader_strict_eligible = (
        leader_eval.variety_match.state in {VarietyState.EXACT_MATCH, VarietyState.CLOSE_MATCH}
        if leader_eval is not None
        else False
    )

    return {
        "eval_day": eval_day.isoformat(),
        "has_eligible_data": len(eligible_past) > 0,
        "verdict": res.verdict.value,
        "verdict_label_full": res.verdict_label_full,
        "is_abstained": res.is_abstained,
        "raw_leader_mandi": raw_leader_mandi,
        "raw_leader_commodity": leader_eval.variety_match.raw_commodity if leader_eval else None,
        "raw_leader_variety": leader_eval.variety_match.raw_variety if leader_eval else None,
        "raw_leader_unit": leader_eval.variety_match.raw_unit if leader_eval else None,
        "raw_leader_variety_state": leader_eval.variety_match.state.value if leader_eval else None,
        "raw_leader_variety_eligible_strict": leader_strict_eligible,
        "chosen_mandi": chosen_mandi,
        "baseline_a_mandi": baseline_a_mandi,
        "baseline_b_mandi": baseline_b_mandi,
        "baseline_c_mandi": baseline_c_mandi,
        "leader_price_date": leader_eval.price_date.isoformat() if leader_eval else None,
        "leader_gap_days": leader_eval.freshness.trading_day_gap if leader_eval else None,
    }


def _summarize_strategy(
    name: str,
    regrets: Sequence[float],
    cash_values: Sequence[float],
    full_cash_values: Sequence[float],
    *,
    abstentions: int,
    covered_days: int,
    total_days: int,
    is_reference: bool = False,
    track_abstention: bool = True,
) -> Dict[str, Any]:
    n = len(regrets)
    avg_regret = sum(regrets) / n if n > 0 else None
    savings_vs = (
        sum(f - b for f, b in zip(full_cash_values, cash_values)) / n
        if (n > 0 and not is_reference)
        else (0.0 if is_reference else None)
    )
    coverage_pct = (covered_days / total_days) * 100.0 if total_days > 0 else 0.0
    abstention_pct = (
        (abstentions / total_days) * 100.0
        if (total_days > 0 and track_abstention)
        else None
    )
    actionable_pct = (100.0 - abstention_pct) if abstention_pct is not None else None
    return {
        "strategy": name,
        "evaluated_days": n,
        "avg_regret_rs": round(avg_regret, 2) if avg_regret is not None else None,
        "net_savings_full_vs_strategy_rs": round(savings_vs, 2) if savings_vs is not None else None,
        "coverage_pct": round(coverage_pct, 2),
        "abstention_pct": round(abstention_pct, 2) if abstention_pct is not None else None,
        "actionable_recommendation_rate_pct": round(actionable_pct, 2) if actionable_pct is not None else None,
    }


def run_walk_forward_backtest(
    records: Sequence[HistoricalRecord],
    *,
    config: Optional[BacktestConfig] = None,
    calendar: Optional[MarketCalendar] = None,
    alias_rules: Optional[Sequence[AliasRule]] = None,
    source_priority: Sequence[str] = DEFAULT_SOURCE_PRIORITY,
) -> Dict[str, Any]:
    """Run the 30-day walk-forward backtest across all 3 baselines, Full BhavDisha & 4 ablations."""
    cfg = config or BacktestConfig()
    cal = calendar or MarketCalendar()

    def _match_rank(rec: HistoricalRecord) -> int:
        vm = _strict_variety_match(rec, cfg, alias_rules)
        if vm.state == VarietyState.EXACT_MATCH:
            return 0
        if vm.state == VarietyState.CLOSE_MATCH:
            return 1
        return 2

    # Build deduplicated, strictly matched (commodity, variety, unit) day-t observations
    raw_matched_by_date_mandi: Dict[date, Dict[str, List[HistoricalRecord]]] = {}
    all_raw_dates = sorted({r.price_date for r in records if _is_valid_record(r)})
    for rec in records:
        if not _is_valid_record(rec):
            continue
        if _strict_variety_match(rec, cfg, alias_rules).eligible:
            raw_matched_by_date_mandi.setdefault(rec.price_date, {}).setdefault(rec.mandi_id, []).append(rec)

    matched_by_date: Dict[date, Dict[str, HistoricalRecord]] = {
        d: {
            mid: _pick_preferred_record(cands, match_rank_fn=_match_rank, source_priority=source_priority)
            for mid, cands in m_map.items()
        }
        for d, m_map in raw_matched_by_date_mandi.items()
    }

    all_dates = sorted(matched_by_date.keys())
    if len(all_dates) <= cfg.min_prior_days:
        raise ValueError(
            f"Insufficient history: found {len(all_dates)} unique valid matched trading dates "
            f"for {cfg.crop}/{cfg.variety} ({cfg.target_unit}), "
            f"need > {cfg.min_prior_days} prior days for walk-forward evaluation."
        )

    candidate_eval_dates = all_dates[cfg.min_prior_days :]
    eval_dates = candidate_eval_dates[-cfg.eval_days :]
    total_candidate_days = len(eval_dates)

    # Accumulators
    replay_rows: List[Dict[str, Any]] = []
    excluded_days: List[Dict[str, Any]] = []

    strategy_keys = (
        "baseline_a_nearest",
        "baseline_b_highest_modal",
        "baseline_c_net_cash_ungated",
        "full_bhavdisha",
        "ablation_freshness_v80_off",
        "ablation_abstention_off",
        "ablation_per_quintal_freight",
    )
    strat_regrets: Dict[str, List[float]] = {k: [] for k in strategy_keys}
    strat_cash: Dict[str, List[float]] = {k: [] for k in strategy_keys}
    strat_abstentions: Dict[str, int] = {k: 0 for k in strategy_keys}
    strat_coverage: Dict[str, int] = {k: 0 for k in strategy_keys}

    highest_quote_loses_count = 0
    highest_quote_checked_days = 0
    variety_flips: List[Dict[str, Any]] = []

    for eval_day in eval_dates:
        day_t_matched = matched_by_date.get(eval_day, {})
        eligible_day_t: Dict[str, float] = {
            mid: _realized_cash(rec, cfg) for mid, rec in day_t_matched.items()
        }
        eligible_day_t_modal: Dict[str, float] = {
            mid: rec.modal_price for mid, rec in day_t_matched.items()
        }

        if not eligible_day_t:
            excluded_days.append(
                {
                    "eval_day": eval_day.isoformat(),
                    "reason": "no_matched_day_t_records",
                    "missing_strategies": list(strategy_keys),
                }
            )
            continue

        # 1. Full BhavDisha + Baselines A, B, C (strictly using price_date <= t - 1)
        full_dec = decide_single_day(
            eval_day, records, cfg, calendar=cal, alias_rules=alias_rules,
            variety_gate_enabled=True, freshness_gate_enabled=True,
            abstention_gates_enabled=True, freight_mode="whole_truck",
            source_priority=source_priority,
        )
        # 2. Ablation: Freshness & V80 OFF
        ab_fresh_dec = decide_single_day(
            eval_day, records, cfg, calendar=cal, alias_rules=alias_rules,
            variety_gate_enabled=True, freshness_gate_enabled=False,
            abstention_gates_enabled=True, freight_mode="whole_truck",
            source_priority=source_priority,
        )
        # 3. Ablation: Abstention OFF (Gates 3 & 4 OFF)
        ab_abs_dec = decide_single_day(
            eval_day, records, cfg, calendar=cal, alias_rules=alias_rules,
            variety_gate_enabled=True, freshness_gate_enabled=True,
            abstention_gates_enabled=False, freight_mode="whole_truck",
            source_priority=source_priority,
        )
        # 4. Ablation: Per-Quintal Freight Mode
        ab_pq_dec = decide_single_day(
            eval_day, records, cfg, calendar=cal, alias_rules=alias_rules,
            variety_gate_enabled=True, freshness_gate_enabled=True,
            abstention_gates_enabled=True, freight_mode="per_quintal",
            source_priority=source_priority,
        )
        # 5. Non-Rupee Integrity Ablation: Variety Gate OFF (ONLY flips, NEVER rupees!)
        ab_var_dec = decide_single_day(
            eval_day, records, cfg, calendar=cal, alias_rules=alias_rules,
            variety_gate_enabled=False, freshness_gate_enabled=True,
            abstention_gates_enabled=True, freight_mode="whole_truck",
            source_priority=source_priority,
        )

        # Effective mandi per strategy (abstentions already fall back to nearest_mandi_id)
        strategy_choices: Dict[str, Optional[str]] = {
            "baseline_a_nearest": full_dec["baseline_a_mandi"],
            "baseline_b_highest_modal": full_dec["baseline_b_mandi"],
            "baseline_c_net_cash_ungated": full_dec["baseline_c_mandi"],
            "full_bhavdisha": full_dec["chosen_mandi"],
            "ablation_freshness_v80_off": ab_fresh_dec["chosen_mandi"],
            "ablation_abstention_off": ab_abs_dec["chosen_mandi"],
            "ablation_per_quintal_freight": ab_pq_dec["chosen_mandi"],
        }
        strategy_has_past: Dict[str, bool] = {
            "baseline_a_nearest": True,
            "baseline_b_highest_modal": full_dec["has_eligible_data"] and full_dec["baseline_b_mandi"] is not None,
            "baseline_c_net_cash_ungated": full_dec["has_eligible_data"] and full_dec["baseline_c_mandi"] is not None,
            "full_bhavdisha": full_dec["has_eligible_data"],
            "ablation_freshness_v80_off": ab_fresh_dec["has_eligible_data"],
            "ablation_abstention_off": ab_abs_dec["has_eligible_data"],
            "ablation_per_quintal_freight": ab_pq_dec["has_eligible_data"],
        }

        # Update per-strategy valid matched coverage over all candidate evaluation days
        missing_for_day: Dict[str, str] = {}
        for k in strategy_keys:
            chosen = strategy_choices[k]
            if not strategy_has_past[k] or chosen is None:
                missing_for_day[k] = "missing_matched_past_data"
            elif chosen not in eligible_day_t:
                missing_for_day[k] = f"missing_realized_price:{chosen}"
            else:
                strat_coverage[k] += 1

        # Never substitute hindsight-best earnings for missing realized prices.
        # Exclude day t from ALL strategies if any strategy lacks a valid realized price
        # or if the specified nearest-mandi fallback is unavailable on day t.
        if cfg.nearest_mandi_id not in eligible_day_t or missing_for_day:
            reason = (
                "missing_nearest_mandi_day_t"
                if cfg.nearest_mandi_id not in eligible_day_t
                else "missing_strategy_matched_data"
            )
            excluded_days.append(
                {
                    "eval_day": eval_day.isoformat(),
                    "reason": reason,
                    "missing_strategies": missing_for_day,
                    "available_day_t_mandis": sorted(eligible_day_t.keys()),
                }
            )
            continue

        hindsight_mandi, hindsight_cash = max(eligible_day_t.items(), key=lambda kv: kv[1])

        # Check how often highest-quoted mandi loses on net cash on real data (Sec 1.2)
        if len(eligible_day_t) >= 2:
            highest_quote_checked_days += 1
            hq_mandi = max(eligible_day_t_modal.items(), key=lambda kv: kv[1])[0]
            if eligible_day_t[hq_mandi] < hindsight_cash - 1e-9:
                highest_quote_loses_count += 1

        day_scores = {k: eligible_day_t[strategy_choices[k]] for k in strategy_keys}  # type: ignore[index]
        c_a = day_scores["baseline_a_nearest"]
        c_b = day_scores["baseline_b_highest_modal"]
        c_c = day_scores["baseline_c_net_cash_ungated"]
        c_full = day_scores["full_bhavdisha"]
        c_ab_fresh = day_scores["ablation_freshness_v80_off"]
        c_ab_abs = day_scores["ablation_abstention_off"]
        c_ab_pq = day_scores["ablation_per_quintal_freight"]

        day_decs = {
            "full_bhavdisha": full_dec,
            "ablation_freshness_v80_off": ab_fresh_dec,
            "ablation_abstention_off": ab_abs_dec,
            "ablation_per_quintal_freight": ab_pq_dec,
        }

        for k, cash_val in day_scores.items():
            strat_cash[k].append(cash_val)
            strat_regrets[k].append(hindsight_cash - cash_val)
        for k, dec in day_decs.items():
            if dec["is_abstained"]:
                strat_abstentions[k] += 1

        # Non-rupee variety integrity check using the exact row chosen by ab_var_dec
        ungated_pick = ab_var_dec["raw_leader_mandi"]
        is_variety_flip = False
        if ungated_pick is not None and not ab_var_dec["raw_leader_variety_eligible_strict"]:
            is_variety_flip = True
            variety_flips.append(
                {
                    "eval_day": eval_day.isoformat(),
                    "recommended_mandi_id": ungated_pick,
                    "raw_variety": ab_var_dec["raw_leader_variety"],
                    "variety_state": ab_var_dec["raw_leader_variety_state"],
                }
            )

        replay_rows.append(
            {
                "eval_day": eval_day.isoformat(),
                "hindsight_best_mandi": hindsight_mandi,
                "hindsight_best_cash_rs": round(hindsight_cash, 2),
                "baseline_a_mandi": full_dec["baseline_a_mandi"],
                "baseline_a_cash_rs": round(c_a, 2),
                "baseline_b_mandi": full_dec["baseline_b_mandi"],
                "baseline_b_cash_rs": round(c_b, 2),
                "baseline_c_mandi": full_dec["baseline_c_mandi"],
                "baseline_c_cash_rs": round(c_c, 2),
                "full_verdict": full_dec["verdict_label_full"],
                "full_abstained": full_dec["is_abstained"],
                "full_chosen_mandi": full_dec["chosen_mandi"],
                "full_cash_rs": round(c_full, 2),
                "full_regret_rs": round(hindsight_cash - c_full, 2),
                "ab_freshness_off_regret_rs": round(hindsight_cash - c_ab_fresh, 2),
                "ab_abstention_off_regret_rs": round(hindsight_cash - c_ab_abs, 2),
                "ab_per_quintal_regret_rs": round(hindsight_cash - c_ab_pq, 2),
                "ab_variety_off_flip": is_variety_flip,
            }
        )

    n_eval = len(replay_rows)
    full_cash_list = strat_cash["full_bhavdisha"]
    full_avg_regret = (
        sum(strat_regrets["full_bhavdisha"]) / n_eval if n_eval > 0 else None
    )

    strategies = {
        "baseline_a_nearest": _summarize_strategy(
            "Baseline A — Always Nearest",
            strat_regrets["baseline_a_nearest"],
            strat_cash["baseline_a_nearest"],
            full_cash_list,
            abstentions=0,
            covered_days=strat_coverage["baseline_a_nearest"],
            total_days=total_candidate_days,
            track_abstention=False,
        ),
        "baseline_b_highest_modal": _summarize_strategy(
            "Baseline B — Always Highest Modal",
            strat_regrets["baseline_b_highest_modal"],
            strat_cash["baseline_b_highest_modal"],
            full_cash_list,
            abstentions=0,
            covered_days=strat_coverage["baseline_b_highest_modal"],
            total_days=total_candidate_days,
            track_abstention=False,
        ),
        "baseline_c_net_cash_ungated": _summarize_strategy(
            "Baseline C — Net-Cash Only (Ungated)",
            strat_regrets["baseline_c_net_cash_ungated"],
            strat_cash["baseline_c_net_cash_ungated"],
            full_cash_list,
            abstentions=0,
            covered_days=strat_coverage["baseline_c_net_cash_ungated"],
            total_days=total_candidate_days,
            track_abstention=False,
        ),
        "full_bhavdisha": _summarize_strategy(
            "Full BhavDisha",
            strat_regrets["full_bhavdisha"],
            full_cash_list,
            full_cash_list,
            abstentions=strat_abstentions["full_bhavdisha"],
            covered_days=strat_coverage["full_bhavdisha"],
            total_days=total_candidate_days,
            is_reference=True,
            track_abstention=True,
        ),
    }
    # Use evaluated_days (not candidate days) as the denominator for abstention rate
    if n_eval > 0:
        full_abs_pct = (strat_abstentions["full_bhavdisha"] / n_eval) * 100.0
        strategies["full_bhavdisha"]["abstention_pct"] = round(full_abs_pct, 2)
        strategies["full_bhavdisha"]["actionable_recommendation_rate_pct"] = round(100.0 - full_abs_pct, 2)
    else:
        strategies["full_bhavdisha"]["abstention_pct"] = None
        strategies["full_bhavdisha"]["actionable_recommendation_rate_pct"] = None

    def _ablation_entry(label: str, key: str) -> Dict[str, Any]:
        n = len(strat_regrets[key])
        avg_reg = sum(strat_regrets[key]) / n if n > 0 else None
        reg_delta = (
            (avg_reg - full_avg_regret)
            if (avg_reg is not None and full_avg_regret is not None)
            else None
        )
        abs_pct = (strat_abstentions[key] / n * 100.0) if n > 0 else None
        return {
            "configuration": label,
            "evaluated_days": n,
            "coverage_pct": round((strat_coverage[key] / total_candidate_days) * 100.0, 2)
            if total_candidate_days > 0
            else 0.0,
            "avg_regret_rs": round(avg_reg, 2) if avg_reg is not None else None,
            "change_vs_full_rs": round(reg_delta, 2) if reg_delta is not None else None,
            "abstention_pct": round(abs_pct, 2) if abs_pct is not None else None,
        }

    rupee_ablations = {
        "full_bhavdisha_reference": {
            "configuration": "Full BhavDisha (Reference)",
            "evaluated_days": n_eval,
            "coverage_pct": strategies["full_bhavdisha"]["coverage_pct"],
            "avg_regret_rs": round(full_avg_regret, 2) if full_avg_regret is not None else None,
            "change_vs_full_rs": 0.0 if full_avg_regret is not None else None,
            "abstention_pct": strategies["full_bhavdisha"]["abstention_pct"],
        },
        "freshness_v80_off": _ablation_entry("Freshness & V80 OFF", "ablation_freshness_v80_off"),
        "abstention_off": _ablation_entry("Abstention OFF (Gates 3 & 4 OFF)", "ablation_abstention_off"),
        "per_quintal_freight": _ablation_entry("Per-Quintal Freight Mode", "ablation_per_quintal_freight"),
    }

    variety_integrity_ablation = {
        "metric": "Mismatched-Variety Recommendation Flips (Variety Gate OFF)",
        "flip_count": len(variety_flips),
        "evaluated_days": n_eval,
        "flip_pct": round((len(variety_flips) / n_eval) * 100.0, 2) if n_eval > 0 else 0.0,
        "flips": variety_flips,
        "note": (
            "Reported as recommendation flips rather than rupees because a Red onion lot "
            "cannot earn a Local onion price."
        ),
    }

    return {
        "schema_version": "1.1",
        "anti_lookahead_enforced": True,
        "frozen_config": cfg.to_frozen_dict(),
        "snapshot_date_range": {
            "start": all_dates[0].isoformat(),
            "end": all_dates[-1].isoformat(),
            "total_unique_trading_days": len(all_dates),
            "total_raw_unique_dates": len(all_raw_dates),
        },
        "evaluation_window": {
            "start": replay_rows[0]["eval_day"] if replay_rows else None,
            "end": replay_rows[-1]["eval_day"] if replay_rows else None,
            "candidate_eval_days": total_candidate_days,
            "evaluated_trading_days": n_eval,
            "excluded_days_count": len(excluded_days),
            "excluded_days": excluded_days,
        },
        "highest_quote_loses_on_net_cash": {
            "count": highest_quote_loses_count,
            "checked_days": highest_quote_checked_days,
            "pct": round((highest_quote_loses_count / highest_quote_checked_days) * 100.0, 2)
            if highest_quote_checked_days > 0
            else None,
        },
        "strategies": strategies,
        "rupee_regret_ablations": rupee_ablations,
        "variety_gate_integrity_ablation": variety_integrity_ablation,
        "replay": replay_rows,
    }


def write_backtest_artifacts(
    backtest_result: Dict[str, Any],
    *,
    results_json_path: str | Path = "backtest_results.json",
    replay_csv_path: str | Path = "backtest_replay.csv",
) -> Tuple[Path, Path]:
    """Write backtest_results.json and backtest_replay.csv."""
    json_path = Path(results_json_path)
    csv_path = Path(replay_csv_path)

    payload = {k: v for k, v in backtest_result.items() if k != "replay"}
    with json_path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)

    rows = backtest_result.get("replay", [])
    if rows:
        fieldnames = list(rows[0].keys())
        with csv_path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
    return json_path, csv_path


def get_backtest_evidence(results_json_path: str | Path = "backtest_results.json") -> Dict[str, Any]:
    """Day-1 contract entrypoint returning saved backtest evidence JSON."""
    path = Path(results_json_path)
    if not path.exists():
        raise FileNotFoundError(
            f"{path} not found. Run walk-forward backtest against Member 1's real 90+ trading-day dataset first."
        )
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="BhavDisha 30-day walk-forward backtester")
    parser.add_argument("--data", required=True, help="Path to Member 1's 90+ trading-day snapshot CSV")
    parser.add_argument("--calendar", default=None, help="Path to market_calendar.csv")
    parser.add_argument("--aliases", default=None, help="Path to variety_aliases.csv")
    parser.add_argument("--out-json", default="backtest_results.json")
    parser.add_argument("--out-csv", default="backtest_replay.csv")
    args = parser.parse_args(argv)

    records = load_historical_records_csv(args.data)
    cal = MarketCalendar.from_csv(args.calendar) if args.calendar else MarketCalendar()
    aliases = load_variety_aliases_csv(args.aliases) if args.aliases else None
    result = run_walk_forward_backtest(records, calendar=cal, alias_rules=aliases)
    write_backtest_artifacts(result, results_json_path=args.out_json, replay_csv_path=args.out_csv)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
