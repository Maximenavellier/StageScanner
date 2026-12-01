from __future__ import annotations

import logging
import urllib.parse

from bs4 import BeautifulSoup

from src.connectors.base import BaseConnector
from src.models import Offer

logger = logging.getLogger(__name__)


class HelloWorkConnector(BaseConnector):
    name = "HelloWork"

    def fetch(self) -> list[Offer]:
        offers: list[Offer] = []
        searches = [
            ("stage data analyst", "Nord"),
            ("stage business intelligence", "Lille"),
            ("stage data analyst", "Valenciennes"),
            ("stage data analyst", "Maubeuge"),
        ]
        for kw, loc in searches:
            url = (
                "https://www.hellowork.com/fr-fr/emploi/recherche.html?"
                + urllib.parse.urlencode({"k": kw, "l": loc, "c": "Stage"})
            )
            try:
                resp = self.session.get(url, timeout=self.timeout)
                if resp.status_code != 200:
                    logger.info("HelloWork returned HTTP %s for (%s, %s)", resp.status_code, kw, loc)
                    continue
                soup = BeautifulSoup(resp.text, "html.parser")
                for card in soup.select("li[data-id-storage-target], article"):
                    link_el = card.select_one("a[href*='/emplois/']")
                    if not link_el:
                        continue
                    href = link_el.get("href", "")
                    full_url = urllib.parse.urljoin("https://www.hellowork.com", href)
                    title = link_el.get_text(" ", strip=True)
                    text = card.get_text(" ", strip=True)
                    company_el = card.select_one("span[data-cy='companyName'], p")
                    company = company_el.get_text(" ", strip=True) if company_el else "Entreprise (HelloWork)"
                    offers.append(
                        Offer(
                            title=title,
                            company=company,
                            location=loc,
                            url=full_url,
                            source=self.name,
                            description=text,
                            contract_type="Stage",
                        )
                    )
            except Exception as exc:
                logger.warning("HelloWork query (%s, %s) failed: %s", kw, loc, exc)
        return offers
