from __future__ import annotations

import logging
import os

from src.connectors.base import BaseConnector
from src.models import Offer

logger = logging.getLogger(__name__)


class AdzunaConnector(BaseConnector):
    name = "Adzuna"

    def fetch(self) -> list[Offer]:
        app_id = os.getenv("ADZUNA_APP_ID", "").strip()
        app_key = os.getenv("ADZUNA_APP_KEY", "").strip()
        if not app_id or not app_key:
            logger.info("Adzuna skipped (ADZUNA_APP_ID/KEY non configurés)")
            return []

        offers: list[Offer] = []
        searches = [
            ("stage data analyst", "Nord"),
            ("stage data analyst", "Lille"),
            ("stage data analyst", "Valenciennes"),
            ("stage data analyst", "Maubeuge"),
            ("stage business intelligence", "Nord"),
            ("alternance data analyst", "Nord"),
            ("alternance data analyst", "Lille"),
            ("alternance business intelligence", "Nord"),
            ("stage data analyst full remote", "France"),
        ]
        for what, where in searches:
            url = "https://api.adzuna.com/v1/api/jobs/fr/search/1"
            params = {
                "app_id": app_id,
                "app_key": app_key,
                "results_per_page": 30,
                "what": what,
                "where": where,
                "content-type": "application/json",
            }
            try:
                resp = self.session.get(url, params=params, timeout=self.timeout)
                resp.raise_for_status()
                for item in resp.json().get("results", []):
                    offers.append(
                        Offer(
                            title=item.get("title", ""),
                            company=item.get("company", {}).get("display_name", "Inconnu"),
                            location=item.get("location", {}).get("display_name", where),
                            url=item.get("redirect_url", ""),
                            source=self.name,
                            description=item.get("description", ""),
                            contract_type=item.get("contract_type", ""),
                        )
                    )
            except Exception as exc:
                logger.warning("Adzuna query (%s, %s) failed: %s", what, where, exc)
        return offers
