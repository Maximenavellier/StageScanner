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
    norm_company = normalize_text(offer.company)
    norm_contract = normalize_text(offer.contract_type)
    norm_full = normalize_text(f"{offer.title} {offer.contract_type} {offer.description}")

    # Exclude schools / CFA postings
    for bad_comp in role_cfg.get("excluded_companies", []):
        if normalize_text(bad_comp) in norm_company:
            return False, f"excluded_company:{bad_comp}"

    # Exclude non-student / senior titles immediately
    for bad in role_cfg["exclude_title_keywords"]:
        bad_norm = normalize_text(bad)
        if bad_norm in norm_title:
            return False, f"excluded_title:{bad}"

    # Must be an internship OR alternance
    alt_kws = role_cfg.get("alternance_keywords", [])
    is_alt = (
        _contains_any(norm_title, alt_kws)
        or _contains_any(norm_contract, alt_kws)
        or re.search(r"\b(alternance|apprentissage|apprenti|apprenticeship)\b", norm_full) is not None
    )
    is_intern = (
        _contains_any(norm_title, role_cfg["internship_keywords"])
        or _contains_any(norm_contract, role_cfg["internship_keywords"])
        or re.search(r"\b(stage|stagiaire|internship)\b", norm_full) is not None
    )
    if not (is_intern or is_alt):
        return False, "not_internship_or_alternance"

    kind = "alternance" if (is_alt and not _contains_any(norm_title, role_cfg["internship_keywords"])) else "stage"

    # Match Data Analyst / BI / Analytics domain strictly in the title to avoid false positives
    if _contains_any(norm_title, role_cfg["include_keywords"]):
        return True, kind

    return False, "irrelevant_role"


def matches_strict_duration(offer: Offer, criteria: dict[str, Any], offer_kind: str = "stage") -> tuple[bool, str]:
    """Keep internships > 2 months AND alternances (Sept. 2027 / 12-24m)."""
    dur_cfg = criteria["duration_strict"]
    raw_text = f"{offer.title} {offer.duration_text} {offer.description}"
    norm_text = normalize_text(raw_text)

    if offer_kind == "alternance":
        if re.search(r"\b2025\b", norm_text):
            return False, "rejected_duration:2025"
        m_alt = re.search(r"(?:12|24|18)\s*mois|septembre\s*2027|rentree\s*2027", norm_text)
        if m_alt:
            return True, f"Alternance — {m_alt.group(0)}"
        return True, "Alternance (à vérifier Sept. 2027)"

    # Reject expired offers (2025) and short unpaid internships (<= 2 months)
    for pat in dur_cfg["reject_patterns"]:
        if re.search(pat, norm_text, flags=re.IGNORECASE):
            return False, f"rejected_duration:{pat}"

    # Direct match (3 mois / mai-juillet 2027)
    for pat in dur_cfg["accept_patterns"]:
        m = re.search(pat, norm_text, flags=re.IGNORECASE)
        if m:
            return True, f"Stage — {m.group(0)}"

    # Longer paid internships (4-6 mois, 6 mois) -> accepted with negotiation flag
    if dur_cfg.get("allow_longer_to_negotiate", False):
        for pat in dur_cfg.get("negotiable_patterns", []):
            m = re.search(pat, norm_text, flags=re.IGNORECASE)
            if m:
                return True, f"Stage — ⚠️ {m.group(0)} (à négocier 3 mois)"

    if dur_cfg.get("allow_unspecified_duration", False):
        return True, "Stage — ⚠️ Durée non précisée (à vérifier)"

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
        if not any(x in norm_loc for x in ("usa", "united states", "canada", "uk only", "austin", "new york", "bengaluru")):
            return "remote", "Full remote (France)", "Full remote"

    # Paris / IDF accepted ONLY if 1-2 days max on-site (3-4 days remote)
    paris_cities = geo_cfg.get("paris_cities", [])
    is_paris = any(re.search(rf"\b{re.escape(normalize_text(c))}\b", norm_loc) for c in paris_cities)
    if is_paris:
        for pat in geo_cfg.get("paris_light_onsite_patterns", []):
            if re.search(pat, norm_all, flags=re.IGNORECASE):
                label = f"{offer.location.strip()} (1-2j présentiel max)"
                return "remote", label, "Hybride (1-2j présentiel max)"

    return None, "", work_mode


def filter_offer(offer: Offer, criteria: dict[str, Any]) -> tuple[bool, str]:
    ok_role, offer_kind = is_relevant_role(offer, criteria)
    if not ok_role:
        return False, offer_kind

    ok_dur, dur_match = matches_strict_duration(offer, criteria, offer_kind=offer_kind)
    if not ok_dur:
        return False, dur_match

    geo_tier, zone_label, work_mode = classify_geography(offer, criteria)
    if not geo_tier:
        return False, "outside_geography"

    offer.geo_tier = geo_tier
    offer.zone_label = zone_label
    offer.work_mode = work_mode
    offer.duration_text = dur_match
    return True, "accepted"
