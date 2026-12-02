from __future__ import annotations

import pathlib
import re
from typing import Any

import yaml

from src.models import Offer, normalize_text


def load_criteria(path: str | pathlib.Path = "config/criteria.yaml") -> dict[str, Any]:
    with open(path, "r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def _contains_any(text: str, keywords: list[str]) -> bool:
    return any(normalize_text(kw) in text for kw in keywords)


def is_relevant_role(offer: Offer, criteria: dict[str, Any]) -> tuple[bool, str]:
    role_cfg = criteria["role"]
    norm_title = normalize_text(offer.title)
    norm_contract = normalize_text(offer.contract_type)
    norm_full = normalize_text(f"{offer.title} {offer.contract_type} {offer.description}")

    # Exclude non-internship / senior titles immediately
    for bad in role_cfg["exclude_title_keywords"]:
        bad_norm = normalize_text(bad)
        # Allow "stage / alternance" only if stage is also explicitly in title
        if bad_norm in norm_title:
            if bad_norm in ("alternance", "apprentissage") and any(
                k in norm_title for k in ("stage", "stagiaire", "intern")
            ):
                continue
            return False, f"excluded_title:{bad}"

    # Must be an internship
    is_intern = (
        _contains_any(norm_title, role_cfg["internship_keywords"])
        or _contains_any(norm_contract, role_cfg["internship_keywords"])
        or re.search(r"\b(stage|stagiaire|internship)\b", norm_full) is not None
    )
    if not is_intern:
        return False, "not_internship"

    # Must match Data Analyst / BI / Analytics domain (title preferred, or strong match in desc)
    if _contains_any(norm_title, role_cfg["include_keywords"]):
        return True, "ok_title"
    if _contains_any(norm_full, ["data analyst", "business intelligence", "analyste de donnees", "power bi"]):
        return True, "ok_desc"

    return False, "irrelevant_role"


def matches_strict_duration(offer: Offer, criteria: dict[str, Any]) -> tuple[bool, str]:
    """Keep internships > 2 months (3m exact, 4-6m flagged to negotiate 3m, or unspecified flagged ⚠️)."""
    dur_cfg = criteria["duration_strict"]
    raw_text = f"{offer.title} {offer.duration_text} {offer.description}"
    norm_text = normalize_text(raw_text)

    # Reject expired offers (2025/2026) and short unpaid internships (<= 2 months)
    for pat in dur_cfg["reject_patterns"]:
        if re.search(pat, norm_text, flags=re.IGNORECASE):
            return False, f"rejected_duration:{pat}"

    # Direct match (3 mois / mai-juillet 2027)
    for pat in dur_cfg["accept_patterns"]:
        m = re.search(pat, norm_text, flags=re.IGNORECASE)
        if m:
            return True, m.group(0)

    # Longer paid internships (4-6 mois, 6 mois) -> accepted with negotiation flag
    if dur_cfg.get("allow_longer_to_negotiate", False):
        for pat in dur_cfg.get("negotiable_patterns", []):
            m = re.search(pat, norm_text, flags=re.IGNORECASE)
            if m:
                return True, f"⚠️ {m.group(0)} (à négocier 3 mois)"

    if dur_cfg.get("allow_unspecified_duration", False):
        return True, "⚠️ Durée non précisée (à vérifier)"

    return False, "missing_strict_duration_or_may_july_2027"


def classify_geography(offer: Offer, criteria: dict[str, Any]) -> tuple[str | None, str, str]:
    """Return (geo_tier, zone_label, work_mode). geo_tier in {'priority', 'nearby', 'remote', None}."""
    geo_cfg = criteria["geography"]
    norm_loc = normalize_text(offer.location)
    norm_all = normalize_text(f"{offer.title} {offer.location} {offer.work_mode} {offer.description}")

    is_full_remote = _contains_any(norm_all, geo_cfg["remote_keywords"])
    is_hybrid = any(k in norm_all for k in ("hybride", "teletravail", "remote")) and not is_full_remote

    work_mode = "Full remote" if is_full_remote else ("Hybride" if is_hybrid else "Présentiel / Non précisé")

    for city in geo_cfg["priority_cities"]:
        city_norm = normalize_text(city)
        if re.search(rf"\b{re.escape(city_norm)}\b", norm_loc) or re.search(
            rf"\b{re.escape(city_norm)}\b", normalize_text(offer.title)
        ):
            label = offer.location.strip() or city.title()
            return "priority", label, work_mode

    for city in geo_cfg["nearby_cities"]:
        city_norm = normalize_text(city)
        if re.search(rf"\b{re.escape(city_norm)}\b", norm_loc):
            label = offer.location.strip() or city.title()
            return "nearby", label, work_mode

    if is_full_remote:
        # Ensure it's France-compatible (not US-only)
        if not any(x in norm_loc for x in ("usa", "united states", "canada", "uk only")):
            return "remote", "Full remote (France)", "Full remote"

    return None, "", work_mode


def filter_offer(offer: Offer, criteria: dict[str, Any]) -> tuple[bool, str]:
    ok_role, reason = is_relevant_role(offer, criteria)
    if not ok_role:
        return False, reason

    ok_dur, dur_match = matches_strict_duration(offer, criteria)
    if not ok_dur:
        return False, dur_match

    geo_tier, zone_label, work_mode = classify_geography(offer, criteria)
    if not geo_tier:
        return False, "outside_geography"

    offer.geo_tier = geo_tier
    offer.zone_label = zone_label
    offer.work_mode = work_mode
    if not offer.duration_text:
        offer.duration_text = dur_match
    return True, "accepted"
