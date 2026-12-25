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
from dataclasses import dataclass
from datetime import date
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
    load_variety_aliases_csv,
    match_variety,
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


def _build_mandi_inputs_strict_past(
    past_records: Sequence[HistoricalRecord],
    eval_day: date,
) -> List[MandiQuoteInput]:
    """Build MandiQuoteInput per mandi using STRICTLY records with price_date < eval_day."""
    by_mandi: Dict[str, List[HistoricalRecord]] = {}
    for rec in past_records:
        if rec.price_date >= eval_day:
            # Defense-in-depth anti-lookahead guard
            raise AssertionError(
                f"Lookahead leakage detected: record date {rec.price_date} >= eval_day {eval_day}"
            )
        by_mandi.setdefault(rec.mandi_id, []).append(rec)

    inputs: List[MandiQuoteInput] = []
    for mandi_id in sorted(by_mandi.keys()):
        rows = sorted(by_mandi[mandi_id], key=lambda r: r.price_date)
        latest = rows[-1]
        price_hist = {r.price_date: r.modal_price for r in rows}
        arr_hist = {r.price_date: r.arrivals_tonnes for r in rows}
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
) -> Dict[str, Any]:
    """Compute decisions for day `eval_day` using STRICTLY price_date <= eval_day - 1.

    Exposed separately so anti-lookahead tests can mutate any date >= eval_day and verify
    identical decision output bit-for-bit.
    """
    strict_past = [r for r in all_records if r.price_date < eval_day]
    mandi_inputs = _build_mandi_inputs_strict_past(strict_past, eval_day)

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

    # Variety-eligible subset for Baselines B and C
    eligible_past = [
        m for m in mandi_inputs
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
    raw_leader_mandi = res.recommended_mandi_id

    return {
        "eval_day": eval_day.isoformat(),
        "has_eligible_data": len(eligible_past) > 0,
        "verdict": res.verdict.value,
        "verdict_label_full": res.verdict_label_full,
        "is_abstained": res.is_abstained,
        "raw_leader_mandi": raw_leader_mandi,
        "chosen_mandi": chosen_mandi,
        "baseline_a_mandi": baseline_a_mandi,
        "baseline_b_mandi": baseline_b_mandi,
        "baseline_c_mandi": baseline_c_mandi,
        "leader_price_date": res.eligible_mandis[0].price_date.isoformat() if res.eligible_mandis else None,
        "leader_gap_days": res.eligible_mandis[0].freshness.trading_day_gap if res.eligible_mandis else None,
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
) -> Dict[str, Any]:
    """Run the 30-day walk-forward backtest across all 3 baselines, Full BhavDisha & 4 ablations."""
    cfg = config or BacktestConfig()
    cal = calendar or MarketCalendar()

    all_dates = sorted({r.price_date for r in records})
    if len(all_dates) <= cfg.min_prior_days:
        raise ValueError(
            f"Insufficient history: found {len(all_dates)} unique trading dates, "
            f"need > {cfg.min_prior_days} prior days for walk-forward evaluation."
        )

    candidate_eval_dates = all_dates[cfg.min_prior_days :]
    eval_dates = candidate_eval_dates[-cfg.eval_days :]

    # Index day-t realized records
    records_by_date: Dict[date, Dict[str, HistoricalRecord]] = {}
    for rec in records:
        records_by_date.setdefault(rec.price_date, {})[rec.mandi_id] = rec

    # Accumulators
    replay_rows: List[Dict[str, Any]] = []

    strat_regrets: Dict[str, List[float]] = {
        "baseline_a_nearest": [],
        "baseline_b_highest_modal": [],
        "baseline_c_net_cash_ungated": [],
        "full_bhavdisha": [],
        "ablation_freshness_v80_off": [],
        "ablation_abstention_off": [],
        "ablation_per_quintal_freight": [],
    }
    strat_cash: Dict[str, List[float]] = {k: [] for k in strat_regrets}
    strat_abstentions: Dict[str, int] = {k: 0 for k in strat_regrets}
    strat_coverage: Dict[str, int] = {k: 0 for k in strat_regrets}

    highest_quote_loses_count = 0
    highest_quote_checked_days = 0
    variety_flips: List[Dict[str, Any]] = []

    for eval_day in eval_dates:
        day_t_map = records_by_date.get(eval_day, {})

        # Compute hindsight best among variety-eligible mandis on day t
        eligible_day_t: Dict[str, float] = {}
        eligible_day_t_modal: Dict[str, float] = {}
        for mandi_id, rec in day_t_map.items():
            vm = match_variety(
                target_commodity=cfg.crop,
                target_variety=cfg.variety,
                raw_commodity=rec.commodity,
                raw_variety=rec.variety,
                target_unit=cfg.target_unit,
                raw_unit=rec.unit,
                alias_rules=alias_rules,
                gate_enabled=True,
            )
            if vm.eligible:
                eligible_day_t[mandi_id] = _realized_cash(rec, cfg)
                eligible_day_t_modal[mandi_id] = rec.modal_price

        if not eligible_day_t:
            continue

        hindsight_mandi, hindsight_cash = max(eligible_day_t.items(), key=lambda kv: kv[1])

        # Check how often highest-quoted mandi loses on net cash on real data (Sec 1.2)
        if len(eligible_day_t) >= 2:
            highest_quote_checked_days += 1
            hq_mandi = max(eligible_day_t_modal.items(), key=lambda kv: kv[1])[0]
            if eligible_day_t[hq_mandi] < hindsight_cash - 1e-9:
                highest_quote_loses_count += 1

        # 1. Full BhavDisha + Baselines A, B, C (strictly using price_date <= t - 1)
        full_dec = decide_single_day(
            eval_day, records, cfg, calendar=cal, alias_rules=alias_rules,
            variety_gate_enabled=True, freshness_gate_enabled=True,
            abstention_gates_enabled=True, freight_mode="whole_truck",
        )
        # 2. Ablation: Freshness & V80 OFF
        ab_fresh_dec = decide_single_day(
            eval_day, records, cfg, calendar=cal, alias_rules=alias_rules,
            variety_gate_enabled=True, freshness_gate_enabled=False,
            abstention_gates_enabled=True, freight_mode="whole_truck",
        )
        # 3. Ablation: Abstention OFF (Gates 3 & 4 OFF)
        ab_abs_dec = decide_single_day(
            eval_day, records, cfg, calendar=cal, alias_rules=alias_rules,
            variety_gate_enabled=True, freshness_gate_enabled=True,
            abstention_gates_enabled=False, freight_mode="whole_truck",
        )
        # 4. Ablation: Per-Quintal Freight Mode
        ab_pq_dec = decide_single_day(
            eval_day, records, cfg, calendar=cal, alias_rules=alias_rules,
            variety_gate_enabled=True, freshness_gate_enabled=True,
            abstention_gates_enabled=True, freight_mode="per_quintal",
        )
        # 5. Non-Rupee Integrity Ablation: Variety Gate OFF (ONLY flips, NEVER rupees!)
        ab_var_dec = decide_single_day(
            eval_day, records, cfg, calendar=cal, alias_rules=alias_rules,
            variety_gate_enabled=False, freshness_gate_enabled=True,
            abstention_gates_enabled=True, freight_mode="whole_truck",
        )

        # Score realized day-t cash (fall back to nearest if chosen mandi has no day-t quote)
        def _score(mandi_id: Optional[str]) -> float:
            if mandi_id and mandi_id in eligible_day_t:
                return eligible_day_t[mandi_id]
            return eligible_day_t.get(cfg.nearest_mandi_id, hindsight_cash)

        c_a = _score(full_dec["baseline_a_mandi"])
        c_b = _score(full_dec["baseline_b_mandi"])
        c_c = _score(full_dec["baseline_c_mandi"])
        c_full = _score(full_dec["chosen_mandi"])
        c_ab_fresh = _score(ab_fresh_dec["chosen_mandi"])
        c_ab_abs = _score(ab_abs_dec["chosen_mandi"])
        c_ab_pq = _score(ab_pq_dec["chosen_mandi"])

        day_scores = {
            "baseline_a_nearest": c_a,
            "baseline_b_highest_modal": c_b,
            "baseline_c_net_cash_ungated": c_c,
            "full_bhavdisha": c_full,
            "ablation_freshness_v80_off": c_ab_fresh,
            "ablation_abstention_off": c_ab_abs,
            "ablation_per_quintal_freight": c_ab_pq,
        }
        day_decs = {
            "full_bhavdisha": full_dec,
            "ablation_freshness_v80_off": ab_fresh_dec,
            "ablation_abstention_off": ab_abs_dec,
            "ablation_per_quintal_freight": ab_pq_dec,
        }

        for k, cash_val in day_scores.items():
            strat_cash[k].append(cash_val)
            strat_regrets[k].append(hindsight_cash - cash_val)
            if full_dec["has_eligible_data"]:
                strat_coverage[k] += 1
        for k, dec in day_decs.items():
            if dec["is_abstained"]:
                strat_abstentions[k] += 1

        # Non-rupee variety integrity check: did ungated leader pick a mismatched/unknown mandi?
        ungated_pick = ab_var_dec["raw_leader_mandi"]
        is_variety_flip = False
        if ungated_pick is not None:
            past_pick_rows = [
                r for r in records if r.price_date < eval_day and r.mandi_id == ungated_pick
            ]
            if past_pick_rows:
                latest_pick = max(past_pick_rows, key=lambda r: r.price_date)
                vm_pick = match_variety(
                    target_commodity=cfg.crop,
                    target_variety=cfg.variety,
                    raw_commodity=latest_pick.commodity,
                    raw_variety=latest_pick.variety,
                    target_unit=cfg.target_unit,
                    raw_unit=latest_pick.unit,
                    alias_rules=alias_rules,
                    gate_enabled=True,
                )
                if not vm_pick.eligible:
                    is_variety_flip = True
                    variety_flips.append(
                        {
                            "eval_day": eval_day.isoformat(),
                            "recommended_mandi_id": ungated_pick,
                            "raw_variety": latest_pick.variety,
                            "variety_state": vm_pick.state.value,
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
            total_days=n_eval,
            track_abstention=False,
        ),
        "baseline_b_highest_modal": _summarize_strategy(
            "Baseline B — Always Highest Modal",
            strat_regrets["baseline_b_highest_modal"],
            strat_cash["baseline_b_highest_modal"],
            full_cash_list,
            abstentions=0,
            covered_days=strat_coverage["baseline_b_highest_modal"],
            total_days=n_eval,
            track_abstention=False,
        ),
        "baseline_c_net_cash_ungated": _summarize_strategy(
            "Baseline C — Net-Cash Only (Ungated)",
            strat_regrets["baseline_c_net_cash_ungated"],
            strat_cash["baseline_c_net_cash_ungated"],
            full_cash_list,
            abstentions=0,
            covered_days=strat_coverage["baseline_c_net_cash_ungated"],
            total_days=n_eval,
            track_abstention=False,
        ),
        "full_bhavdisha": _summarize_strategy(
            "Full BhavDisha",
            strat_regrets["full_bhavdisha"],
            full_cash_list,
            full_cash_list,
            abstentions=strat_abstentions["full_bhavdisha"],
            covered_days=strat_coverage["full_bhavdisha"],
            total_days=n_eval,
            is_reference=True,
            track_abstention=True,
        ),
    }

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
            "avg_regret_rs": round(avg_reg, 2) if avg_reg is not None else None,
            "change_vs_full_rs": round(reg_delta, 2) if reg_delta is not None else None,
            "abstention_pct": round(abs_pct, 2) if abs_pct is not None else None,
        }

    rupee_ablations = {
        "full_bhavdisha_reference": {
            "configuration": "Full BhavDisha (Reference)",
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
        "schema_version": "1.0",
        "anti_lookahead_enforced": True,
        "frozen_config": cfg.to_frozen_dict(),
        "snapshot_date_range": {
            "start": all_dates[0].isoformat(),
            "end": all_dates[-1].isoformat(),
            "total_unique_trading_days": len(all_dates),
        },
        "evaluation_window": {
            "start": replay_rows[0]["eval_day"] if replay_rows else None,
            "end": replay_rows[-1]["eval_day"] if replay_rows else None,
            "evaluated_trading_days": n_eval,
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
