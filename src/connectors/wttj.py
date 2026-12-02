from __future__ import annotations

import logging
from typing import Any

from src.connectors.base import BaseConnector
from src.models import Offer

logger = logging.getLogger(__name__)

# Public search-only Algolia credentials embedded in Welcome to the Jungle's frontend
ALGOLIA_APP_ID = "CSEKHVMS53"
ALGOLIA_API_KEY = "4bd8f6215d0cc52b26430765769e65a0"
ALGOLIA_INDEX = "wttj_jobs_production_fr"


class WTTJConnector(BaseConnector):
    name = "Welcome to the Jungle"

    def _hit_to_offer(self, hit: dict[str, Any]) -> Offer:
        org = hit.get("organization", {})
        org_slug = org.get("slug", "")
        job_slug = hit.get("slug", "")
        job_url = (
            f"https://www.welcometothejungle.com/fr/companies/{org_slug}/jobs/{job_slug}"
            if org_slug and job_slug
            else ""
        )
        offices = hit.get("offices") or []
        cities = [o.get("city", "") for o in offices if o.get("city")]
        location = ", ".join(dict.fromkeys(cities)) or hit.get("office", {}).get("city", "")
        remote = hit.get("remote", "")
        work_mode = (
            "Full remote"
            if remote == "fulltime"
            else ("Hybride" if remote == "partial" else "Non précisé")
        )
        desc_parts = [
            hit.get("summary", "") or "",
            hit.get("profile", "") or "",
            f"remote:{remote}" if remote else "",
        ]
        if hit.get("contract_duration_min") or hit.get("contract_duration_max"):
            dmin = hit.get("contract_duration_min")
            dmax = hit.get("contract_duration_max")
            dur = f"{dmin} mois" if dmin == dmax else f"{dmin}-{dmax} mois"
        else:
            dur = ""
        raw_ctype = hit.get("contract_type", "")
        ctype_label = "Alternance" if raw_ctype == "apprenticeship" else "Stage"
        return Offer(
            title=hit.get("name", ""),
            company=org.get("name", "Inconnu"),
            location=location,
            url=job_url,
            source=self.name,
            description=" ".join(desc_parts),
            contract_type=ctype_label,
            duration_text=dur,
            work_mode=work_mode,
        )

    def fetch(self) -> list[Offer]:
        offers: list[Offer] = []
        url = f"https://{ALGOLIA_APP_ID.lower()}-dsn.algolia.net/1/indexes/{ALGOLIA_INDEX}/query"
        headers = {
            "X-Algolia-Application-Id": ALGOLIA_APP_ID,
            "X-Algolia-API-Key": ALGOLIA_API_KEY,
            "Referer": "https://www.welcometothejungle.com/",
            "Origin": "https://www.welcometothejungle.com",
        }
        base_filter = "(contract_type:internship OR contract_type:apprenticeship) AND offices.country_code:FR"

        # Geo-targeted searches prevent Paris offers from crowding out Nord/Hauts-de-France
        payloads: list[dict[str, Any]] = []
        for q in (
            "data",
            "analyst",
            "business intelligence",
            "power bi",
            "analytics",
            "reporting",
            "statistique",
            "sql",
            "python",
            "tableau",
        ):
            # 80 km around Lille (covers Lille, Roubaix, Croix, Valenciennes, Douai, Lens, Arras)
            payloads.append(
                {
                    "query": q,
                    "hitsPerPage": 100,
                    "aroundLatLng": "50.6292,3.0573",
                    "aroundRadius": 80000,
                    "filters": base_filter,
                }
            )
            # 60 km around Maubeuge (covers Maubeuge, Avesnois, Valenciennes)
            payloads.append(
                {
                    "query": q,
                    "hitsPerPage": 50,
                    "aroundLatLng": "50.2775,3.9734",
                    "aroundRadius": 60000,
                    "filters": base_filter,
                }
            )
        # Full-remote nationwide France + Paris hybrid (filtered strictly to 1-2j on-site max in filters.py)
        for q in ("data analyst", "business intelligence", "analytics"):
            payloads.append(
                {
                    "query": q,
                    "hitsPerPage": 50,
                    "filters": f"{base_filter} AND remote:fulltime",
                }
            )
            payloads.append(
                {
                    "query": q,
                    "hitsPerPage": 50,
                    "aroundLatLng": "48.8566,2.3522",
                    "aroundRadius": 30000,
                    "filters": f"{base_filter} AND (remote:fulltime OR remote:partial)",
                }
            )

        seen_ids: set[str] = set()
        for payload in payloads:
            try:
                resp = self.session.post(url, headers=headers, json=payload, timeout=self.timeout)
                resp.raise_for_status()
                for hit in resp.json().get("hits", []):
                    oid = str(hit.get("objectID", ""))
                    if oid in seen_ids:
                        continue
                    seen_ids.add(oid)
                    offers.append(self._hit_to_offer(hit))
            except Exception as exc:
                logger.warning("WTTJ query '%s' failed: %s", payload.get("query"), exc)
        return offers
