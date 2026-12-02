from __future__ import annotations

import logging

from src.connectors.base import BaseConnector
from src.models import Offer

logger = logging.getLogger(__name__)

# Public search-only Algolia credentials embedded in Welcome to the Jungle's frontend
ALGOLIA_APP_ID = "CSEKHVMS53"
ALGOLIA_API_KEY = "4bd8f6215d0cc52b26430765769e65a0"
ALGOLIA_INDEX = "wttj_jobs_production_fr"


class WTTJConnector(BaseConnector):
    name = "Welcome to the Jungle"

    def fetch(self) -> list[Offer]:
        offers: list[Offer] = []
        url = f"https://{ALGOLIA_APP_ID.lower()}-dsn.algolia.net/1/indexes/{ALGOLIA_INDEX}/query"
        headers = {
            "X-Algolia-Application-Id": ALGOLIA_APP_ID,
            "X-Algolia-API-Key": ALGOLIA_API_KEY,
            "Referer": "https://www.welcometothejungle.com/",
            "Origin": "https://www.welcometothejungle.com",
        }
        queries = [
            "stage data analyst",
            "stage business intelligence",
            "stage analytics",
            "stage power bi",
            "alternance data analyst",
            "alternance business intelligence",
            "alternance analytics",
        ]
        seen_ids: set[str] = set()
        for q in queries:
            payload = {
                "query": q,
                "hitsPerPage": 40,
                "filters": "contract_type:internship OR contract_type:apprenticeship",
            }
            try:
                resp = self.session.post(url, headers=headers, json=payload, timeout=self.timeout)
                resp.raise_for_status()
                for hit in resp.json().get("hits", []):
                    oid = str(hit.get("objectID", ""))
                    if oid in seen_ids:
                        continue
                    seen_ids.add(oid)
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
                    offers.append(
                        Offer(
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
                    )
            except Exception as exc:
                logger.warning("WTTJ query '%s' failed: %s", q, exc)
        return offers
