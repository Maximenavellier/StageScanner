from __future__ import annotations

import json
import logging
import os
import pathlib
from typing import Any

from src.models import Offer

logger = logging.getLogger(__name__)

STATUS_ORDER = {
    "À postuler": 0,
    "À voir": 1,
    "À remplir soi-même": 2,
    "Entretien": 3,
    "Offre reçue": 4,
    "Relancé": 5,
    "Postulé": 6,
    "Refus": 7,
    "Archivé": 8,
}

RANK_ORDER = {"S": 0, "A": 1, "B": 2, "C": 3}


def _hex_to_rgb(hex_color: str) -> dict[str, float]:
    h = hex_color.lstrip("#")
    return {
        "red": int(h[0:2], 16) / 255.0,
        "green": int(h[2:4], 16) / 255.0,
        "blue": int(h[4:6], 16) / 255.0,
    }


def _target_tab(offer: Offer) -> str:
    txt = f"{offer.duration_text} {offer.contract_type} {offer.title}".lower()
    if "alternance" in txt or "apprenti" in txt:
        return "Alternances"
    return "Stages"


def sort_rows_by_priority(rows: list[list[str]]) -> list[list[str]]:
    """Sort sheet rows by Status group, then Rank (S>A>B>C), then Date découverte (newest first)."""

    def sort_key(row: list[str]) -> tuple[int, int, str, str]:
        padded = row + [""] * max(0, 19 - len(row))
        rank = padded[0].strip()
        status = padded[1].strip()
        company = padded[2].strip().lower()
        discovered = padded[12].strip()
        # Invert ISO date string characters so newest date sorts first
        inv_date = "".join(chr(255 - ord(c)) for c in discovered) if discovered else "~"
        return (
            STATUS_ORDER.get(status, 9),
            RANK_ORDER.get(rank, 4),
            inv_date,
            company,
        )

    return sorted(rows, key=sort_key)


def _get_sheets_service():
    from google.oauth2 import service_account
    from googleapiclient.discovery import build

    sa_path = pathlib.Path(os.getenv("GOOGLE_SERVICE_ACCOUNT_FILE", "service_account.json"))
    creds = service_account.Credentials.from_service_account_file(
        str(sa_path),
        scopes=["https://www.googleapis.com/auth/spreadsheets"],
    )
    return build("sheets", "v4", credentials=creds, cache_discovery=False)


def _get_sheet_ids(service, spreadsheet_id: str) -> dict[str, int]:
    meta = service.spreadsheets().get(spreadsheetId=spreadsheet_id).execute()
    return {s["properties"]["title"]: s["properties"]["sheetId"] for s in meta.get("sheets", [])}


def sort_tab_in_sheet(service, spreadsheet_id: str, tab: str) -> int:
    """Sort all data rows (A2:S500) in-place without losing any user statuses or notes."""
    values_api = service.spreadsheets().values()
    resp = values_api.get(spreadsheetId=spreadsheet_id, range=f"{tab}!A2:S500").execute()
    rows = [r for r in resp.get("values", []) if any(str(cell).strip() for cell in r)]
    if not rows:
        return 0

    normalized = [r + [""] * (19 - len(r)) for r in rows]
    sorted_rows = sort_rows_by_priority(normalized)
    values_api.update(
        spreadsheetId=spreadsheet_id,
        range=f"{tab}!A2:S{len(sorted_rows) + 1}",
        valueInputOption="USER_ENTERED",
        body={"values": sorted_rows},
    ).execute()
    logger.info("Onglet '%s' trié (%d ligne(s)).", tab, len(sorted_rows))
    return len(sorted_rows)


