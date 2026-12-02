from __future__ import annotations

import argparse
import logging
import os
import pathlib
import re
import smtplib
from datetime import date
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any

from dotenv import load_dotenv
from pypdf import PdfReader
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from src.models import normalize_text

logger = logging.getLogger("kit-generator")

NAVY = colors.HexColor("#1B365D")
DARK = colors.HexColor("#111827")
MUTED = colors.HexColor("#4B5563")
RULE = colors.HexColor("#CBD5E1")

EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")


def slugify(text: str) -> str:
    clean = re.sub(r"[^a-z0-9]+", "_", normalize_text(text)).strip("_")
    return clean[:40] or "offre"


def detect_focus(title: str) -> str:
    t = normalize_text(title)
    if any(k in t for k in ("power bi", "bi ", "business intelligence", "reporting", "controle de gestion")):
        return "bi"
    if any(k in t for k in ("engineer", "modeler", "plateforme", "pipeline", "etl")):
        return "engineering"
    if any(k in t for k in ("scientist", "ia", "ai ", "genai", "vision", "forecast")):
        return "ai"
    return "analyst"


def generate_tailored_cv(
    output_path: pathlib.Path,
    company: str,
    title: str,
    is_alternance: bool = False,
) -> None:
    focus = detect_focus(title)
    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=11 * mm,
        bottomMargin=10 * mm,
        title=f"CV Maxime Navellier - {company}",
        author="Maxime Navellier",
    )
    page_w = A4[0] - doc.leftMargin - doc.rightMargin

    s_name = ParagraphStyle("Name", fontName="Helvetica-Bold", fontSize=18, leading=21, textColor=NAVY, alignment=TA_CENTER, spaceAfter=2)
    s_sub = ParagraphStyle("Sub", fontName="Helvetica-Bold", fontSize=10.2, leading=13, textColor=DARK, alignment=TA_CENTER, spaceAfter=3)
    s_contact = ParagraphStyle("Contact", fontName="Helvetica", fontSize=8.6, leading=11.5, textColor=MUTED, alignment=TA_CENTER, spaceAfter=5)
    s_sec = ParagraphStyle("Sec", fontName="Helvetica-Bold", fontSize=10, leading=12, textColor=NAVY, spaceBefore=6, spaceAfter=2)
    s_body = ParagraphStyle("Body", fontName="Helvetica", fontSize=8.9, leading=11.8, textColor=DARK, alignment=TA_JUSTIFY, spaceAfter=2)
    s_skill = ParagraphStyle("Skill", fontName="Helvetica", fontSize=8.9, leading=11.6, textColor=DARK, alignment=TA_LEFT, spaceAfter=1.5)
    s_role = ParagraphStyle("Role", fontName="Helvetica-Bold", fontSize=9.3, leading=12, textColor=DARK)
    s_date = ParagraphStyle("Date", fontName="Helvetica-Oblique", fontSize=8.7, leading=12, textColor=MUTED, alignment=TA_RIGHT)
    s_org = ParagraphStyle("Org", fontName="Helvetica-Oblique", fontSize=8.7, leading=11, textColor=MUTED, spaceAfter=1.5)
    s_bul = ParagraphStyle("Bul", fontName="Helvetica", fontSize=8.8, leading=11.4, textColor=DARK, leftIndent=10, firstLineIndent=-7, spaceAfter=1.2)

    def section(name: str) -> list:
        return [Paragraph(name.upper(), s_sec), HRFlowable(width="100%", thickness=0.8, color=NAVY, spaceBefore=0, spaceAfter=4)]

    def hrow(left: str, right: str) -> Table:
        t = Table([[Paragraph(left, s_role), Paragraph(right, s_date)]], colWidths=[page_w * 0.72, page_w * 0.28])
        t.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
        return t

    contract_banner = (
        "ALTERNANCE DATA ANALYST / BI — RENTRÉE SEPTEMBRE 2027 (MASTER 2 SIAD)"
        if is_alternance
        else "STAGE DATA ANALYST / BI — 3 MOIS (MAI À JUILLET 2027)"
    )

    skill_blocks = {
        "sql": "<b>Langages & Bases de données :</b> SQL (Niveau avancé), Python (Pandas, Streamlit, traitement et analyse de données), JavaScript (Intermédiaire), C, Prolog.",
        "bi": "<b>Data Visualisation & BI :</b> Power BI (tableaux de bord dynamiques, corrélations), Tableau, Excel (Intermédiaire), suivi de KPIs et reporting.",
        "eng": "<b>Ingénierie, Automatisation & DevOps :</b> Liquibase (gestion de bases de données), GitLab CI/CD, Docker, Cypress (tests E2E), JSON, YAML, APIs REST.",
        "ai": "<b>Méthodes analytiques & IA :</b> Probabilités et statistiques appliquées, exploration de données, ajustement d'hyperparamètres.",
    }
    order_map = {
        "bi": ["bi", "sql", "ai", "eng"],
        "engineering": ["sql", "eng", "bi", "ai"],
        "ai": ["ai", "sql", "bi", "eng"],
        "analyst": ["sql", "bi", "eng", "ai"],
    }
    ordered_skills = [skill_blocks[k] for k in order_map[focus]]

    profil_tail = (
        f"je souhaite rejoindre {company} en alternance (12 mois, septembre 2027) pour contribuer durablement à vos projets data et décisionnels."
        if is_alternance
        else f"je souhaite rejoindre {company} pour un stage de 3 mois (mai à juillet 2027) et apporter une contribution concrète et rapide à vos projets data."
    )

    story: list = [
        Paragraph("MAXIME NAVELLIER", s_name),
        Paragraph(contract_banner, s_sub),
        Paragraph(
            "59600 Gognies-Chaussée (Mobile Lille, Valenciennes, Maubeuge & Remote) &nbsp;|&nbsp; "
            "07 89 36 54 17 &nbsp;|&nbsp; maximenavellier12@gmail.com<br/>"
            "Permis B1 &nbsp;|&nbsp; github.com/Maximenavellier &nbsp;|&nbsp; LinkedIn : Maxime Navellier",
            s_contact,
        ),
        HRFlowable(width="100%", thickness=0.6, color=RULE, spaceBefore=0, spaceAfter=2),
    ]
    story.extend(section("Profil"))
    story.append(
        Paragraph(
            "Étudiant en Master 1 SIAD (Systèmes d'Information et Aide à la Décision) à l'Université de Lille, "
            "doté d'une solide maîtrise de SQL, Python et des outils de Business Intelligence (Power BI, Tableau). "
            f"Fort de mes expériences en automatisation et analyse de données complexes, {profil_tail}",
            s_body,
        )
    )

    story.extend(section("Compétences techniques"))
    for s in ordered_skills:
        story.append(Paragraph(s, s_skill))

    story.extend(section("Expérience professionnelle"))
    story.append(hrow("Stagiaire QA & Automatisation", "Avril 2026 – Juin 2026"))
    story.append(Paragraph("DRASI — Rectorat de Lille", s_org))
    for b in [
        "Développement de scripts JavaScript pour l'automatisation des tests de bout en bout avec Cypress (application ORAEEE).",
        "Rédaction de scripts SQL et fichiers YAML, et gestion de l'évolution des bases de données avec Liquibase.",
        "Manipulation de fichiers JSON et intégration dans les chaînes CI/CD (GitLab CI/CD et Docker).",
    ]:
        story.append(Paragraph(f"• &nbsp;{b}", s_bul))

    story.extend(section("Projets Data & Analytiques"))
    story.append(hrow("Création d'une application IA de veille presse (« CulturIA »)", "Oct. 2025 – Mars 2026"))
    story.append(Paragraph("Projet universitaire — INSA Hauts-de-France, Valenciennes", s_org))
    for b in [
        "Co-développement d'une application web Python (Streamlit) d'agrégation et d'analyse d'articles de presse.",
        "Appel et intégration de l'API GNews pour la collecte automatisée et la recherche contextuelle d'articles.",
        "Optimisation des performances du modèle par ajustement des hyperparamètres.",
    ]:
        story.append(Paragraph(f"• &nbsp;{b}", s_bul))

    story.append(Spacer(1, 2.5))
    story.append(hrow("Analyse statistique de données planétaires de la NASA", "Nov. 2025 – Déc. 2025"))
    story.append(Paragraph("Projet personnel — Python & Power BI", s_org))
    for b in [
        "Développement d'algorithmes d'exploitation et d'interprétation de jeux de données spatiales issus de la NASA.",
        "Recherche statistique d'exoplanètes présentant des conditions de viabilité similaires à la Terre.",
        "Conception de nuages de points dynamiques et analyse visuelle des corrélations sous Power BI.",
    ]:
        story.append(Paragraph(f"• &nbsp;{b}", s_bul))

    story.extend(section("Formation"))
    story.append(hrow("Master SIAD — Systèmes d'Information et Aide à la Décision", "Sept. 2026 – Présent"))
    story.append(Paragraph("Université de Lille, Villeneuve-d'Ascq", s_org))
    story.append(Spacer(1, 1.5))
    story.append(hrow("Licence 3 Informatique", "2023 – 2026"))
    story.append(Paragraph("INSA Hauts-de-France, Valenciennes", s_org))
    story.append(Paragraph("• &nbsp;Bases de données (SQL), Algorithmique (C, Python, Prolog), Probabilités et statistiques appliquées.", s_bul))
    story.append(Spacer(1, 1.5))
    story.append(hrow("Baccalauréat Général", "2023"))
    story.append(Paragraph("Lycée des Nerviens, Bavay — Spécialités SES et NSI, option Mathématiques complémentaires", s_org))

    story.extend(section("Certification, Langues & Centres d'intérêt"))
    story.append(Paragraph("<b>Certification :</b> IBM — Statistics for Data Science with Python.", s_skill))
    story.append(Paragraph("<b>Langues :</b> Français (natif) &nbsp;|&nbsp; Anglais (technique et conversationnel).", s_skill))
    story.append(Paragraph("<b>Centres d'intérêt :</b> Finances & Investissement, Astronomie, Photographie, Sport Automobile (WRC) & Simracing.", s_skill))

    doc.build(story)
    if len(PdfReader(str(output_path)).pages) != 1:
        raise RuntimeError(f"CV {output_path} dépasse 1 page.")


