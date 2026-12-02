from __future__ import annotations

import json
import logging
import os
import pathlib

from src.models import Offer

logger = logging.getLogger(__name__)


def _target_tab(offer: Offer) -> str:
    txt = f"{offer.duration_text} {offer.contract_type} {offer.title}".lower()
    if "alternance" in txt or "apprenti" in txt:
        return "Alternances"
    return "Stages"


def sync_offers_to_sheet(offers: list[Offer], sheet_id: str | None = None) -> int:
    """Append new offers to 'Stages' or 'Alternances' without overwriting user rows or header styling."""
    if not offers:
        return 0

    spreadsheet_id = (sheet_id or os.getenv("GOOGLE_SHEET_ID", "")).strip()
    sa_path = pathlib.Path(os.getenv("GOOGLE_SERVICE_ACCOUNT_FILE", "service_account.json"))

    grouped: dict[str, list[Offer]] = {"Stages": [], "Alternances": []}
    for o in offers:
        grouped[_target_tab(o)].append(o)

    if not spreadsheet_id or not sa_path.exists():
        pending_path = pathlib.Path("data/pending_sheet_batch.json")
        pending_path.parent.mkdir(parents=True, exist_ok=True)
        payload = [
            {"op": "append", "range": f"{tab}!A2", "data": [o.to_sheet_row() for o in tab_offers]}
            for tab, tab_offers in grouped.items()
            if tab_offers
        ]
        pending_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        logger.info("Service account absent (%s) : offres exportées dans %s", sa_path, pending_path)
        return 0

    from google.oauth2 import service_account
    from googleapiclient.discovery import build

    creds = service_account.Credentials.from_service_account_file(
        str(sa_path),
        scopes=["https://www.googleapis.com/auth/spreadsheets"],
    )
    service = build("sheets", "v4", credentials=creds, cache_discovery=False)
    sheets_api = service.spreadsheets().values()

    total_added = 0
    for tab, tab_offers in grouped.items():
        if not tab_offers:
            continue
        existing_resp = sheets_api.get(spreadsheetId=spreadsheet_id, range=f"{tab}!Q2:Q2000").execute()
        existing_ids = {row[0].strip() for row in existing_resp.get("values", []) if row and row[0].strip()}

        rows_to_append = [o.to_sheet_row() for o in tab_offers if o.dedup_id not in existing_ids]
        if not rows_to_append:
            continue

        # OVERWRITE starting from A2 avoids inheriting row 1's blue header background/bold font
        sheets_api.append(
            spreadsheetId=spreadsheet_id,
            range=f"{tab}!A2",
            valueInputOption="USER_ENTERED",
            insertDataOption="OVERWRITE",
            body={"values": rows_to_append},
        ).execute()
        total_added += len(rows_to_append)
        logger.info("%d nouvelle(s) offre(s) ajoutée(s) dans '%s'.", len(rows_to_append), tab)

    return total_added