def apply_full_row_formatting(service, spreadsheet_id: str) -> None:
    """Apply clean full-row conditional formatting (A:S) + Rang badge colors on Stages & Alternances."""
    meta = service.spreadsheets().get(spreadsheetId=spreadsheet_id).execute()
    sheets_by_title = {s["properties"]["title"]: s for s in meta.get("sheets", [])}

    requests: list[dict[str, Any]] = []
    for tab in ("Stages", "Alternances"):
        sheet_obj = sheets_by_title.get(tab)
        if not sheet_obj:
            continue
        sid = sheet_obj["properties"]["sheetId"]
        existing_rules = sheet_obj.get("conditionalFormats", [])
        # Delete existing rules from last to first to avoid duplicates
        for i in range(len(existing_rules) - 1, -1, -1):
            requests.append({"deleteConditionalFormatRule": {"sheetId": sid, "index": i}})

        full_row_range = {
            "sheetId": sid,
            "startRowIndex": 1,
            "endRowIndex": 500,
            "startColumnIndex": 0,
            "endColumnIndex": 19,
        }
        rang_col_range = {
            "sheetId": sid,
            "startRowIndex": 1,
            "endRowIndex": 500,
            "startColumnIndex": 0,
            "endColumnIndex": 1,
        }

        def add_formula_rule(rng: dict[str, Any], formula: str, bg_hex: str, fg_hex: str = "#111827", bold: bool = False) -> None:
            requests.append(
                {
                    "addConditionalFormatRule": {
                        "rule": {
                            "ranges": [rng],
                            "booleanRule": {
                                "condition": {
                                    "type": "CUSTOM_FORMULA",
                                    "values": [{"userEnteredValue": formula}],
                                },
                                "format": {
                                    "backgroundColor": _hex_to_rgb(bg_hex),
                                    "textFormat": {
                                        "foregroundColor": _hex_to_rgb(fg_hex),
                                        "bold": bold,
                                    },
                                },
                            },
                        },
                        "index": 0,
                    }
                }
            )

        # Added in reverse priority order (index 0 pushes to top)
        # Note: spreadsheet locale is fr_FR, so argument separator in formulas is ';'
        # 1. Full-row rules by Statut (col B)
        add_formula_rule(full_row_range, '=OR($B2="À voir";$B2="À remplir soi-même")', "#FFFFFF", "#111827", False)
        add_formula_rule(full_row_range, '=OR($B2="Refus";$B2="Archivé")', "#F4CCCC", "#7F7F7F", False)
        add_formula_rule(full_row_range, '=OR($B2="Postulé";$B2="Relancé")', "#FFF2CC", "#111827", False)
        add_formula_rule(full_row_range, '=OR($B2="Entretien";$B2="Offre reçue")', "#D9EAD3", "#111827", True)
        add_formula_rule(full_row_range, '=$B2="À postuler"', "#CFE2F3", "#111827", True)

        # 2. Rang badge rules on col A (higher priority on active white rows)
        add_formula_rule(rang_col_range, '=AND($A2="B";OR($B2="À voir";$B2="À remplir soi-même"))', "#EFEFEF", "#111827", True)
        add_formula_rule(rang_col_range, '=AND($A2="A";OR($B2="À voir";$B2="À remplir soi-même"))', "#D0E0E3", "#111827", True)
        add_formula_rule(rang_col_range, '=AND($A2="S";OR($B2="À voir";$B2="À remplir soi-même"))', "#B7E1CD", "#111827", True)

    if requests:
        service.spreadsheets().batchUpdate(
            spreadsheetId=spreadsheet_id,
            body={"requests": requests},
        ).execute()
        logger.info("Mise en forme conditionnelle pleine ligne appliquée sur Stages & Alternances.")


