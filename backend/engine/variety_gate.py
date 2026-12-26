"""Pillar 3: Config-Driven Same-Crop Variety Match Gate.

Pure Python, zero web imports. Implements BhavDisha Spec Section 3.2 & 4.5:
  - Exact Match:       eligible for primary ranking
  - Close Match:       eligible for ranking with lower-confidence flag
  - Mismatch:          excluded from ranking; raw row preserved for audit
  - Unknown / Missing: blocked from ranking; never assumed to match

Checks commodity, variety, and unit against the farmer's lot.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple


class VarietyState(str, Enum):
    """Locked variety match states (Spec Section 4.5)."""

    EXACT_MATCH = "Exact Match"
    CLOSE_MATCH = "Close Match"
    MISMATCH = "Mismatch"
    UNKNOWN = "Unknown / Missing"


UNIT_ALIASES: Dict[str, str] = {
    "rs./qtl": "rs_per_qtl",
    "rs/qtl": "rs_per_qtl",
    "inr/qtl": "rs_per_qtl",
    "qtl": "rs_per_qtl",
    "quintal": "rs_per_qtl",
    "quintals": "rs_per_qtl",
    "rs./quintal": "rs_per_qtl",
    "rs/quintal": "rs_per_qtl",
    "inr/quintal": "rs_per_qtl",
    "per_quintal": "rs_per_qtl",
    "rs_per_qtl": "rs_per_qtl",
    # Known incompatible units (classified as Mismatch rather than Unknown)
    "kg": "rs_per_kg",
    "rs/kg": "rs_per_kg",
    "rs./kg": "rs_per_kg",
    "inr/kg": "rs_per_kg",
    "rs_per_kg": "rs_per_kg",
    "per_kg": "rs_per_kg",
    "tonne": "rs_per_tonne",
    "ton": "rs_per_tonne",
    "rs/tonne": "rs_per_tonne",
    "inr/tonne": "rs_per_tonne",
    "rs_per_tonne": "rs_per_tonne",
    "bag": "rs_per_bag",
    "crate": "rs_per_crate",
}

COMMODITY_ALIASES: Dict[str, str] = {
    "onion": "onion",
    "pyaj": "onion",
    "kanda": "onion",
    "कांदा": "onion",
    "tomato": "tomato",
    "tamatar": "tomato",
    "टोमॅटो": "tomato",
}

# Canonical fallback aliases only used if caller passes no CSV config.
# In production, load from backend/data/variety_aliases.csv (owned by Member 1).
DEFAULT_VARIETY_ALIASES: List[Dict[str, str]] = [
    {"commodity": "onion", "raw_alias": "red", "canonical": "red", "match_type": "exact"},
    {"commodity": "onion", "raw_alias": "lal", "canonical": "red", "match_type": "exact"},
    {"commodity": "onion", "raw_alias": "लाल", "canonical": "red", "match_type": "exact"},
    {"commodity": "onion", "raw_alias": "red onion", "canonical": "red", "match_type": "exact"},
    {"commodity": "onion", "raw_alias": "nashik red", "canonical": "red", "match_type": "close"},
    {"commodity": "onion", "raw_alias": "kharif red", "canonical": "red", "match_type": "close"},
    {"commodity": "onion", "raw_alias": "local", "canonical": "local", "match_type": "exact"},
    {"commodity": "onion", "raw_alias": "pune local", "canonical": "local", "match_type": "exact"},
    {"commodity": "onion", "raw_alias": "लोकल", "canonical": "local", "match_type": "exact"},
    {"commodity": "onion", "raw_alias": "white", "canonical": "white", "match_type": "exact"},
    {"commodity": "onion", "raw_alias": "other", "canonical": "other", "match_type": "unknown"},
    {"commodity": "onion", "raw_alias": "faq", "canonical": "faq", "match_type": "unknown"},
    {"commodity": "tomato", "raw_alias": "local", "canonical": "local", "match_type": "exact"},
    {"commodity": "tomato", "raw_alias": "hybrid", "canonical": "hybrid", "match_type": "exact"},
]


@dataclass(frozen=True)
class AliasRule:
    """One normalized row from variety_aliases.csv."""

    commodity: str
    raw_alias: str
    canonical: str
    match_type: str = "exact"  # "exact" | "close" | "unknown"
    close_with: Tuple[str, ...] = ()


@dataclass(frozen=True)
class VarietyMatchResult:
    """Result of Gate 1 check for a single mandi record."""

    state: VarietyState
    eligible: bool
    blocked: bool
    lower_confidence: bool
    bypassed: bool
    raw_commodity: Optional[str]
    raw_variety: Optional[str]
    raw_unit: Optional[str]
    normalized_commodity: Optional[str]
    normalized_variety: Optional[str]
    normalized_unit: Optional[str]
    reason: str
    warning_key: Optional[str] = None


def _norm_text(value: Optional[str]) -> str:
    if value is None:
        return ""
    return " ".join(str(value).strip().lower().split())


def normalize_commodity(raw_commodity: Optional[str]) -> Optional[str]:
    key = _norm_text(raw_commodity)
    if not key:
        return None
    return COMMODITY_ALIASES.get(key)


def normalize_unit(raw_unit: Optional[str]) -> Optional[str]:
    key = _norm_text(raw_unit)
    if not key:
        return None
    return UNIT_ALIASES.get(key)


def build_alias_rules(rows: Iterable[Dict[str, str]]) -> List[AliasRule]:
    """Convert raw dict rows (from CSV or fixtures) into AliasRule objects."""
    rules: List[AliasRule] = []
    for row in rows:
        commodity = _norm_text(row.get("commodity") or row.get("crop"))
        raw_alias = _norm_text(row.get("raw_alias") or row.get("alias") or row.get("raw_variety"))
        canonical = _norm_text(row.get("canonical") or row.get("canonical_variety") or row.get("normalized"))
        match_type = _norm_text(row.get("match_type") or row.get("tier") or "exact")
        raw_close = row.get("close_with") or ""
        close_with = tuple(_norm_text(x) for x in str(raw_close).split("|") if _norm_text(x))
        if not commodity or not raw_alias:
            continue
        if match_type not in {"exact", "close", "unknown"}:
            match_type = "unknown"
        rules.append(
            AliasRule(
                commodity=commodity,
                raw_alias=raw_alias,
                canonical=canonical,
                match_type=match_type,
                close_with=close_with,
            )
        )
    return rules


def load_variety_aliases_csv(path: str | Path) -> List[AliasRule]:
    """Load config-driven variety_aliases.csv."""
    csv_path = Path(path)
    if not csv_path.exists():
        raise FileNotFoundError(f"variety_aliases.csv not found at {csv_path}")
    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        return build_alias_rules(reader)


def _default_rules() -> List[AliasRule]:
    return build_alias_rules(DEFAULT_VARIETY_ALIASES)


def _lookup_alias(
    commodity: str,
    raw_variety: str,
    rules: Sequence[AliasRule],
) -> Optional[AliasRule]:
    norm_var = _norm_text(raw_variety)
    if not norm_var:
        return None
    for rule in rules:
        if rule.commodity == commodity and rule.raw_alias == norm_var:
            return rule
    return None


def match_variety(
    *,
    target_commodity: str,
    target_variety: str,
    raw_commodity: Optional[str],
    raw_variety: Optional[str],
    target_unit: str = "rs_per_qtl",
    raw_unit: Optional[str] = "rs_per_qtl",
    alias_rules: Optional[Sequence[AliasRule]] = None,
    gate_enabled: bool = True,
) -> VarietyMatchResult:
    """Evaluate Gate 1 (commodity, variety, and unit) for one mandi record.

    Never assumes Unknown/Missing matches. Always preserves raw strings for audit.
    When gate_enabled=False, records the true classification while setting eligible=True
    and bypassed=True (for the toggle and non-rupee Variety Gate OFF ablation).
    """
    rules = list(alias_rules) if alias_rules is not None else _default_rules()

    norm_target_comm = normalize_commodity(target_commodity)
    norm_raw_comm = normalize_commodity(raw_commodity)
    norm_target_unit = normalize_unit(target_unit)
    norm_raw_unit = normalize_unit(raw_unit)

    def _finish(
        state: VarietyState,
        norm_var: Optional[str],
        reason: str,
        warning_key: Optional[str] = None,
    ) -> VarietyMatchResult:
        strict_eligible = state in {VarietyState.EXACT_MATCH, VarietyState.CLOSE_MATCH}
        lower_conf = state == VarietyState.CLOSE_MATCH
        if not strict_eligible and not gate_enabled:
            return VarietyMatchResult(
                state=state,
                eligible=True,
                blocked=False,
                lower_confidence=True,
                bypassed=True,
                raw_commodity=raw_commodity,
                raw_variety=raw_variety,
                raw_unit=raw_unit,
                normalized_commodity=norm_raw_comm,
                normalized_variety=norm_var,
                normalized_unit=norm_raw_unit,
                reason=f"{reason} (gate bypassed)",
                warning_key="variety_gate_off",
            )
        return VarietyMatchResult(
            state=state,
            eligible=strict_eligible,
            blocked=not strict_eligible,
            lower_confidence=lower_conf,
            bypassed=False,
            raw_commodity=raw_commodity,
            raw_variety=raw_variety,
            raw_unit=raw_unit,
            normalized_commodity=norm_raw_comm,
            normalized_variety=norm_var,
            normalized_unit=norm_raw_unit,
            reason=reason,
            warning_key=warning_key,
        )

    # 1. Commodity check
    if not raw_commodity or not str(raw_commodity).strip() or norm_raw_comm is None:
        return _finish(VarietyState.UNKNOWN, None, "commodity_missing_or_unknown", "variety_unknown")
    if norm_target_comm is None:
        return _finish(VarietyState.UNKNOWN, None, "target_commodity_unknown", "variety_unknown")
    if norm_raw_comm != norm_target_comm:
        return _finish(VarietyState.MISMATCH, None, "commodity_mismatch", "variety_blocked")

    # 2. Unit check
    if not raw_unit or not str(raw_unit).strip() or norm_raw_unit is None:
        return _finish(VarietyState.UNKNOWN, None, "unit_missing_or_unknown", "variety_unknown")
    if norm_target_unit is None or norm_raw_unit != norm_target_unit:
        return _finish(VarietyState.MISMATCH, None, "unit_mismatch", "variety_blocked")

    # 3. Variety check (never assume missing/unknown matches)
    if raw_variety is None or not str(raw_variety).strip():
        return _finish(VarietyState.UNKNOWN, None, "variety_missing", "variety_unknown")

    target_rule = _lookup_alias(norm_target_comm, target_variety, rules)
    row_rule = _lookup_alias(norm_raw_comm, raw_variety, rules)

    if target_rule is None or target_rule.match_type == "unknown" or not target_rule.canonical:
        return _finish(
            VarietyState.UNKNOWN,
            row_rule.canonical if row_rule else None,
            "target_variety_unknown",
            "variety_unknown",
        )
    if row_rule is None or row_rule.match_type == "unknown" or not row_rule.canonical:
        return _finish(
            VarietyState.UNKNOWN,
            None,
            "raw_variety_unknown_not_in_aliases",
            "variety_unknown",
        )

    if row_rule.canonical == target_rule.canonical:
        if row_rule.match_type == "close" or target_rule.match_type == "close":
            return _finish(
                VarietyState.CLOSE_MATCH,
                row_rule.canonical,
                "alias_close_match",
                "variety_close_match",
            )
        return _finish(VarietyState.EXACT_MATCH, row_rule.canonical, "canonical_exact_match")

    if target_rule.canonical in row_rule.close_with or row_rule.canonical in target_rule.close_with:
        return _finish(
            VarietyState.CLOSE_MATCH,
            row_rule.canonical,
            "configured_close_pair",
            "variety_close_match",
        )

    return _finish(
        VarietyState.MISMATCH,
        row_rule.canonical,
        f"variety_mismatch:{row_rule.canonical}!={target_rule.canonical}",
        "variety_blocked",
    )


def filter_records_by_variety(
    records: Sequence[Dict[str, object]],
    *,
    target_commodity: str,
    target_variety: str,
    target_unit: str = "rs_per_qtl",
    alias_rules: Optional[Sequence[AliasRule]] = None,
    gate_enabled: bool = True,
) -> Tuple[List[Dict[str, object]], List[Dict[str, object]]]:
    """Partition records into (eligible, blocked) while preserving raw rows for audit."""
    eligible: List[Dict[str, object]] = []
    blocked: List[Dict[str, object]] = []
    for rec in records:
        res = match_variety(
            target_commodity=target_commodity,
            target_variety=target_variety,
            raw_commodity=rec.get("commodity"),  # type: ignore[arg-type]
            raw_variety=rec.get("variety"),      # type: ignore[arg-type]
            target_unit=target_unit,
            raw_unit=rec.get("unit", "rs_per_qtl"),  # type: ignore[arg-type]
            alias_rules=alias_rules,
            gate_enabled=gate_enabled,
        )
        enriched = dict(rec)
        enriched["variety_match"] = res
        if res.eligible:
            eligible.append(enriched)
        else:
            blocked.append(enriched)
    return eligible, blocked
