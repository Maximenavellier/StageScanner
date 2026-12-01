from __future__ import annotations

import html
import logging
import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from src.models import Offer

logger = logging.getLogger(__name__)


def build_email_content(offers: list[Offer], sheet_id: str) -> tuple[str, str, str]:
    count = len(offers)
    subject = f"[Stage Data Analyst] {count} nouvelle(s) offre(s) 3 mois (Mai–Juillet 2027)"
    sheet_url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/edit" if sheet_id else ""

    text_lines = [
        f"{count} nouvelle(s) offre(s) de stage Data Analyst (3 mois / Mai–Juillet 2027) détectée(s), triée(s) par attractivité :",
        "",
    ]
    html_rows: list[str] = []
    for o in offers:
        text_lines.append(
            f"[{o.rank}] {o.company} — {o.title} | {o.zone_label or o.location} ({o.work_mode}) | "
            f"{o.duration_text} | {o.justification} | {o.url}"
        )
        html_rows.append(
            "<tr>"
            f"<td style='padding:6px 10px;font-weight:bold;text-align:center;'>{html.escape(o.rank)}</td>"
            f"<td style='padding:6px 10px;'>{html.escape(o.company)}</td>"
            f"<td style='padding:6px 10px;'><a href='{html.escape(o.url)}'>{html.escape(o.title)}</a></td>"
            f"<td style='padding:6px 10px;'>{html.escape(o.zone_label or o.location)} ({html.escape(o.work_mode)})</td>"
            f"<td style='padding:6px 10px;'>{html.escape(o.duration_text)}</td>"
            f"<td style='padding:6px 10px;'>{html.escape(o.justification)}</td>"
            "</tr>"
        )

    if sheet_url:
        text_lines.extend(["", f"Google Sheet de suivi : {sheet_url}"])

    html_body = (
        "<html><body style='font-family:Arial,sans-serif;color:#1f2937;'>"
        f"<h3>{count} nouvelle(s) offre(s) de stage Data Analyst (Mai–Juillet 2027)</h3>"
        "<table border='1' cellspacing='0' cellpadding='0' style='border-collapse:collapse;font-size:13px;'>"
        "<tr style='background:#1E3A5F;color:#fff;'>"
        "<th style='padding:6px 10px;'>Rang</th><th style='padding:6px 10px;'>Entreprise</th>"
        "<th style='padding:6px 10px;'>Intitulé</th><th style='padding:6px 10px;'>Lieu</th>"
        "<th style='padding:6px 10px;'>Durée / Période</th><th style='padding:6px 10px;'>Points forts</th>"
        "</tr>"
        + "".join(html_rows)
        + "</table>"
        + (f"<p><a href='{html.escape(sheet_url)}'>Ouvrir le Google Sheet de suivi</a></p>" if sheet_url else "")
        + "</body></html>"
    )
    return subject, "\n".join(text_lines), html_body


def send_gmail_alert(offers: list[Offer], sheet_id: str | None = None) -> bool:
    if not offers:
        return False

    gmail_addr = os.getenv("GMAIL_ADDRESS", "").strip()
    app_pwd = os.getenv("GMAIL_APP_PASSWORD", "").strip()
    if not gmail_addr or not app_pwd:
        logger.info("Alerte Gmail non envoyée (GMAIL_APP_PASSWORD non configuré dans .env).")
        return False

    sid = (sheet_id or os.getenv("GOOGLE_SHEET_ID", "")).strip()
    subject, text_body, html_body = build_email_content(offers, sid)

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = gmail_addr
    msg["To"] = gmail_addr
    msg.attach(MIMEText(text_body, "plain", "utf-8"))
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=20) as server:
        server.login(gmail_addr, app_pwd)
        server.sendmail(gmail_addr, [gmail_addr], msg.as_string())

    logger.info("Alerte Gmail envoyée à %s (%d offre(s)).", gmail_addr, len(offers))
    return True
