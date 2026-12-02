from __future__ import annotations

import logging
import os

from src.connectors.base import BaseConnector
from src.models import Offer

logger = logging.getLogger(__name__)


class JoobleConnector(BaseConnector):
    name = "Jooble"

    def fetch(self) -> list[Offer]:
        api_key = os.getenv("JOOBLE_API_KEY", "").strip()
        if not api_key:
            logger.info("Jooble skipped (JOOBLE_API_KEY non configurée)")
            return []

        offers: list[Offer] = []
        endpoint = f"https://jooble.org/api/{api_key}"
        searches = [
            ("stage data analyst", "Lille"),
            ("stage data analyst", "Valenciennes"),
            ("stage data analyst", "Maubeuge"),
            ("stage business intelligence", "Nord"),
            ("alternance data analyst", "Lille"),
            ("alternance data analyst", "Valenciennes"),
            ("alternance business intelligence", "Nord"),
            ("stage data analyst full remote", "France"),
        ]
        for keywords, location in searches:
            try:
                resp = self.session.post(
                    endpoint,
                    json={"keywords": keywords, "location": location, "page": 1},
                    timeout=self.timeout,
                )
                resp.raise_for_status()
                for item in resp.json().get("jobs", []):
                    offers.append(
                        Offer(
                            title=item.get("title", ""),
                            company=item.get("company", "Inconnu"),
                            location=item.get("location", location),
                            url=item.get("link", ""),
                            source=self.name,
                            description=item.get("snippet", ""),
                            contract_type=item.get("type", ""),
                        )
                    )
            except Exception as exc:
                logger.warning("Jooble query (%s, %s) failed: %s", keywords, location, exc)
        return offers
