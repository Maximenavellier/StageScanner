from __future__ import annotations

import json
import pathlib
from typing import Any

from src.models import Offer, normalize_text

TIER_LABELS = {
    "top": "Grand groupe / Top Data",
    "mid": "ETI / Scale-up",
    "other": "PME / Autre",
}

BENEFIT_LABELS = {
    "gratification_plus": "Gratification+",
    "tickets_resto": "Titres-restaurant",
    "remote_hybrid": "Télétravail / Hybride",
    "transport": "Transport pris en charge",
    "ce_perks": "Avantages CE / Mutuelle",
}


def load_companies(path: str | pathlib.Path = "config/companies_nord.json") -> list[dict[str, Any]]:
    return json.loads(pathlib.Path(path).read_text(encoding="utf-8"))


def detect_company_tier(company_name: str, companies: list[dict[str, Any]]) -> str:
    norm = normalize_text(company_name)
    if not norm:
        return "other"
    for entry in companies:
        aliases = entry.get("aliases", []) + [entry.get("name", "")]
        for alias in aliases:
            alias_norm = normalize_text(alias)
            if alias_norm and (alias_norm in norm or norm in alias_norm):
                return entry.get("tier", "other")
    return "other"


def detect_benefits(offer: Offer, criteria: dict[str, Any]) -> list[str]:
    norm_text = normalize_text(f"{offer.title} {offer.work_mode} {offer.description}")
    found: list[str] = []
    for key, keywords in criteria.get("benefits_keywords", {}).items():
        if any(normalize_text(kw) in norm_text for kw in keywords):
            found.append(BENEFIT_LABELS.get(key, key))
    return found


def rank_offer(offer: Offer, criteria: dict[str, Any], companies: list[dict[str, Any]]) -> Offer:
    """Rank offer from best (S) to least advantageous (C) using location, prestige, and perks."""
    tier = detect_company_tier(offer.company, companies)
    offer.notoriety_label = TIER_LABELS.get(tier, TIER_LABELS["other"])

    benefits = detect_benefits(offer, criteria)
    offer.benefits = benefits

    # Internal ordering weight (not displayed as a CV score; solely drives S/A/B/C & row sort)
    loc_weight = {"priority": 40, "nearby": 25, "remote": 15}.get(offer.geo_tier, 0)
    prestige_weight = {"top": 40, "mid": 22, "other": 10}.get(tier, 10)
    perks_weight = min(len(benefits) * 5, 20)
    total = loc_weight + prestige_weight + perks_weight
    offer.sort_weight = total

    if total >= 80:
        offer.rank = "S"
    elif total >= 60:
        offer.rank = "A"
    elif total >= 40:
        offer.rank = "B"
    else:
        offer.rank = "C"

    loc_short = {
        "priority": f"Zone prioritaire ({offer.zone_label})",
        "nearby": f"Alentours ({offer.zone_label})",
        "remote": "Full remote",
    }.get(offer.geo_tier, offer.location)

    parts = [loc_short, offer.notoriety_label]
    if benefits:
        parts.append(" + ".join(benefits[:3]))
    offer.justification = " • ".join(parts)
    return offer


def rank_and_sort(offers: list[Offer], criteria: dict[str, Any], companies: list[dict[str, Any]]) -> list[Offer]:
    ranked = [rank_offer(o, criteria, companies) for o in offers]
    ranked.sort(key=lambda o: (-o.sort_weight, o.company.lower(), o.title.lower()))
    return ranked
