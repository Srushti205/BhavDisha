"""Pillar 2: Whole-Truck Pocket-Cash Decision Engine.

Pure Python, zero web imports. Implements exact formulas from BhavDisha Spec Section 4.4:
  - Cash in Hand:           Cash = Q * (1 - s) * P * (1 - c) - Q * (h + w) - T
  - Break-Even Price:       P_BE = (TargetCash + Q * (h + w) + T) / [Q * (1 - s) * (1 - c)]
  - Extra Profit / Quintal: U = (1 - s_far)*(1 - c_far)*P_far - (1 - s_loc)*(1 - c_loc)*P_loc
                                - [(h_far + w_far) - (h_loc + w_loc)]
  - Minimum Load:           Q_min = (T_far - T_loc) / U  (valid only when U > 0)
  - Per-Quintal Mode:       T_pq = Q * (average freight per quintal)
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional

# --- Defaults from Spec Section 4.3 (NABCONS 2022 & APMC published rates) ---
DEFAULT_SPOILAGE_BY_CROP: Dict[str, float] = {
    "onion": 0.0196,   # 1.96% NABCONS 2022 flat average
    "tomato": 0.0325,  # 3.25% NABCONS 2022 flat average
}
DEFAULT_HAMALI_PER_QTL: float = 3.40       # Rs./qtl (Lasalgaon APMC published onion rate)
DEFAULT_TOLAI_PER_QTL: float = 2.40        # Rs./qtl (Pune rate; h + w = 5.80 matching Sec 4.6)
LASALGAON_TOLAI_PER_QTL: float = 2.70      # Rs./qtl (Lasalgaon published range upper bound)
DEFAULT_RATE_PER_KM: float = 20.0          # Rs./km demo default
DEFAULT_VEHICLE_CAPACITY_QTL: float = 10.0  # 1-ton pickup capacity
DEFAULT_ADAT_RATE: float = 0.0             # 0% default OFF across all mandis
LASALGAON_ONION_ADAT_RATE: float = 0.04    # 4% Lasalgaon onion schedule (toggleable ON)
DEFAULT_MIN_LEAD_ABS_RS: float = 500.0
DEFAULT_MIN_LEAD_PCT: float = 0.02


@dataclass(frozen=True)
class MandiCostParams:
    """Cost and pricing inputs for one mandi."""

    mandi_id: str
    mandi_name: str
    modal_price: float
    one_way_km: float
    spoilage_rate: float = DEFAULT_SPOILAGE_BY_CROP["onion"]
    commission_rate: float = DEFAULT_ADAT_RATE
    commission_verified: bool = False
    hamali_per_qtl: float = DEFAULT_HAMALI_PER_QTL
    tolai_per_qtl: float = DEFAULT_TOLAI_PER_QTL
    transporter_quote: Optional[float] = None
    round_trip: bool = True
    rate_per_km: float = DEFAULT_RATE_PER_KM


@dataclass(frozen=True)
class CashBreakdown:
    """Complete line-by-line rupee ledger for a single mandi."""

    quantity_qtl: float
    modal_price: float
    spoilage_rate: float
    commission_rate: float
    hamali_per_qtl: float
    tolai_per_qtl: float
    saleable_qty_qtl: float
    spoilage_loss_qtl: float
    headline_gross_rs: float
    gross_after_spoilage_rs: float
    spoilage_loss_rs: float
    commission_rs: float
    hamali_rs: float
    tolai_rs: float
    handling_total_rs: float
    truck_cost_rs: float
    net_cash_rs: float
    effective_freight_per_qtl_rs: float
    freight_mode: str = "whole_truck"
    round_trip: bool = True
    freight_basis: str = "demo_rate_per_km"


@dataclass(frozen=True)
class MinLoadResult:
    """Minimum load (Q_min) needed for a farther mandi to match a nearer mandi."""

    q_min: Optional[float]
    valid: bool
    extra_profit_per_qtl: float
    freight_diff_rs: float
    vehicle_capacity_qtl: float
    exceeds_capacity: bool
    reason: str
    q_for_lead_threshold: Optional[float] = None


@dataclass(frozen=True)
class FreightComparison:
    """Side-by-side comparison of whole-vehicle T vs. per-quintal T_pq."""

    quantity_qtl: float
    whole_truck_cost_rs: float
    per_quintal_cost_rs: float
    avg_freight_per_qtl_rs: float
    effective_whole_truck_per_qtl_rs: float
    hidden_small_load_penalty_rs: float


def _validate_rates(spoilage_rate: float, commission_rate: float) -> None:
    if not (0.0 <= spoilage_rate < 1.0):
        raise ValueError(f"spoilage_rate must be in [0, 1), got {spoilage_rate}")
    if not (0.0 <= commission_rate < 1.0):
        raise ValueError(f"commission_rate must be in [0, 1), got {commission_rate}")


def _validate_non_negative(name: str, value: float) -> None:
    if value < 0.0:
        raise ValueError(f"{name} must be >= 0, got {value}")


def get_default_spoilage_rate(crop: str) -> float:
    """Return NABCONS 2022 flat spoilage rate for a supported crop."""
    key = (crop or "").strip().lower()
    if key not in DEFAULT_SPOILAGE_BY_CROP:
        raise ValueError(
            f"Unsupported crop '{crop}'. Expected one of {sorted(DEFAULT_SPOILAGE_BY_CROP)}"
        )
    return DEFAULT_SPOILAGE_BY_CROP[key]


def default_truck_cost(
    one_way_km: float,
    rate_per_km: float = DEFAULT_RATE_PER_KM,
    round_trip: bool = True,
) -> float:
    """Compute demo whole-vehicle freight: 2 * one_way_km * rate_per_km (if round trip)."""
    _validate_non_negative("one_way_km", one_way_km)
    _validate_non_negative("rate_per_km", rate_per_km)
    multiplier = 2.0 if round_trip else 1.0
    return multiplier * one_way_km * rate_per_km


def per_quintal_freight_cost(
    quantity_qtl: float,
    avg_freight_per_qtl: float,
) -> float:
    """Compute per-quintal freight comparison mode: T_pq = Q * (average freight per quintal)."""
    _validate_non_negative("quantity_qtl", quantity_qtl)
    _validate_non_negative("avg_freight_per_qtl", avg_freight_per_qtl)
    return quantity_qtl * avg_freight_per_qtl


def resolve_freight_cost(
    one_way_km: float,
    *,
    quantity_qtl: float = DEFAULT_VEHICLE_CAPACITY_QTL,
    transporter_quote: Optional[float] = None,
    rate_per_km: float = DEFAULT_RATE_PER_KM,
    round_trip: bool = True,
    freight_mode: str = "whole_truck",
    avg_freight_per_qtl: Optional[float] = None,
    reference_capacity_qtl: float = DEFAULT_VEHICLE_CAPACITY_QTL,
) -> tuple[float, str]:
    """Resolve freight cost and basis string.

    Transporter quote overrides the demo default of (2 * one_way_km * Rs. 20/km).
    In per_quintal mode, uses T_pq = Q * avg_freight_per_qtl (defaulting to whole_truck / capacity).
    """
    if transporter_quote is not None:
        _validate_non_negative("transporter_quote", transporter_quote)
        whole_truck = float(transporter_quote)
        whole_basis = "transporter_quote"
    else:
        whole_truck = default_truck_cost(one_way_km, rate_per_km=rate_per_km, round_trip=round_trip)
        whole_basis = "demo_rate_per_km"

    if freight_mode == "whole_truck":
        return whole_truck, whole_basis
    if freight_mode == "per_quintal":
        if avg_freight_per_qtl is None:
            if reference_capacity_qtl <= 0:
                raise ValueError("reference_capacity_qtl must be > 0")
            rate_pq = whole_truck / reference_capacity_qtl
        else:
            rate_pq = avg_freight_per_qtl
        return per_quintal_freight_cost(quantity_qtl, rate_pq), "per_quintal_estimate"
    raise ValueError(f"Unknown freight_mode '{freight_mode}'. Use 'whole_truck' or 'per_quintal'.")


def compare_freight_modes(
    quantity_qtl: float,
    whole_truck_cost_rs: float,
    *,
    avg_freight_per_qtl: Optional[float] = None,
    reference_capacity_qtl: float = DEFAULT_VEHICLE_CAPACITY_QTL,
) -> FreightComparison:
    """Compare whole-vehicle T against per-quintal averaging T_pq side by side."""
    if quantity_qtl <= 0:
        raise ValueError(f"quantity_qtl must be > 0, got {quantity_qtl}")
    _validate_non_negative("whole_truck_cost_rs", whole_truck_cost_rs)
    if avg_freight_per_qtl is None:
        if reference_capacity_qtl <= 0:
            raise ValueError("reference_capacity_qtl must be > 0")
        avg_pq = whole_truck_cost_rs / reference_capacity_qtl
    else:
        _validate_non_negative("avg_freight_per_qtl", avg_freight_per_qtl)
        avg_pq = avg_freight_per_qtl

    t_pq = per_quintal_freight_cost(quantity_qtl, avg_pq)
    return FreightComparison(
        quantity_qtl=quantity_qtl,
        whole_truck_cost_rs=whole_truck_cost_rs,
        per_quintal_cost_rs=t_pq,
        avg_freight_per_qtl_rs=avg_pq,
        effective_whole_truck_per_qtl_rs=whole_truck_cost_rs / quantity_qtl,
        hidden_small_load_penalty_rs=whole_truck_cost_rs - t_pq,
    )


def compute_net_cash(
    quantity_qtl: float,
    modal_price: float,
    truck_cost: float,
    *,
    spoilage_rate: float = DEFAULT_SPOILAGE_BY_CROP["onion"],
    commission_rate: float = DEFAULT_ADAT_RATE,
    hamali_per_qtl: float = DEFAULT_HAMALI_PER_QTL,
    tolai_per_qtl: float = DEFAULT_TOLAI_PER_QTL,
    freight_mode: str = "whole_truck",
    round_trip: bool = True,
    freight_basis: str = "demo_rate_per_km",
) -> CashBreakdown:
    """Compute net take-home cash in hand and full line-item ledger.

    Formula: Cash = Q * (1 - s) * P * (1 - c) - Q * (h + w) - T
    """
    _validate_non_negative("quantity_qtl", quantity_qtl)
    _validate_non_negative("modal_price", modal_price)
    _validate_non_negative("truck_cost", truck_cost)
    _validate_non_negative("hamali_per_qtl", hamali_per_qtl)
    _validate_non_negative("tolai_per_qtl", tolai_per_qtl)
    _validate_rates(spoilage_rate, commission_rate)

    saleable_qty = quantity_qtl * (1.0 - spoilage_rate)
    spoilage_loss_qtl = quantity_qtl - saleable_qty
    headline_gross = quantity_qtl * modal_price
    gross_after_spoilage = saleable_qty * modal_price
    spoilage_loss_rs = headline_gross - gross_after_spoilage
    commission_rs = gross_after_spoilage * commission_rate
    hamali_rs = quantity_qtl * hamali_per_qtl
    tolai_rs = quantity_qtl * tolai_per_qtl
    handling_total_rs = hamali_rs + tolai_rs
    net_cash = gross_after_spoilage - commission_rs - handling_total_rs - truck_cost
    eff_freight_pq = (truck_cost / quantity_qtl) if quantity_qtl > 0 else 0.0

    return CashBreakdown(
        quantity_qtl=quantity_qtl,
        modal_price=modal_price,
        spoilage_rate=spoilage_rate,
        commission_rate=commission_rate,
        hamali_per_qtl=hamali_per_qtl,
        tolai_per_qtl=tolai_per_qtl,
        saleable_qty_qtl=saleable_qty,
        spoilage_loss_qtl=spoilage_loss_qtl,
        headline_gross_rs=headline_gross,
        gross_after_spoilage_rs=gross_after_spoilage,
        spoilage_loss_rs=spoilage_loss_rs,
        commission_rs=commission_rs,
        hamali_rs=hamali_rs,
        tolai_rs=tolai_rs,
        handling_total_rs=handling_total_rs,
        truck_cost_rs=truck_cost,
        net_cash_rs=net_cash,
        effective_freight_per_qtl_rs=eff_freight_pq,
        freight_mode=freight_mode,
        round_trip=round_trip,
        freight_basis=freight_basis,
    )


def compute_break_even_price(
    target_cash: float,
    quantity_qtl: float,
    truck_cost: float,
    *,
    spoilage_rate: float = DEFAULT_SPOILAGE_BY_CROP["onion"],
    commission_rate: float = DEFAULT_ADAT_RATE,
    hamali_per_qtl: float = DEFAULT_HAMALI_PER_QTL,
    tolai_per_qtl: float = DEFAULT_TOLAI_PER_QTL,
) -> float:
    """Compute commission-aware break-even price (Rs./qtl) to match TargetCash.

    Formula: P_BE = (TargetCash + Q * (h + w) + T) / [Q * (1 - s) * (1 - c)]
    """
    if quantity_qtl <= 0.0:
        raise ValueError(f"quantity_qtl must be > 0, got {quantity_qtl}")
    _validate_non_negative("truck_cost", truck_cost)
    _validate_non_negative("hamali_per_qtl", hamali_per_qtl)
    _validate_non_negative("tolai_per_qtl", tolai_per_qtl)
    _validate_rates(spoilage_rate, commission_rate)

    numerator = target_cash + quantity_qtl * (hamali_per_qtl + tolai_per_qtl) + truck_cost
    denominator = quantity_qtl * (1.0 - spoilage_rate) * (1.0 - commission_rate)
    return numerator / denominator


def compute_extra_profit_per_qtl(
    far_price: float,
    local_price: float,
    *,
    spoilage_far: float = DEFAULT_SPOILAGE_BY_CROP["onion"],
    spoilage_local: float = DEFAULT_SPOILAGE_BY_CROP["onion"],
    commission_far: float = DEFAULT_ADAT_RATE,
    commission_local: float = DEFAULT_ADAT_RATE,
    hamali_far: float = DEFAULT_HAMALI_PER_QTL,
    tolai_far: float = DEFAULT_TOLAI_PER_QTL,
    hamali_local: float = DEFAULT_HAMALI_PER_QTL,
    tolai_local: float = DEFAULT_TOLAI_PER_QTL,
) -> float:
    """Compute marginal extra profit per quintal U (Far vs. Local).

    Formula:
      U = (1 - s_far) * (1 - c_far) * P_far
        - (1 - s_loc) * (1 - c_loc) * P_loc
        - [(h_far + w_far) - (h_loc + w_loc)]
    """
    _validate_non_negative("far_price", far_price)
    _validate_non_negative("local_price", local_price)
    _validate_rates(spoilage_far, commission_far)
    _validate_rates(spoilage_local, commission_local)

    far_net_per_qtl = (1.0 - spoilage_far) * (1.0 - commission_far) * far_price
    local_net_per_qtl = (1.0 - spoilage_local) * (1.0 - commission_local) * local_price
    handling_delta = (hamali_far + tolai_far) - (hamali_local + tolai_local)
    return far_net_per_qtl - local_net_per_qtl - handling_delta


def compute_min_load(
    far_truck_cost: float,
    local_truck_cost: float,
    extra_profit_per_qtl: float,
    *,
    vehicle_capacity_qtl: float = DEFAULT_VEHICLE_CAPACITY_QTL,
    min_lead_abs_rs: float = DEFAULT_MIN_LEAD_ABS_RS,
) -> MinLoadResult:
    """Compute Q_min = (T_far - T_loc) / U (valid only when U > 0).

    Triggers capacity warning when Q_min > vehicle_capacity_qtl.
    Also computes q_for_lead_threshold = (T_far - T_loc + min_lead_abs_rs) / U when valid.
    """
    _validate_non_negative("far_truck_cost", far_truck_cost)
    _validate_non_negative("local_truck_cost", local_truck_cost)
    if vehicle_capacity_qtl <= 0:
        raise ValueError(f"vehicle_capacity_qtl must be > 0, got {vehicle_capacity_qtl}")

    freight_diff = far_truck_cost - local_truck_cost
    if extra_profit_per_qtl <= 0.0:
        return MinLoadResult(
            q_min=None,
            valid=False,
            extra_profit_per_qtl=extra_profit_per_qtl,
            freight_diff_rs=freight_diff,
            vehicle_capacity_qtl=vehicle_capacity_qtl,
            exceeds_capacity=False,
            reason="invalid_non_positive_extra_profit_per_qtl",
            q_for_lead_threshold=None,
        )

    raw_q_min = freight_diff / extra_profit_per_qtl
    q_min = max(0.0, raw_q_min)
    q_lead = max(0.0, (freight_diff + min_lead_abs_rs) / extra_profit_per_qtl)
    exceeds = q_min > vehicle_capacity_qtl

    reason = "exceeds_vehicle_capacity" if exceeds else "within_vehicle_capacity"
    return MinLoadResult(
        q_min=q_min,
        valid=True,
        extra_profit_per_qtl=extra_profit_per_qtl,
        freight_diff_rs=freight_diff,
        vehicle_capacity_qtl=vehicle_capacity_qtl,
        exceeds_capacity=exceeds,
        reason=reason,
        q_for_lead_threshold=q_lead,
    )


def compute_min_load_between(
    far: MandiCostParams,
    local: MandiCostParams,
    *,
    vehicle_capacity_qtl: float = DEFAULT_VEHICLE_CAPACITY_QTL,
    min_lead_abs_rs: float = DEFAULT_MIN_LEAD_ABS_RS,
) -> MinLoadResult:
    """Convenience wrapper computing U and Q_min directly from two MandiCostParams."""
    u = compute_extra_profit_per_qtl(
        far_price=far.modal_price,
        local_price=local.modal_price,
        spoilage_far=far.spoilage_rate,
        spoilage_local=local.spoilage_rate,
        commission_far=far.commission_rate,
        commission_local=local.commission_rate,
        hamali_far=far.hamali_per_qtl,
        tolai_far=far.tolai_per_qtl,
        hamali_local=local.hamali_per_qtl,
        tolai_local=local.tolai_per_qtl,
    )
    t_far, _ = resolve_freight_cost(
        far.one_way_km,
        transporter_quote=far.transporter_quote,
        rate_per_km=far.rate_per_km,
        round_trip=far.round_trip,
    )
    t_loc, _ = resolve_freight_cost(
        local.one_way_km,
        transporter_quote=local.transporter_quote,
        rate_per_km=local.rate_per_km,
        round_trip=local.round_trip,
    )
    return compute_min_load(
        t_far,
        t_loc,
        u,
        vehicle_capacity_qtl=vehicle_capacity_qtl,
        min_lead_abs_rs=min_lead_abs_rs,
    )


def check_vehicle_capacity(
    quantity_qtl: float,
    vehicle_capacity_qtl: float = DEFAULT_VEHICLE_CAPACITY_QTL,
) -> Dict[str, object]:
    """Return capacity warning metadata for the requested load."""
    _validate_non_negative("quantity_qtl", quantity_qtl)
    if vehicle_capacity_qtl <= 0:
        raise ValueError(f"vehicle_capacity_qtl must be > 0, got {vehicle_capacity_qtl}")
    exceeds = quantity_qtl > vehicle_capacity_qtl
    return {
        "quantity_qtl": quantity_qtl,
        "vehicle_capacity_qtl": vehicle_capacity_qtl,
        "exceeds_capacity": exceeds,
        "overload_qtl": max(0.0, quantity_qtl - vehicle_capacity_qtl),
        "utilization_pct": (quantity_qtl / vehicle_capacity_qtl) * 100.0,
        "warning_key": "capacity_warning" if exceeds else None,
    }


def compute_quantity_curve(
    mandis: List[MandiCostParams],
    *,
    min_qty: int = 1,
    max_qty: int = 20,
    step_qty: int = 1,
    freight_mode: str = "whole_truck",
    vehicle_capacity_qtl: float = DEFAULT_VEHICLE_CAPACITY_QTL,
) -> List[Dict[str, object]]:
    """Compute net cash across a range of quantities for the quantity slider."""
    if min_qty < 1 or max_qty < min_qty or step_qty < 1:
        raise ValueError("Invalid quantity curve range.")
    points: List[Dict[str, object]] = []
    for q in range(min_qty, max_qty + 1, step_qty):
        row: Dict[str, object] = {"quantity_qtl": float(q), "mandis": {}}
        mandi_cash: Dict[str, float] = {}
        for m in mandis:
            t, basis = resolve_freight_cost(
                m.one_way_km,
                quantity_qtl=float(q),
                transporter_quote=m.transporter_quote,
                rate_per_km=m.rate_per_km,
                round_trip=m.round_trip,
                freight_mode=freight_mode,
                reference_capacity_qtl=vehicle_capacity_qtl,
            )
            breakdown = compute_net_cash(
                quantity_qtl=float(q),
                modal_price=m.modal_price,
                truck_cost=t,
                spoilage_rate=m.spoilage_rate,
                commission_rate=m.commission_rate,
                hamali_per_qtl=m.hamali_per_qtl,
                tolai_per_qtl=m.tolai_per_qtl,
                freight_mode=freight_mode,
                round_trip=m.round_trip,
                freight_basis=basis,
            )
            mandi_cash[m.mandi_id] = breakdown.net_cash_rs
        row["mandis"] = mandi_cash
        points.append(row)
    return points
