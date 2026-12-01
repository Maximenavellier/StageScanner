from __future__ import annotations

import logging
import os
import pathlib
import time
from typing import Any

import requests
from dotenv import load_dotenv

from src.models import normalize_text

logger = logging.getLogger(__name__)

TOKEN_URL = "https://entreprise.francetravail.fr/connexion/oauth2/access_token?realm=%2Fpartenaire"
SEARCH_URL = "https://api.francetravail.io/partenaire/labonneboite/v2/recherche"

# ROME codes strictly covering Data Analyst, BI & Statistical Studies (excludes generic IT infra M1805)
DATA_ROMES = ["M1403", "M1811"]

BASINS = [
    ("Lille", "59350", 20),
    ("Valenciennes", "59606", 20),
    ("Maubeuge", "59392", 25),
]


def get_lbb_token(client_id: str, client_secret: str, timeout: int = 15) -> str | None:
    resp = requests.post(
        TOKEN_URL,
        data={
            "grant_type": "client_credentials",
            "client_id": client_id,
            "client_secret": client_secret,
            "scope": "api_labonneboitev2 search",
        },
        timeout=timeout,
    )
    if resp.status_code != 200:
        logger.warning("La Bonne Boite OAuth failed: HTTP %s %s", resp.status_code, resp.text[:200])
        return None
    return resp.json().get("access_token")


def fetch_hiring_companies(limit_per_basin: int = 15) -> list[dict[str, Any]]:
    load_dotenv(override=True)
    cid = os.getenv("FRANCE_TRAVAIL_CLIENT_ID", "").strip()
    csec = os.getenv("FRANCE_TRAVAIL_CLIENT_SECRET", "").strip()
    if not cid or not csec:
        logger.info("La Bonne Boite skipped (FRANCE_TRAVAIL_CLIENT_ID/SECRET non configurés)")
        return []

    token = get_lbb_token(cid, csec)
    if not token:
        return []

    headers = {"Authorization": f"Bearer {token}"}
    best_by_company: dict[str, dict[str, Any]] = {}

    for basin_name, citycode, distance in BASINS:
        basin_found: dict[str, dict[str, Any]] = {}
        for rome in DATA_ROMES:
            try:
                resp = requests.get(
                    SEARCH_URL,
                    headers=headers,
                    params={
                        "rome": rome,
                        "citycode": citycode,
                        "distance": distance,
                        "page_size": 20,
                    },
                    timeout=15,
                )
                time.sleep(0.55)  # Respect 2 calls/second rate limit
                if resp.status_code != 200:
                    continue
                for item in resp.json().get("items", []):
                    name = (item.get("company_name") or "").strip()
                    if not name:
                        continue
                    key = normalize_text(name)
                    pot = float(item.get("hiring_potential") or 0.0)
                    prev = basin_found.get(key)
                    if prev is None or pot > prev["hiring_potential"]:
                        siret = str(item.get("siret") or "")
                        basin_found[key] = {
                            "name": name.title(),
                            "bassin": f"{basin_name} ({item.get('city', basin_name)})",
                            "sector": item.get("naf_label") or "Entreprise locale",
                            "hiring_potential": pot,
                            "is_high_potential": bool(item.get("is_high_potential")),
                            "url": f"https://labonneboite.francetravail.fr/entreprise/{siret}" if siret else "",
                            "rome": rome,
                        }
            except Exception as exc:
                logger.warning("La Bonne Boite (%s, %s) failed: %s", basin_name, rome, exc)

        top_basin = sorted(basin_found.values(), key=lambda x: -x["hiring_potential"])[:limit_per_basin]
        for entry in top_basin:
            key = normalize_text(entry["name"])
            if key not in best_by_company or entry["hiring_potential"] > best_by_company[key]["hiring_potential"]:
                best_by_company[key] = entry

    return sorted(best_by_company.values(), key=lambda x: -x["hiring_potential"])


def sync_lbb_to_sheet(companies: list[dict[str, Any]]) -> int:
    if not companies:
        return 0

    spreadsheet_id = os.getenv("GOOGLE_SHEET_ID", "").strip()
    sa_path = pathlib.Path(os.getenv("GOOGLE_SERVICE_ACCOUNT_FILE", "service_account.json"))
    if not spreadsheet_id or not sa_path.exists():
        logger.warning("Google Sheet ID ou service_account.json manquant.")
        return 0

    from google.oauth2 import service_account
    from googleapiclient.discovery import build

    creds = service_account.Credentials.from_service_account_file(
        str(sa_path),
        scopes=["https://www.googleapis.com/auth/spreadsheets"],
    )
    service = build("sheets", "v4", credentials=creds, cache_discovery=False)
    values_api = service.spreadsheets().values()

    existing_resp = values_api.get(
        spreadsheetId=spreadsheet_id,
        range="'Portails Entreprises'!A2:A500",
    ).execute()
    existing_names = {normalize_text(row[0]) for row in existing_resp.get("values", []) if row and row[0]}

    rows: list[list[Any]] = []
    for c in companies:
        norm_name = normalize_text(c["name"])
        if any(norm_name in ex or ex in norm_name for ex in existing_names if len(ex) >= 4):
            continue
        existing_names.add(norm_name)
        pot_label = f"Potentiel embauche {c['hiring_potential']:.0f}/100 (ROME {c['rome']})"
        notoriety = "Fort potentiel (LBB)" if c["is_high_potential"] else "Potentiel embauche (LBB)"
        rows.append([
            c["name"],
            c["bassin"],
            c["sector"],
            notoriety,
            c["url"],
            "La Bonne Boite v2",
            "",
            0,
            "À faire",
            pot_label,
        ])

    if not rows:
        return 0

    values_api.append(
        spreadsheetId=spreadsheet_id,
        range="'Portails Entreprises'!A1",
        valueInputOption="USER_ENTERED",
        insertDataOption="INSERT_ROWS",
        body={"values": rows},
    ).execute()
    return len(rows)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)-7s | %(message)s")
    found = fetch_hiring_companies(limit_per_basin=15)
    added = sync_lbb_to_sheet(found)
    print(f"La Bonne Boite v2: {len(found)} entreprises trouvées, {added} ajoutées dans 'Portails Entreprises'.")
    for c in found[:10]:
        print(f"  - {c['name']} | {c['bassin']} | potentiel {c['hiring_potential']:.0f}/100 | {c['sector']}")