def update_dashboard(service, spreadsheet_id: str) -> None:
    """Update 'Synthèse' with Actions rapides du jour, KPIs, response rate, and live FILTER tables."""
    values_api = service.spreadsheets().values()
    sheet_ids = _get_sheet_ids(service, spreadsheet_id)
    if "Synthèse" not in sheet_ids:
        return

    left_rows = [
        ["Tableau de bord — Actions rapides du jour", "", ""],
        ["", "", ""],
        ["Actions rapides du jour", "Stages", "Alternances"],
        [
            "À trier aujourd'hui (À voir + À remplir soi-même)",
            '=COUNTIF(Stages!B2:B500;"À voir")+COUNTIF(Stages!B2:B500;"À remplir soi-même")',
            '=COUNTIF(Alternances!B2:B500;"À voir")+COUNTIF(Alternances!B2:B500;"À remplir soi-même")',
        ],
        [
            "Prêtes pour envoi mail Cas B (À postuler)",
            '=COUNTIF(Stages!B2:B500;"À postuler")',
            '=COUNTIF(Alternances!B2:B500;"À postuler")',
        ],
        [
            "Total candidatures envoyées",
            '=COUNTIF(Stages!B2:B500;"Postulé")+COUNTIF(Stages!B2:B500;"Relancé")+COUNTIF(Stages!B2:B500;"Entretien")+COUNTIF(Stages!B2:B500;"Offre reçue")',
            '=COUNTIF(Alternances!B2:B500;"Postulé")+COUNTIF(Alternances!B2:B500;"Relancé")+COUNTIF(Alternances!B2:B500;"Entretien")+COUNTIF(Alternances!B2:B500;"Offre reçue")',
        ],
        [
            "Taux de réponse positive (Entretiens / Envoyées)",
            '=IFERROR((COUNTIF(Stages!B2:B500;"Entretien")+COUNTIF(Stages!B2:B500;"Offre reçue"))/B6;0)',
            '=IFERROR((COUNTIF(Alternances!B2:B500;"Entretien")+COUNTIF(Alternances!B2:B500;"Offre reçue"))/C6;0)',
        ],
        ["Portails entreprises suivis", "=COUNTA('Portails Entreprises'!A2:A200)", ""],
        ["", "", ""],
        ["Répartition par Statut", "Stages", "Alternances"],
        ["À postuler", '=COUNTIF(Stages!B2:B500;"À postuler")', '=COUNTIF(Alternances!B2:B500;"À postuler")'],
        ["À voir", '=COUNTIF(Stages!B2:B500;"À voir")', '=COUNTIF(Alternances!B2:B500;"À voir")'],
        ["À remplir soi-même", '=COUNTIF(Stages!B2:B500;"À remplir soi-même")', '=COUNTIF(Alternances!B2:B500;"À remplir soi-même")'],
        ["Postulé", '=COUNTIF(Stages!B2:B500;"Postulé")', '=COUNTIF(Alternances!B2:B500;"Postulé")'],
        ["Relancé", '=COUNTIF(Stages!B2:B500;"Relancé")', '=COUNTIF(Alternances!B2:B500;"Relancé")'],
        ["Entretien", '=COUNTIF(Stages!B2:B500;"Entretien")', '=COUNTIF(Alternances!B2:B500;"Entretien")'],
        ["Offre reçue", '=COUNTIF(Stages!B2:B500;"Offre reçue")', '=COUNTIF(Alternances!B2:B500;"Offre reçue")'],
        ["Refus", '=COUNTIF(Stages!B2:B500;"Refus")', '=COUNTIF(Alternances!B2:B500;"Refus")'],
        ["", "", ""],
        ["Répartition par Rang", "Stages", "Alternances"],
        ["Rang S (Top priorité)", '=COUNTIF(Stages!A2:A500;"S")', '=COUNTIF(Alternances!A2:A500;"S")'],
        ["Rang A (Très bonne offre)", '=COUNTIF(Stages!A2:A500;"A")', '=COUNTIF(Alternances!A2:A500;"A")'],
        ["Rang B (Bonne offre)", '=COUNTIF(Stages!A2:A500;"B")', '=COUNTIF(Alternances!A2:A500;"B")'],
        ["Rang C (À considérer)", '=COUNTIF(Stages!A2:A500;"C")', '=COUNTIF(Alternances!A2:A500;"C")'],
    ]

    right_headers = [
        ["Offres actives à traiter — Stages (À postuler / À voir / À remplir soi-même)", "", "", "", "", "", "", "", ""],
        ["Rang", "Statut", "Entreprise", "Notoriété", "Intitulé", "Ville / Zone", "Mode", "Durée / Période", "Avantages détectés"],
        [
            '=IFERROR(FILTER(Stages!A2:I500;(Stages!B2:B500="À postuler")+(Stages!B2:B500="À voir")+(Stages!B2:B500="À remplir soi-même"));"Aucune offre active")',
            "", "", "", "", "", "", "", "",
        ],
    ]

    alt_headers = [
        ["Offres actives à traiter — Alternances", "", "", "", "", "", "", "", ""],
        ["Rang", "Statut", "Entreprise", "Notoriété", "Intitulé", "Ville / Zone", "Mode", "Durée / Période", "Avantages détectés"],
        [
            '=IFERROR(FILTER(Alternances!A2:I500;(Alternances!B2:B500="À postuler")+(Alternances!B2:B500="À voir")+(Alternances!B2:B500="À remplir soi-même"));"Aucune alternance active")',
            "", "", "", "", "", "", "", "",
        ],
    ]

    values_api.clear(spreadsheetId=spreadsheet_id, range="Synthèse!A1:N60").execute()
    values_api.batchUpdate(
        spreadsheetId=spreadsheet_id,
        body={
            "valueInputOption": "USER_ENTERED",
            "data": [
                {"range": "Synthèse!A1", "values": left_rows},
                {"range": "Synthèse!E1", "values": right_headers},
                {"range": "Synthèse!E25", "values": alt_headers},
            ],
        },
    ).execute()

    sid = sheet_ids["Synthèse"]
    service.spreadsheets().batchUpdate(
        spreadsheetId=spreadsheet_id,
        body={
            "requests": [
                # Format percent row (B7:C7)
                {
                    "repeatCell": {
                        "range": {"sheetId": sid, "startRowIndex": 6, "endRowIndex": 7, "startColumnIndex": 1, "endColumnIndex": 3},
                        "cell": {"userEnteredFormat": {"numberFormat": {"type": "PERCENT", "pattern": "0.0%"}}},
                        "fields": "userEnteredFormat.numberFormat",
                    }
                },
                # Format section headers E1:M1, E2:M2, E25:M25, E26:M26
                {
                    "repeatCell": {
                        "range": {"sheetId": sid, "startRowIndex": 0, "endRowIndex": 1, "startColumnIndex": 4, "endColumnIndex": 13},
                        "cell": {"userEnteredFormat": {"backgroundColor": _hex_to_rgb("#1E3A5F"), "textFormat": {"foregroundColor": _hex_to_rgb("#FFFFFF"), "bold": True}}},
                        "fields": "userEnteredFormat(backgroundColor,textFormat)",
                    }
                },
                {
                    "repeatCell": {
                        "range": {"sheetId": sid, "startRowIndex": 1, "endRowIndex": 2, "startColumnIndex": 4, "endColumnIndex": 13},
                        "cell": {"userEnteredFormat": {"backgroundColor": _hex_to_rgb("#E8F0FE"), "textFormat": {"foregroundColor": _hex_to_rgb("#111827"), "bold": True}}},
                        "fields": "userEnteredFormat(backgroundColor,textFormat)",
                    }
                },
                {
                    "repeatCell": {
                        "range": {"sheetId": sid, "startRowIndex": 24, "endRowIndex": 25, "startColumnIndex": 4, "endColumnIndex": 13},
                        "cell": {"userEnteredFormat": {"backgroundColor": _hex_to_rgb("#1E3A5F"), "textFormat": {"foregroundColor": _hex_to_rgb("#FFFFFF"), "bold": True}}},
                        "fields": "userEnteredFormat(backgroundColor,textFormat)",
                    }
                },
                {
                    "repeatCell": {
                        "range": {"sheetId": sid, "startRowIndex": 25, "endRowIndex": 26, "startColumnIndex": 4, "endColumnIndex": 13},
                        "cell": {"userEnteredFormat": {"backgroundColor": _hex_to_rgb("#E8F0FE"), "textFormat": {"foregroundColor": _hex_to_rgb("#111827"), "bold": True}}},
                        "fields": "userEnteredFormat(backgroundColor,textFormat)",
                    }
                },
            ]
        },
    ).execute()
    logger.info("Onglet 'Synthèse' mis à jour avec Actions rapides et listes FILTER.")


