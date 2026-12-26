"""Reusable adapter converting Express historical API payloads into Member 2 engine records.

Pure Python stdlib, zero web framework imports.
Consumes read-only JSON responses from:
  - GET /api/master
  - GET /api/mandi/history
"""

from __future__ import annotations

import json
import math
import urllib.parse
import urllib.request
from datetime import date
from typing import Any, Dict, List, Optional, Sequence, Tuple

from backend.engine.backtest import (
    DEFAULT_SOURCE_PRIORITY,
    HistoricalRecord,
)
from backend.engine.variety_gate import AliasRule, normalize_commodity

DEFAULT_EXPRESS_BASE_URL: str = "http://localhost:5000"
EXPRESS_HISTORY_MAX_LIMIT: int = 500
DEFAULT_MANDI_DISTANCES_KM: Dict[str, float] = {
    "pimpalgaon": 23.0,
    "lasalgaon": 56.0,
    "yeola": 89.0,
    "pune": 210.0,
}
_UNKNOWN_VARIETY_TOKENS = {"other", "unclassified", "faq", "f.a.q."}


def _norm_key(value: Optional[str]) -> str:
    if value is None:
        return ""
    return " ".join(str(value).strip().lower().split())


def _normalize_arrival_to_tonnes(quantity: object, unit: Optional[str]) -> Optional[float]:
    if quantity is None:
        return None
    try:
        val = float(quantity)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    if not math.isfinite(val) or val < 0.0:
        return None
    u = _norm_key(unit)
    if u in {"tonnes", "tonne", "ton", "tons", "mt", "metric tonne", "metric tonnes"}:
        return val
    if u in {"quintals", "quintal", "qtl", "qtls"}:
        return val / 10.0
    if u in {"kg", "kgs", "kilogram", "kilograms"}:
        return val / 1000.0
    return None


def _source_rank(source: Optional[str], source_priority: Sequence[str]) -> int:
    lowered = [s.strip().lower() for s in source_priority]
    key = _norm_key(source)
    return lowered.index(key) if key in lowered else len(lowered)


def _status_rank(data_status: Optional[str]) -> int:
    st = _norm_key(data_status) or "validated"
    if st == "validated":
        return 0
    if st == "conflict":
        return 1
    return 2


def distances_from_master(master_payload: Optional[Dict[str, Any]]) -> Dict[str, float]:
    """Extract canonical_id / canonical_name / alias -> distance_km map from /api/master."""
    distances = dict(DEFAULT_MANDI_DISTANCES_KM)
    if not master_payload:
        return distances
    for m in master_payload.get("mandis", []) or []:
        raw_km = m.get("distance_km")
        try:
            km = float(raw_km)
        except (TypeError, ValueError):
            continue
        cid = _norm_key(m.get("canonical_id"))
        cname = _norm_key(m.get("canonical_name"))
        if cid:
            distances[cid] = km
        if cname:
            distances[cname] = km
        for alias in m.get("aliases", []) or []:
            ak = _norm_key(alias)
            if ak:
                distances[ak] = km
    return distances


def _market_id_lookup_from_master(master_payload: Optional[Dict[str, Any]]) -> Dict[str, str]:
    lookup: Dict[str, str] = {}
    if not master_payload:
        return lookup
    for m in master_payload.get("mandis", []) or []:
        cid = _norm_key(m.get("canonical_id"))
        if not cid:
            continue
        lookup[cid] = cid
        cname = _norm_key(m.get("canonical_name"))
        if cname:
            lookup[cname] = cid
        for alias in m.get("aliases", []) or []:
            ak = _norm_key(alias)
            if ak:
                lookup[ak] = cid
    return lookup