def generate_cover_letter(
    output_path: pathlib.Path,
    company: str,
    title: str,
    location: str,
    duration_text: str,
    is_alternance: bool = False,
) -> str:
    negotiate_3m = (not is_alternance) and ("à négocier 3 mois" in duration_text.lower() or "6 mois" in duration_text.lower() or "6 months" in duration_text.lower())

    if is_alternance:
        subject = f"Objet : Candidature Alternance — {title} (Septembre 2027)"
        p1 = (
            f"Actuellement étudiant en Master 1 SIAD (Systèmes d'Information et Aide à la Décision) à l'Université de Lille, "
            f"je vous adresse ma candidature pour le poste « {title} » au sein de {company} ({location}) pour la rentrée de septembre 2027 (Master 2, 12 mois)."
        )
        p3 = (
            f"Rejoindre {company} en alternance représente pour moi l'opportunité de m'investir sur la durée dans vos projets data, "
            "de la structuration SQL/Python jusqu'à la restitution décisionnelle sous Power BI ou Tableau."
        )
    else:
        subject = f"Objet : Candidature Stage 3 mois (Mai–Juillet 2027) — {title}"
        p1 = (
            f"Actuellement étudiant en Master 1 SIAD (Systèmes d'Information et Aide à la Décision) à l'Université de Lille, "
            f"je vous adresse ma candidature pour votre offre « {title} » chez {company} ({location})."
        )
        if negotiate_3m:
            p3 = (
                "Ma convention universitaire porte sur une durée de 3 mois intensifs (mai à juillet 2027). "
                "Même si votre annonce mentionne un format plus long, mon autonomie technique déjà éprouvée en stage me permet "
                "de délivrer un périmètre concret et mesurable dès les premières semaines (refonte de tableaux de bord, automatisation SQL/Python ou analyses ad hoc)."
            )
        else:
            p3 = (
                "Disponible de mai à juillet 2027 (3 mois), je souhaite mettre ma rigueur et ma rapidité de prise en main "
                f"au service de vos équipes chez {company} sur des livrables data concrets."
            )

    p2 = (
        "Issu d'une Licence Informatique à l'INSA Hauts-de-France et certifié IBM (Statistics for Data Science with Python), "
        "je maîtrise SQL (niveau avancé), Python (Pandas, Streamlit), Power BI et Tableau. Lors de mon stage QA & Automatisation à la DRASI "
        "du Rectorat de Lille, j'ai développé des scripts d'automatisation (JavaScript/Cypress), géré des évolutions de bases de données "
        "(SQL/YAML/Liquibase) et travaillé en intégration continue (GitLab CI/CD, Docker). J'ai complété cette pratique par des projets data "
        "(application Streamlit + API GNews « CulturIA » et analyse statistique de données NASA sous Power BI)."
    )

    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=f"Lettre de motivation Maxime Navellier - {company}",
        author="Maxime Navellier",
    )
    s_head = ParagraphStyle("H", fontName="Helvetica-Bold", fontSize=12, leading=15, textColor=NAVY, spaceAfter=2)
    s_meta = ParagraphStyle("M", fontName="Helvetica", fontSize=9.5, leading=13, textColor=MUTED, spaceAfter=12)
    s_sub = ParagraphStyle("S", fontName="Helvetica-Bold", fontSize=10.5, leading=14, textColor=DARK, spaceBefore=6, spaceAfter=14)
    s_p = ParagraphStyle("P", fontName="Helvetica", fontSize=10, leading=15, textColor=DARK, alignment=TA_JUSTIFY, spaceAfter=10)

    story = [
        Paragraph("Maxime Navellier", s_head),
        Paragraph("59600 Gognies-Chaussée | 07 89 36 54 17 | maximenavellier12@gmail.com<br/>github.com/Maximenavellier | LinkedIn : Maxime Navellier", s_meta),
        HRFlowable(width="100%", thickness=0.6, color=RULE, spaceBefore=0, spaceAfter=12),
        Paragraph(f"À l'attention de l'équipe recrutement — {company}<br/>Le {date.today().strftime('%d/%m/%Y')}", s_meta),
        Paragraph(subject, s_sub),
        Paragraph("Madame, Monsieur,", s_p),
        Paragraph(p1, s_p),
        Paragraph(p2, s_p),
        Paragraph(p3, s_p),
        Paragraph("Je reste à votre disposition pour un entretien afin de vous présenter plus en détail ma motivation et mes réalisations. Je vous prie d'agréer, Madame, Monsieur, l'expression de mes salutations distinguées.", s_p),
        Spacer(1, 10),
        Paragraph("<b>Maxime Navellier</b>", s_p),
    ]
    doc.build(story)

    short_msg = (
        f"{subject}\n\nBonjour,\n\n{p1}\n\n"
        f"{p3}\n\n"
        "Opérationnel sur SQL (avancé), Python (Pandas, Streamlit), Power BI et Tableau (stage DRASI Rectorat de Lille + projets CulturIA / NASA), "
        "je joins mon CV et ma lettre de motivation.\n\nCordialement,\nMaxime Navellier — 07 89 36 54 17"
    )
    return short_msg


