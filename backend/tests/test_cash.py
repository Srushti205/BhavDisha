"""Tests for Pillar 2: Whole-Truck Pocket-Cash Decision Engine (cash.py)."""

import math
import pytest

from backend.engine.cash import (
    DEFAULT_HAMALI_PER_QTL,
    DEFAULT_RATE_PER_KM,
    DEFAULT_SPOILAGE_BY_CROP,
    DEFAULT_TOLAI_PER_QTL,
    DEFAULT_VEHICLE_CAPACITY_QTL,
    LASALGAON_ONION_ADAT_RATE,
    MandiCostParams,
    check_vehicle_capacity,
    compare_freight_modes,
    compute_break_even_price,
    compute_extra_profit_per_qtl,
    compute_min_load,
    compute_min_load_between,
    compute_net_cash,
    compute_quantity_curve,
    default_truck_cost,
    get_default_spoilage_rate,
    resolve_freight_cost,
)


def test_worked_example_dindori_10qtl_scenario_a_and_b():
    """Exact verification against PDF Section 4.6 worked example."""
    q = 10.0
    s = 0.0196
    h, w = 3.40, 2.40  # h + w = Rs. 5.80/qtl

    t_pim = default_truck_cost(23.0, rate_per_km=20.0, round_trip=True)
    t_las = default_truck_cost(56.0, rate_per_km=20.0, round_trip=True)
    t_yeo = default_truck_cost(89.0, rate_per_km=20.0, round_trip=True)
    assert t_pim == 920.0
    assert t_las == 2240.0
    assert t_yeo == 3560.0

    pim = compute_net_cash(q, 2180.0, t_pim, spoilage_rate=s, commission_rate=0.0, hamali_per_qtl=h, tolai_per_qtl=w)
    las_0 = compute_net_cash(q, 2400.0, t_las, spoilage_rate=s, commission_rate=0.0, hamali_per_qtl=h, tolai_per_qtl=w)
    las_4 = compute_net_cash(q, 2400.0, t_las, spoilage_rate=s, commission_rate=0.04, hamali_per_qtl=h, tolai_per_qtl=w)
    yeo = compute_net_cash(q, 2420.0, t_yeo, spoilage_rate=s, commission_rate=0.0, hamali_per_qtl=h, tolai_per_qtl=w)

    assert round(pim.saleable_qty_qtl, 3) == 9.804
    assert round(pim.handling_total_rs, 2) == 58.00
    assert round(pim.net_cash_rs, 2) == 20394.72
    assert round(las_0.net_cash_rs, 2) == 21231.60
    assert round(las_4.net_cash_rs, 2) == 20290.42
    assert round(yeo.net_cash_rs, 2) == 20107.68

    # Scenario A lead & gap
    assert round(las_0.net_cash_rs - pim.net_cash_rs, 2) == 836.88
    assert round(las_0.net_cash_rs - yeo.net_cash_rs, 2) == 1123.92

    # Scenario B gap (Pimpalgaon leads Lasalgaon 4% adat by Rs. 104.30)
    assert round(pim.net_cash_rs - las_4.net_cash_rs, 2) == 104.30

    # Break-even price round-trip check: Yeola at P_BE matches Lasalgaon exactly
    yeo_be = compute_break_even_price(las_0.net_cash_rs, q, t_yeo, spoilage_rate=s, commission_rate=0.0, hamali_per_qtl=h, tolai_per_qtl=w)
    yeo_at_be = compute_net_cash(q, yeo_be, t_yeo, spoilage_rate=s, commission_rate=0.0, hamali_per_qtl=h, tolai_per_qtl=w)
    assert math.isclose(yeo_at_be.net_cash_rs, las_0.net_cash_rs, abs_tol=1e-6)
    # Exact formula gives 2534.64 (note: PDF text printed 2534.67 rounded intermediate)
    assert round(yeo_be, 2) == 2534.64

    # Q_min checks
    u_las_pim_0 = compute_extra_profit_per_qtl(2400.0, 2180.0, spoilage_far=s, spoilage_local=s, commission_far=0.0, commission_local=0.0)
    qmin_las_pim_0 = compute_min_load(t_las, t_pim, u_las_pim_0, vehicle_capacity_qtl=10.0)
    assert qmin_las_pim_0.valid is True
    assert round(qmin_las_pim_0.q_min, 2) == 6.12
    assert qmin_las_pim_0.exceeds_capacity is False
    assert round(qmin_las_pim_0.q_for_lead_threshold, 1) == 8.4

    u_yeo_las = compute_extra_profit_per_qtl(2420.0, 2400.0, spoilage_far=s, spoilage_local=s)
    qmin_yeo_las = compute_min_load(t_yeo, t_las, u_yeo_las, vehicle_capacity_qtl=10.0)
    assert qmin_yeo_las.valid is True
    assert round(qmin_yeo_las.q_min, 1) == 67.3
    assert qmin_yeo_las.exceeds_capacity is True

    u_las_pim_4 = compute_extra_profit_per_qtl(2400.0, 2180.0, spoilage_far=s, spoilage_local=s, commission_far=0.04, commission_local=0.0)
    qmin_las_pim_4 = compute_min_load(t_las, t_pim, u_las_pim_4, vehicle_capacity_qtl=10.0)
    assert qmin_las_pim_4.valid is True
    assert round(qmin_las_pim_4.q_min, 2) == 10.86
    assert qmin_las_pim_4.exceeds_capacity is True