def alias_rules_from_master(master_payload: Dict[str, Any]) -> List[AliasRule]:
    """Convert Express /api/master variety aliases into engine AliasRule objects.

    Unknown/unclassified tokens ('other', 'unclassified', 'faq', 'f.a.q.') always remain
    match_type='unknown' so Gate 1 never assumes missing/unknown varieties match.
    """
    rules: List[AliasRule] = []
    seen: set[Tuple[str, str]] = set()
    for entry in master_payload.get("varieties", []) or []:
        comm = normalize_commodity(entry.get("commodity")) or _norm_key(entry.get("commodity"))
        canonical = _norm_key(entry.get("canonical_variety"))
        if not comm or not canonical:
            continue
        is_unknown_canonical = canonical in _UNKNOWN_VARIETY_TOKENS
        match_type = "unknown" if is_unknown_canonical else "exact"

        tokens = [canonical]
        for alias in entry.get("aliases", []) or []:
            ak = _norm_key(alias)
            if ak and ak not in tokens:
                tokens.append(ak)

        for tok in tokens:
            if (comm, tok) in seen:
                continue
            seen.add((comm, tok))
            tok_type = "unknown" if (is_unknown_canonical or tok in _UNKNOWN_VARIETY_TOKENS) else match_type
            # Keep close variants conservative for Onion Red aliases when not strictly "red"
            if comm == "onion" and canonical == "red" and tok in {"nashik red", "nasik red", "kharif red"}:
                tok_type = "close"
            rules.append(
                AliasRule(
                    commodity=comm,
                    raw_alias=tok,
                    canonical=canonical,
                    match_type=tok_type,
                    close_with=(),
                )
            )
    return rules


def _resolve_mandi_id(
    raw_row: Dict[str, Any],
    market_lookup: Dict[str, str],
) -> str:
    mid = _norm_key(raw_row.get("market_id"))
    if mid:
        return market_lookup.get(mid, mid)
    mname = _norm_key(raw_row.get("market"))
    if mname in market_lookup:
        return market_lookup[mname]
    return mname.split()[0] if mname else ""


def records_from_express_history(
    history_payload: Dict[str, Any],
    *,
    master_payload: Optional[Dict[str, Any]] = None,
    mandi_distances_km: Optional[Dict[str, float]] = None,
    source_priority: Sequence[str] = DEFAULT_SOURCE_PRIORITY,
    include_rejected: bool = False,
) -> List[HistoricalRecord]:
    """Adapt an Express /api/mandi/history JSON payload into HistoricalRecord objects."""
    market_lookup = _market_id_lookup_from_master(master_payload)
    distances = distances_from_master(master_payload)
    if mandi_distances_km:
        for k, v in mandi_distances_km.items():
            distances[_norm_key(k)] = float(v)

    # Index arrivals by (mandi_id, normalized_commodity, arrival_date) in tonnes
    arr_candidates: Dict[Tuple[str, str, date], List[Tuple[int, int, str, float]]] = {}
    for arr in history_payload.get("arrivals", []) or []:
        st = _norm_key(arr.get("data_status")) or "validated"
        if st == "rejected" and not include_rejected:
            continue
        raw_date = str(arr.get("arrival_date") or "").strip()
        if not raw_date:
            continue
        try:
            a_date = date.fromisoformat(raw_date[:10])
        except ValueError:
            continue
        tonnes = _normalize_arrival_to_tonnes(arr.get("arrival_quantity"), arr.get("unit"))
        if tonnes is None:
            continue
        mid = _resolve_mandi_id(arr, market_lookup)
        comm = normalize_commodity(arr.get("commodity")) or _norm_key(arr.get("commodity"))
        if not mid or not comm:
            continue
        key = (mid, comm, a_date)
        arr_candidates.setdefault(key, []).append(
            (_status_rank(st), _source_rank(arr.get("source"), source_priority), str(arr.get("source") or ""), tonnes)
        )

    arrivals_index: Dict[Tuple[str, str, date], float] = {
        key: min(cands, key=lambda t: (t[0], t[1], t[2]))[3]
        for key, cands in arr_candidates.items()
    }

    records: List[HistoricalRecord] = []
    for row in history_payload.get("prices", []) or []:
        data_status = str(row.get("data_status") or "validated").strip()
        if _norm_key(data_status) == "rejected" and not include_rejected:
            continue

        raw_date = str(row.get("price_date") or "").strip()
        if not raw_date:
            continue
        try:
            p_date = date.fromisoformat(raw_date[:10])
        except ValueError:
            continue

        try:
            modal_price = float(row.get("modal_price"))
        except (TypeError, ValueError):
            continue
        if not math.isfinite(modal_price) or modal_price <= 0.0:
            continue

        mandi_name = str(row.get("market") or "").strip()
        mandi_id = _resolve_mandi_id(row, market_lookup)
        if not mandi_id:
            continue
        one_way_km = distances.get(mandi_id, distances.get(_norm_key(mandi_name), 0.0))

        commodity = str(row.get("commodity") or "").strip()
        norm_comm = normalize_commodity(commodity) or _norm_key(commodity)
        raw_variety = row.get("variety")
        variety = str(raw_variety).strip() if raw_variety not in (None, "") else None
        unit = str(row.get("unit") or "INR/quintal").strip()
        source = str(row.get("source")).strip() if row.get("source") not in (None, "") else None
        fetched_at = str(row.get("fetched_at")).strip() if row.get("fetched_at") not in (None, "") else None

        arr_tonnes = arrivals_index.get((mandi_id, norm_comm, p_date))

        records.append(
            HistoricalRecord(
                price_date=p_date,
                mandi_id=mandi_id,
                mandi_name=mandi_name or mandi_id.title(),
                commodity=commodity,
                variety=variety,
                modal_price=modal_price,
                one_way_km=one_way_km,
                unit=unit,
                arrivals_tonnes=arr_tonnes,
                fetched_at=fetched_at,
                provenance="Cached",
                source=source,
                data_status=data_status,
            )
        )

    records.sort(
        key=lambda r: (
            r.price_date,
            r.mandi_id,
            r.commodity.lower(),
            (r.variety or "").lower(),
            (r.source or "").lower(),
        )
    )
    return records


