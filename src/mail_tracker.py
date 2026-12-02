from __future__ import annotations

import email
import imaplib
import logging
import os
import pathlib
import re
from datetime import date, timedelta
from email.header import decode_header

from dotenv import load_dotenv

from src.models import normalize_text

logger = logging.getLogger("mail-tracker")

POSITIVE_PATTERNS = [
    r"\bentretien\b",
    r"\binterview\b",
    r"\bvisio\b",
    r"\brencontrer\b",
    r"\bcreneau\b",
    r"\bdisponibilite",
    r"suite\s+favorable",
    r"retenu\s+votre\s+candidature",
    r"appel\s+telephonique",
    r"echanger\s+avec\s+vous",
]

NEGATIVE_PATTERNS = [
    r"ne\s+pas\s+retenir",
    r"ne\s+pouvons\s+(?:pas\s+)?(?:donner\s+suite|retenir)",
    r"malheureusement",
    r"au\s+regret",
    r"pas\s+retenue",
    r"autre\s+candidat",
    r"profils?\s+plus\s+en\s+adequation",
    r"\bunfortunately\b",
    r"not\s+(?:been\s+)?selected",
    r"regret\s+to\s+inform",
    r"decided\s+not\s+to\s+move\s+forward",
]

ACK_PATTERNS = [
    r"bien\s+recu",
    r"confirmons\s+la\s+reception",
    r"accuse\s+de\s+reception",
    r"candidature\s+a\s+bien\s+ete",
    r"thank\s+you\s+for\s+applying",
    r"we\s+have\s+received\s+your\s+application",
]


def _decode_mime(value: str) -> str:
    parts = decode_header(value or "")
    out: list[str] = []
    for chunk, enc in parts:
        if isinstance(chunk, bytes):
            out.append(chunk.decode(enc or "utf-8", errors="replace"))
        else:
            out.append(str(chunk))
    return "".join(out)


def classify_reply(subject: str, body: str) -> str | None:
    """Return 'Entretien', 'Refus', 'AR', or None."""
    norm = normalize_text(f"{subject} {body}")
    if any(re.search(p, norm) for p in NEGATIVE_PATTERNS):
        return "Refus"
    if any(re.search(p, norm) for p in POSITIVE_PATTERNS):
        return "Entretien"
    if any(re.search(p, norm) for p in ACK_PATTERNS):
        return "AR"
    return None


def _company_token(company: str) -> str:
    norm = normalize_text(company)
    norm = re.sub(r"\b(?:france|group|groupe|services|sa|sas|technology|technologies|solutions|informatiques|personal|finance|mobility)\b", " ", norm)
    tokens = [t for t in re.split(r"[^a-z0-9]+", norm) if len(t) >= 3]
    return tokens[0] if tokens else norm.strip()


def fetch_recent_emails(days: int = 30) -> list[dict[str, str]]:
    load_dotenv(override=True)
    addr = os.getenv("GMAIL_ADDRESS", "").strip()
    pwd = os.getenv("GMAIL_APP_PASSWORD", "").strip()
    if not addr or not pwd:
        logger.info("Mail tracker skipped (GMAIL_ADDRESS / GMAIL_APP_PASSWORD manquants).")
        return []

    since_str = (date.today() - timedelta(days=days)).strftime("%d-%b-%Y")
    messages: list[dict[str, str]] = []

    with imaplib.IMAP4_SSL("imap.gmail.com", 993) as imap:
        imap.login(addr, pwd)
        imap.select("INBOX", readonly=True)
        status, data = imap.search(None, f'(SINCE "{since_str}")')
        if status != "OK" or not data or not data[0]:
            return []

        ids = data[0].split()[-150:]  # Last 150 inbox messages within window
        for mid in ids:
            st, msg_data = imap.fetch(mid, "(RFC822.HEADER BODY.PEEK[TEXT]<0.2000>)")
            if st != "OK" or not msg_data:
                continue
            raw_hdr = b""
            raw_body = b""
            for part in msg_data:
                if isinstance(part, tuple):
                    if b"HEADER" in part[0]:
                        raw_hdr = part[1]
                    else:
                        raw_body = part[1]
            parsed = email.message_from_bytes(raw_hdr)
            sender = _decode_mime(parsed.get("From", ""))
            subject = _decode_mime(parsed.get("Subject", ""))
            # Ignore our own scanner alert emails
            if "[Stage" in subject or addr.lower() in sender.lower():
                continue
            body_txt = raw_body.decode("utf-8", errors="ignore")
            messages.append({"sender": sender, "subject": subject, "body": body_txt})

    return messages


def sync_mail_replies_to_sheet(days: int = 30) -> int:
    """Check Gmail inbox for replies from companies where Statut is Postulé/Relancé and update Sheet."""
    load_dotenv(override=True)
    sheet_id = os.getenv("GOOGLE_SHEET_ID", "").strip()
    sa_path = pathlib.Path(os.getenv("GOOGLE_SERVICE_ACCOUNT_FILE", "service_account.json"))
    if not sheet_id or not sa_path.exists():
        return 0

    emails = fetch_recent_emails(days=days)
    if not emails:
        logger.info("Aucun email pertinent à analyser sur les %d derniers jours.", days)
        return 0

    from google.oauth2 import service_account
    from googleapiclient.discovery import build

    creds = service_account.Credentials.from_service_account_file(
        str(sa_path),
        scopes=["https://www.googleapis.com/auth/spreadsheets"],
    )
    values_api = build("sheets", "v4", credentials=creds, cache_discovery=False).spreadsheets().values()
    updates = 0

    for tab in ("Stages", "Alternances"):
        rows = values_api.get(spreadsheetId=sheet_id, range=f"{tab}!A2:P500").execute().get("values", [])
        for idx, row in enumerate(rows, start=2):
            if len(row) < 3:
                continue
            row = row + [""] * (16 - len(row))
            statut = row[1].strip()
            company = row[2].strip()
            notes = row[15].strip()
            if statut not in ("Postulé", "Relancé"):
                continue

            token = _company_token(company)
            if len(token) < 3:
                continue

            for m in reversed(emails):
                haystack = normalize_text(f"{m['sender']} {m['subject']}")
                if token not in haystack:
                    continue
                outcome = classify_reply(m["subject"], m["body"])
                if not outcome:
                    continue

                stamp = date.today().strftime("%d/%m")
                note_entry = f"[{stamp}] Mail {outcome} : {m['subject'][:70]}"
                if note_entry in notes:
                    break

                new_notes = f"{notes} | {note_entry}".strip(" |")
                if outcome in ("Entretien", "Refus"):
                    values_api.update(
                        spreadsheetId=sheet_id,
                        range=f"{tab}!B{idx}",
                        valueInputOption="USER_ENTERED",
                        body={"values": [[outcome]]},
                    ).execute()
                values_api.update(
                    spreadsheetId=sheet_id,
                    range=f"{tab}!P{idx}",
                    valueInputOption="USER_ENTERED",
                    body={"values": [[new_notes]]},
                ).execute()
                logger.info("Suivi mail [%s] %s -> %s (%s)", tab, company, outcome, m["subject"][:50])
                updates += 1
                break

    if updates > 0:
        from src.storage.gsheets_sync import refresh_sheet_layout

        refresh_sheet_layout(sheet_id)

    return updates


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)-7s | %(message)s")
    n = sync_mail_replies_to_sheet(days=30)
    print(f"Suivi Gmail terminé : {n} offre(s) mise(s) à jour dans le Sheet.")
