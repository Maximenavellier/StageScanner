from __future__ import annotations

import json
import logging
import os
import pathlib

from src.models import Offer

logger = logging.getLogger(__name__)


def sync_offers_to_sheet(offers: list[Offer], sheet_id: str | None = None) -> int:
    """Append new offers to Google Sheet 'Offres' without overwriting existing user rows.

    Returns the number of rows appended. If service_account.json is not present, writes
    a gsheets-compatible batch file to data/pending_sheet_batch.json instead.
    """
    if not offers:
        return 0

    spreadsheet_id = (sheet_id or os.getenv("GOOGLE_SHEET_ID", "")).strip()
    sa_path = pathlib.Path(os.getenv("GOOGLE_SERVICE_ACCOUNT_FILE", "service_account.json"))

    if not spreadsheet_id or not sa_path.exists():
        pending_path = pathlib.Path("data/pending_sheet_batch.json")
        pending_path.parent.mkdir(parents=True, exist_ok=True)
        payload = [{"op": "append", "range": "Offres!A1", "data": [o.to_sheet_row() for o in offers]}]
        pending_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        logger.info(
            "Service account absent (%s) : %d offre(s) exportée(s) dans %s",
            sa_path,
            len(offers),
            pending_path,
        )
        return 0

    from google.oauth2 import service_account
    from googleapiclient.discovery import build

    creds = service_account.Credentials.from_service_account_file(
        str(sa_path),
        scopes=["https://www.googleapis.com/auth/spreadsheets"],
    )
    service = build("sheets", "v4", credentials=creds, cache_discovery=False)
    sheets_api = service.spreadsheets().values()

    # Read existing ID_Dédup column (Q2:Q2000) to avoid duplicates even if local cache was reset
    existing_resp = sheets_api.get(spreadsheetId=spreadsheet_id, range="Offres!Q2:Q2000").execute()
    existing_ids = {row[0].strip() for row in existing_resp.get("values", []) if row and row[0].strip()}

    rows_to_append = [o.to_sheet_row() for o in offers if o.dedup_id not in existing_ids]
    if not rows_to_append:
        logger.info("Toutes les offres sont déjà présentes dans Google Sheets.")
        return 0

    sheets_api.append(
        spreadsheetId=spreadsheet_id,
        range="Offres!A1",
        valueInputOption="USER_ENTERED",
        insertDataOption="INSERT_ROWS",
        body={"values": rows_to_append},
    ).execute()
    logger.info("%d nouvelle(s) offre(s) ajoutée(s) dans Google Sheets.", len(rows_to_append))
    return len(rows_to_append)