def test_q_min_matches_direct_cash_recomputation_within_one_rupee():
    """PDF Section 5.8 invariant: Q_min flip point matches direct cash recomputation within Rs. 1."""
    for adat in (0.0, LASALGAON_ONION_ADAT_RATE):
        far = MandiCostParams("lasalgaon", "Lasalgaon", 2400.0, 56.0, commission_rate=adat)
        loc = MandiCostParams("pimpalgaon", "Pimpalgaon", 2180.0, 23.0, commission_rate=0.0)
        qmin_res = compute_min_load_between(far, loc)
        assert qmin_res.valid and qmin_res.q_min is not None
        q_star = qmin_res.q_min

        cash_far = compute_net_cash(
            q_star, far.modal_price, default_truck_cost(far.one_way_km),
            spoilage_rate=far.spoilage_rate, commission_rate=far.commission_rate,
            hamali_per_qtl=far.hamali_per_qtl, tolai_per_qtl=far.tolai_per_qtl,
        ).net_cash_rs
        cash_loc = compute_net_cash(
            q_star, loc.modal_price, default_truck_cost(loc.one_way_km),
            spoilage_rate=loc.spoilage_rate, commission_rate=loc.commission_rate,
            hamali_per_qtl=loc.hamali_per_qtl, tolai_per_qtl=loc.tolai_per_qtl,
        ).net_cash_rs
        assert abs(cash_far - cash_loc) <= 1.0

        # Just below Q_min -> local wins; just above Q_min -> far wins
        below = q_star - 0.1
        above = q_star + 0.1
        assert compute_net_cash(below, far.modal_price, 2240.0, commission_rate=adat).net_cash_rs < (
            compute_net_cash(below, loc.modal_price, 920.0).net_cash_rs
        )
        assert compute_net_cash(above, far.modal_price, 2240.0, commission_rate=adat).net_cash_rs > (
            compute_net_cash(above, loc.modal_price, 920.0).net_cash_rs
        )


def test_monotonicity_math_invariants():
    """Cash strictly decreases as truck cost, spoilage, or adat increases."""
    base = compute_net_cash(10.0, 2400.0, 2000.0, spoilage_rate=0.02, commission_rate=0.01)

    higher_truck = compute_net_cash(10.0, 2400.0, 2500.0, spoilage_rate=0.02, commission_rate=0.01)
    higher_spoil = compute_net_cash(10.0, 2400.0, 2000.0, spoilage_rate=0.05, commission_rate=0.01)
    higher_adat = compute_net_cash(10.0, 2400.0, 2000.0, spoilage_rate=0.02, commission_rate=0.04)

    assert higher_truck.net_cash_rs < base.net_cash_rs
    assert higher_spoil.net_cash_rs < base.net_cash_rs
    assert higher_adat.net_cash_rs < base.net_cash_rs


def test_q_min_invalid_when_u_non_positive():
    res = compute_min_load(2240.0, 920.0, extra_profit_per_qtl=0.0)
    assert res.valid is False
    assert res.q_min is None
    res_neg = compute_min_load(2240.0, 920.0, extra_profit_per_qtl=-10.0)
    assert res_neg.valid is False
    assert res_neg.q_min is None


def test_freight_modes_and_transporter_quote_override():
    t_demo, basis_demo = resolve_freight_cost(56.0, round_trip=True, rate_per_km=DEFAULT_RATE_PER_KM)
    assert t_demo == 2240.0 and basis_demo == "demo_rate_per_km"

    t_oneway, _ = resolve_freight_cost(56.0, round_trip=False, rate_per_km=DEFAULT_RATE_PER_KM)
    assert t_oneway == 1120.0

    t_quote, basis_quote = resolve_freight_cost(56.0, transporter_quote=1800.0)
    assert t_quote == 1800.0 and basis_quote == "transporter_quote"

    comp_small = compare_freight_modes(quantity_qtl=5.0, whole_truck_cost_rs=2240.0, reference_capacity_qtl=10.0)
    assert comp_small.per_quintal_cost_rs == 1120.0
    assert comp_small.hidden_small_load_penalty_rs == 1120.0
    assert comp_small.effective_whole_truck_per_qtl_rs == 448.0


def test_capacity_warning_and_crop_defaults():
    assert get_default_spoilage_rate("onion") == DEFAULT_SPOILAGE_BY_CROP["onion"]
    assert get_default_spoilage_rate("Tomato") == DEFAULT_SPOILAGE_BY_CROP["tomato"]
    with pytest.raises(ValueError):
        get_default_spoilage_rate("potato")

    ok = check_vehicle_capacity(10.0, DEFAULT_VEHICLE_CAPACITY_QTL)
    assert ok["exceeds_capacity"] is False
    over = check_vehicle_capacity(12.5, DEFAULT_VEHICLE_CAPACITY_QTL)
    assert over["exceeds_capacity"] is True
    assert over["overload_qtl"] == 2.5
    assert over["warning_key"] == "capacity_warning"


def test_quantity_curve_and_validation():
    mandis = [
        MandiCostParams("pimpalgaon", "Pimpalgaon", 2180.0, 23.0),
        MandiCostParams("lasalgaon", "Lasalgaon", 2400.0, 56.0),
    ]
    curve = compute_quantity_curve(mandis, min_qty=1, max_qty=10)
    assert len(curve) == 10
    assert curve[4]["mandis"]["pimpalgaon"] > curve[4]["mandis"]["lasalgaon"]  # 5 qtl
    assert curve[9]["mandis"]["lasalgaon"] > curve[9]["mandis"]["pimpalgaon"]  # 10 qtl

    with pytest.raises(ValueError):
        compute_net_cash(10.0, 2000.0, 500.0, spoilage_rate=1.0)
    with pytest.raises(ValueError):
        compute_net_cash(10.0, 2000.0, 500.0, commission_rate=-0.01)
    with pytest.raises(ValueError):
        compute_break_even_price(20000.0, 0.0, 500.0)