def generate_kit_for_offer(
    company: str,
    title: str,
    location: str,
    duration_text: str,
    dedup_id: str,
    is_alternance: bool = False,
    base_dir: pathlib.Path = pathlib.Path("candidatures"),
) -> pathlib.Path:
    folder = base_dir / f"{slugify(company)}_{dedup_id[:8]}"
    folder.mkdir(parents=True, exist_ok=True)
    comp_slug = slugify(company)
    cv_path = folder / f"CV_Maxime_Navellier_{comp_slug}.pdf"
    lm_path = folder / f"LM_Maxime_Navellier_{comp_slug}.pdf"
    msg_path = folder / "message_court.txt"

    generate_tailored_cv(cv_path, company=company, title=title, is_alternance=is_alternance)
    short_msg = generate_cover_letter(
        lm_path,
        company=company,
        title=title,
        location=location,
        duration_text=duration_text,
        is_alternance=is_alternance,
    )
    msg_path.write_text(short_msg, encoding="utf-8")
    return folder


def _get_sheets_service():
    from google.oauth2 import service_account
    from googleapiclient.discovery import build

    sa_path = pathlib.Path(os.getenv("GOOGLE_SERVICE_ACCOUNT_FILE", "service_account.json"))
    creds = service_account.Credentials.from_service_account_file(
        str(sa_path),
        scopes=["https://www.googleapis.com/auth/spreadsheets"],
    )
    return build("sheets", "v4", credentials=creds, cache_discovery=False)