def fetch_express_json(url: str, *, timeout: float = 15.0) -> Dict[str, Any]:
    """Perform a read-only GET request against the local Express backend."""
    req = urllib.request.Request(url, method="GET", headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_express_historical_records(
    base_url: str = DEFAULT_EXPRESS_BASE_URL,
    *,
    commodity: str = "Onion",
    market: Optional[str] = None,
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
    limit: int = EXPRESS_HISTORY_MAX_LIMIT,
    paginate_by_market: bool = True,
    master_payload: Optional[Dict[str, Any]] = None,
    source_priority: Sequence[str] = DEFAULT_SOURCE_PRIORITY,
    timeout: float = 15.0,
) -> Dict[str, Any]:
    """Fetch read-only history from Express and return adapted HistoricalRecords + truncation info."""
    root = base_url.rstrip("/")
    effective_limit = min(EXPRESS_HISTORY_MAX_LIMIT, max(1, int(limit)))
    master = master_payload if master_payload is not None else fetch_express_json(f"{root}/api/master", timeout=timeout)

    target_markets: List[Optional[str]]
    if market:
        target_markets = [market]
    elif paginate_by_market:
        names = [
            str(m.get("canonical_name")).strip()
            for m in (master.get("mandis", []) or [])
            if m.get("is_target_market", True) and m.get("canonical_name")
        ]
        target_markets = names if names else [None]
    else:
        target_markets = [None]

    all_prices: List[Dict[str, Any]] = []
    all_arrivals: List[Dict[str, Any]] = []
    seen_prices: set[Tuple[Any, ...]] = set()
    seen_arrivals: set[Tuple[Any, ...]] = set()
    truncated_markets: List[str] = []

    for mkt in target_markets:
        params: Dict[str, str] = {"commodity": commodity, "limit": str(effective_limit)}
        if mkt:
            params["market"] = mkt
        if from_date:
            params["from_date"] = from_date
        if to_date:
            params["to_date"] = to_date
        url = f"{root}/api/mandi/history?{urllib.parse.urlencode(params)}"
        payload = fetch_express_json(url, timeout=timeout)
        prices = payload.get("prices", []) or []
        arrivals = payload.get("arrivals", []) or []
        if len(prices) >= effective_limit or len(arrivals) >= effective_limit:
            truncated_markets.append(mkt or "ALL")
        for p in prices:
            key = (
                p.get("_id")
                or (p.get("source"), p.get("market"), p.get("commodity"), p.get("variety"), p.get("price_date"))
            )
            if key not in seen_prices:
                seen_prices.add(key)
                all_prices.append(p)
        for a in arrivals:
            key = (
                a.get("_id")
                or (a.get("source"), a.get("market"), a.get("commodity"), a.get("arrival_date"))
            )
            if key not in seen_arrivals:
                seen_arrivals.add(key)
                all_arrivals.append(a)

    combined = {"prices": all_prices, "arrivals": all_arrivals}
    records = records_from_express_history(
        combined,
        master_payload=master,
        source_priority=source_priority,
    )
    return {
        "records": records,
        "master": master,
        "truncated": len(truncated_markets) > 0,
        "truncated_markets": truncated_markets,
        "raw_price_count": len(all_prices),
        "raw_arrival_count": len(all_arrivals),
    }