def refresh_sheet_layout(sheet_id: str | None = None) -> None:
    """Sort Stages & Alternances, apply full-row conditional colors, and refresh Synthèse."""
    spreadsheet_id = (sheet_id or os.getenv("GOOGLE_SHEET_ID", "")).strip()
    sa_path = pathlib.Path(os.getenv("GOOGLE_SERVICE_ACCOUNT_FILE", "service_account.json"))
    if not spreadsheet_id or not sa_path.exists():
        return
    service = _get_sheets_service()
    for tab in ("Stages", "Alternances"):
        sort_tab_in_sheet(service, spreadsheet_id, tab)
    apply_full_row_formatting(service, spreadsheet_id)
    update_dashboard(service, spreadsheet_id)


def sync_offers_to_sheet(offers: list[Offer], sheet_id: str | None = None) -> int:
    """Append new offers to 'Stages' or 'Alternances', then sort, style, and refresh dashboard."""
    spreadsheet_id = (sheet_id or os.getenv("GOOGLE_SHEET_ID", "")).strip()
    sa_path = pathlib.Path(os.getenv("GOOGLE_SERVICE_ACCOUNT_FILE", "service_account.json"))

    grouped: dict[str, list[Offer]] = {"Stages": [], "Alternances": []}
    for o in offers:
        grouped[_target_tab(o)].append(o)

    if not spreadsheet_id or not sa_path.exists():
        if offers:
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

    service = _get_sheets_service()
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

        sheets_api.append(
            spreadsheetId=spreadsheet_id,
            range=f"{tab}!A2",
            valueInputOption="USER_ENTERED",
            insertDataOption="OVERWRITE",
            body={"values": rows_to_append},
        ).execute()
        total_added += len(rows_to_append)
        logger.info("%d nouvelle(s) offre(s) ajoutée(s) dans '%s'.", len(rows_to_append), tab)

    # Always sort by priority, ensure full-row colors, and refresh dashboard
    for tab in ("Stages", "Alternances"):
        sort_tab_in_sheet(service, spreadsheet_id, tab)
    apply_full_row_formatting(service, spreadsheet_id)
    update_dashboard(service, spreadsheet_id)

    return total_added


if __name__ == "__main__":
    from dotenv import load_dotenv

    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)-7s | %(message)s")
    load_dotenv(override=True)
    refresh_sheet_layout()
