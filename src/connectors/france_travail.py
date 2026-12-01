from __future__ import annotations

import logging
import os

from src.connectors.base import BaseConnector
from src.models import Offer

logger = logging.getLogger(__name__)

TOKEN_URL = "https://entreprise.francetravail.fr/connexion/oauth2/access_token?realm=%2Fpartenaire"
SEARCH_URL = "https://api.francetravail.io/partenaire/offresdemploi/v2/offres/search"


class FranceTravailConnector(BaseConnector):
    name = "France Travail"

    def _get_token(self, client_id: str, client_secret: str) -> str | None:
        try:
            resp = self.session.post(
                TOKEN_URL,
                data={
                    "grant_type": "client_credentials",
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "scope": "api_offresdemploiv2 o2dsoffre",
                },
                timeout=self.timeout,
            )
            resp.raise_for_status()
            return resp.json().get("access_token")
        except Exception as exc:
            logger.warning("France Travail OAuth failed: %s", exc)
            return None

    def fetch(self) -> list[Offer]:
        client_id = os.getenv("FRANCE_TRAVAIL_CLIENT_ID", "").strip()
        client_secret = os.getenv("FRANCE_TRAVAIL_CLIENT_SECRET", "").strip()
        if not client_id or not client_secret:
            logger.info("France Travail skipped (FRANCE_TRAVAIL_CLIENT_ID/SECRET non configurés)")
            return []

        token = self._get_token(client_id, client_secret)
        if not token:
            return []

        offers: list[Offer] = []
        headers = {"Authorization": f"Bearer {token}"}
        queries = [
            ("stage data analyst", "59"),
            ("stage business intelligence", "59"),
            ("stage data analyst", "62"),
            ("stage data analyst full remote", None),
        ]
        for kw, dept in queries:
            params: dict[str, str] = {"motsCles": kw, "range": "0-49"}
            if dept:
                params["departement"] = dept
            try:
                resp = self.session.get(SEARCH_URL, headers=headers, params=params, timeout=self.timeout)
                if resp.status_code == 204:
                    continue
                resp.raise_for_status()
                for item in resp.json().get("resultats", []):
                    loc = item.get("lieuTravail", {}).get("libelle", "")
                    company = item.get("entreprise", {}).get("nom", "Entreprise confidentielle")
                    url = item.get("origineOffre", {}).get("urlOrigine") or (
                        f"https://candidat.francetravail.fr/offres/recherche/detail/{item.get('id', '')}"
                    )
                    offers.append(
                        Offer(
                            title=item.get("intitule", ""),
                            company=company,
                            location=loc,
                            url=url,
                            source=self.name,
                            description=item.get("description", ""),
                            contract_type=item.get("typeContratLibelle", ""),
                            duration_text=item.get("dureeTravailLibelleConverti", ""),
                        )
                    )
            except Exception as exc:
                logger.warning("France Travail query '%s' failed: %s", kw, exc)
        return offers