def sync_kits_for_sheet(send_approved: bool = False) -> tuple[int, int]:
    """Generate personalized CV + LM kits for offers in Stages & Alternances, mark Mode envoi, and optionally send approved email applications."""
    load_dotenv(override=True)
    sheet_id = os.getenv("GOOGLE_SHEET_ID", "").strip()
    if not sheet_id:
        raise RuntimeError("GOOGLE_SHEET_ID manquant dans .env")

    svc = _get_sheets_service()
    values_api = svc.spreadsheets().values()
    kits_created = 0
    emails_sent = 0

    for tab in ("Stages", "Alternances"):
        is_alt = tab == "Alternances"
        resp = values_api.get(spreadsheetId=sheet_id, range=f"{tab}!A2:S500").execute()
        rows = resp.get("values", [])
        for idx, row in enumerate(rows, start=2):
            if len(row) < 5 or not row[2].strip():
                continue
            row = row + [""] * (19 - len(row))
            statut = row[1].strip()
            company = row[2].strip()
            title = row[4].strip()
            location = row[5].strip()
            duration_text = row[7].strip()
            notes = row[15].strip()
            dedup_id = row[16].strip() or slugify(title)[:8]
            existing_mode = row[17].strip()
            existing_kit = row[18].strip()

            email_match = EMAIL_RE.search(notes) or EMAIL_RE.search(existing_mode)
            target_email = email_match.group(0) if email_match else ""
            if existing_mode == "Email auto":
                mode_label = "Email auto"
            else:
                mode_label = f"Auto Gmail ({target_email})" if target_email else "À remplir soi-même"

            kit_folder_str = existing_kit
            if not kit_folder_str and statut in ("À voir", "À postuler", "À remplir soi-même"):
                folder = generate_kit_for_offer(
                    company=company,
                    title=title,
                    location=location,
                    duration_text=duration_text,
                    dedup_id=dedup_id,
                    is_alternance=is_alt,
                )
                kit_folder_str = str(folder)
                kits_created += 1

            # Update Mode envoi (R) & Dossier CV/LM (S)
            if mode_label != existing_mode or kit_folder_str != existing_kit:
                values_api.update(
                    spreadsheetId=sheet_id,
                    range=f"{tab}!R{idx}:S{idx}",
                    valueInputOption="USER_ENTERED",
                    body={"values": [[mode_label, kit_folder_str]]},
                ).execute()

            # Send ONLY when user explicitly validated (Statut == "À postuler")
            if send_approved and statut == "À postuler":
                if not target_email:
                    logger.warning(
                        "Offre '%s — %s' (%s ligne %d) est 'À postuler' mais aucun email valide trouvé dans Notes / Contact : ignorée.",
                        company,
                        title,
                        tab,
                        idx,
                    )
                    continue

                if not kit_folder_str or not pathlib.Path(kit_folder_str).exists():
                    folder = generate_kit_for_offer(
                        company=company,
                        title=title,
                        location=location,
                        duration_text=duration_text,
                        dedup_id=dedup_id,
                        is_alternance=is_alt,
                    )
                    kit_folder_str = str(folder)
                    kits_created += 1

                folder_p = pathlib.Path(kit_folder_str)
                try:
                    _send_application_email(target_email, company, folder_p)
                except Exception as exc:
                    logger.warning("Échec envoi email à %s (%s) : %s", target_email, company, exc)
                    continue

                emails_sent += 1
                stamp = date.today().strftime("%d/%m")
                sent_note = f"[{stamp}] Envoyé par email à {target_email}"
                new_notes = f"{notes} | {sent_note}".strip(" |") if sent_note not in notes else notes

                values_api.batchUpdate(
                    spreadsheetId=sheet_id,
                    body={
                        "valueInputOption": "USER_ENTERED",
                        "data": [
                            {"range": f"{tab}!B{idx}", "values": [["Postulé"]]},
                            {"range": f"{tab}!N{idx}", "values": [[date.today().isoformat()]]},
                            {"range": f"{tab}!P{idx}", "values": [[new_notes]]},
                            {"range": f"{tab}!R{idx}:S{idx}", "values": [["Email auto", kit_folder_str]]},
                        ],
                    },
                ).execute()

    if emails_sent > 0:
        from src.storage.gsheets_sync import refresh_sheet_layout

        refresh_sheet_layout(sheet_id)

    return kits_created, emails_sent


