from __future__ import annotations

import json
import logging
import urllib.parse
from typing import Any

from bs4 import BeautifulSoup

from src.connectors.base import BaseConnector
from src.models import Offer

logger = logging.getLogger(__name__)


def parse_jobposting_ld(html_text: str) -> dict[str, Any] | None:
    """Extract schema.org JobPosting JSON-LD from a HelloWork detail page."""
    soup = BeautifulSoup(html_text, "html.parser")
    for script in soup.find_all("script", type="application/ld+json"):
        raw = script.string or script.get_text()
        if not raw or "JobPosting" not in raw:
            continue
        try:
            data = json.loads(raw)
        except Exception:
            continue
        items = data if isinstance(data, list) else [data]
        for obj in items:
            if isinstance(obj, dict) and obj.get("@type") == "JobPosting":
                return obj
    return None


class HelloWorkConnector(BaseConnector):
    name = "HelloWork"

    def _fetch_detail(self, url: str, fallback_title: str, fallback_loc: str, contract: str = "Stage") -> Offer | None:
        try:
            resp = self.session.get(url, timeout=self.timeout)
            if resp.status_code != 200:
                return None
            ld = parse_jobposting_ld(resp.text)
            if not ld:
                return None

            title = str(ld.get("title") or fallback_title).strip()
            org = ld.get("hiringOrganization") or {}
            company = str(org.get("name") or "").strip() if isinstance(org, dict) else ""
            if not company:
                company = "Entreprise confidentielle"

            loc_obj = ld.get("jobLocation") or {}
            if isinstance(loc_obj, list) and loc_obj:
                loc_obj = loc_obj[0]
            addr = loc_obj.get("address", {}) if isinstance(loc_obj, dict) else {}
            city = str(addr.get("addressLocality") or "").strip()
            postal = str(addr.get("postalCode") or "").strip()
            location = f"{city} ({postal})" if city and postal else (city or fallback_loc)

            desc_html = str(ld.get("description") or "")
            desc_text = BeautifulSoup(desc_html, "html.parser").get_text(" ", strip=True)

            emp_type = ld.get("employmentType") or "Stage"
            if isinstance(emp_type, list):
                emp_type = ", ".join(str(x) for x in emp_type)

            return Offer(
                title=title,
                company=company,
                location=location,
                url=url,
                source=self.name,
                description=desc_text,
                contract_type=f"{contract} ({emp_type})",
            )
        except Exception as exc:
            logger.warning("HelloWork detail %s failed: %s", url, exc)
            return None

    def fetch(self) -> list[Offer]:
        offers: list[Offer] = []
        seen_urls: set[str] = set()
        searches = [
            ("stage data analyst", "Nord", "Stage"),
            ("stage business intelligence", "Lille", "Stage"),
            ("stage data analyst", "Valenciennes", "Stage"),
            ("stage data analyst", "Maubeuge", "Stage"),
            ("alternance data analyst", "Nord", "Alternance"),
            ("alternance business intelligence", "Lille", "Alternance"),
            ("alternance data analyst", "Valenciennes", "Alternance"),
            ("alternance data analyst", "Maubeuge", "Alternance"),
        ]
        for kw, loc, contract in searches:
            url = (
                "https://www.hellowork.com/fr-fr/emploi/recherche.html?"
                + urllib.parse.urlencode({"k": kw, "l": loc, "c": contract})
            )
            try:
                resp = self.session.get(url, timeout=self.timeout)
                if resp.status_code != 200:
                    logger.info("HelloWork returned HTTP %s for (%s, %s)", resp.status_code, kw, loc)
                    continue
                soup = BeautifulSoup(resp.text, "html.parser")
                for link_el in soup.select("a[href*='/emplois/']"):
                    href = link_el.get("href", "")
                    if not href:
                        continue
                    full_url = urllib.parse.urljoin("https://www.hellowork.com", href.split("#")[0])
                    if full_url in seen_urls or not full_url.endswith(".html"):
                        continue
                    seen_urls.add(full_url)
                    fallback_title = link_el.get_text(" ", strip=True)
                    detail = self._fetch_detail(full_url, fallback_title, loc, contract=contract)
                    if detail:
                        offers.append(detail)
            except Exception as exc:
                logger.warning("HelloWork query (%s, %s) failed: %s", kw, loc, exc)
        return offers