def _send_application_email(to_email: str, company: str, folder: pathlib.Path) -> None:
    gmail_addr = os.getenv("GMAIL_ADDRESS", "").strip()
    app_pwd = os.getenv("GMAIL_APP_PASSWORD", "").strip()
    if not gmail_addr or not app_pwd:
        raise RuntimeError("GMAIL_ADDRESS ou GMAIL_APP_PASSWORD manquant.")

    raw_msg = (folder / "message_court.txt").read_text(encoding="utf-8")
    lines = raw_msg.splitlines()
    subject = lines[0].replace("Objet :", "").strip() if lines and lines[0].startswith("Objet") else f"Candidature Data Analyst — {company}"
    body = "\n".join(lines[2:]) if len(lines) > 2 else raw_msg

    msg = MIMEMultipart()
    msg["Subject"] = subject
    msg["From"] = gmail_addr
    msg["To"] = to_email
    msg.attach(MIMEText(body, "plain", "utf-8"))

    for pdf in sorted(folder.glob("*.pdf")):
        part = MIMEApplication(pdf.read_bytes(), _subtype="pdf")
        part.add_header("Content-Disposition", "attachment", filename=pdf.name)
        msg.attach(part)

    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=20) as server:
        server.login(gmail_addr, app_pwd)
        server.sendmail(gmail_addr, [to_email], msg.as_string())
    logger.info("Candidature envoyée à %s (%s) avec %d PDFs.", to_email, company, len(list(folder.glob("*.pdf"))))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)-7s | %(message)s")
    parser = argparse.ArgumentParser(description="Génère les kits CV/LM personnalisés et envoie les candidatures validées.")
    parser.add_argument("--send-approved", action="store_true", help="Envoie par Gmail les offres validées (Statut='À postuler' avec email contact).")
    args = parser.parse_args()
    kits, sent = sync_kits_for_sheet(send_approved=args.send_approved)
    print(f"Kits générés: {kits} | Candidatures envoyées: {sent}")
