from __future__ import annotations

import pathlib

from pypdf import PdfReader
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

NAVY = colors.HexColor("#1B365D")
DARK = colors.HexColor("#111827")
MUTED = colors.HexColor("#4B5563")
RULE = colors.HexColor("#CBD5E1")


def build_cv(output_path: pathlib.Path, mode: str = "stage") -> None:
    is_alt = mode == "alternance"
    doc_title = (
        "CV Maxime Navellier - Alternance Data Analyst (Septembre 2027)"
        if is_alt
        else "CV Maxime Navellier - Stage Data Analyst (Mai-Juillet 2027)"
    )
    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=11 * mm,
        bottomMargin=10 * mm,
        title=doc_title,
        author="Maxime Navellier",
    )

    page_w = A4[0] - doc.leftMargin - doc.rightMargin

    s_name = ParagraphStyle(
        "Name",
        fontName="Helvetica-Bold",
        fontSize=18,
        leading=21,
        textColor=NAVY,
        alignment=TA_CENTER,
        spaceAfter=2,
    )
    s_subtitle = ParagraphStyle(
        "Subtitle",
        fontName="Helvetica-Bold",
        fontSize=10.5,
        leading=13,
        textColor=DARK,
        alignment=TA_CENTER,
        spaceAfter=3,
    )
    s_contact = ParagraphStyle(
        "Contact",
        fontName="Helvetica",
        fontSize=8.6,
        leading=11.5,
        textColor=MUTED,
        alignment=TA_CENTER,
        spaceAfter=5,
    )
    s_section = ParagraphStyle(
        "Section",
        fontName="Helvetica-Bold",
        fontSize=10,
        leading=12,
        textColor=NAVY,
        spaceBefore=6,
        spaceAfter=2,
    )
    s_body = ParagraphStyle(
        "Body",
        fontName="Helvetica",
        fontSize=9,
        leading=12,
        textColor=DARK,
        alignment=TA_JUSTIFY,
        spaceAfter=2,
    )
    s_skill = ParagraphStyle(
        "Skill",
        fontName="Helvetica",
        fontSize=8.9,
        leading=11.8,
        textColor=DARK,
        alignment=TA_LEFT,
        spaceAfter=1.5,
    )
    s_role = ParagraphStyle(
        "Role",
        fontName="Helvetica-Bold",
        fontSize=9.4,
        leading=12,
        textColor=DARK,
    )
    s_date = ParagraphStyle(
        "Date",
        fontName="Helvetica-Oblique",
        fontSize=8.8,
        leading=12,
        textColor=MUTED,
        alignment=TA_RIGHT,
    )
    s_org = ParagraphStyle(
        "Org",
        fontName="Helvetica-Oblique",
        fontSize=8.8,
        leading=11.2,
        textColor=MUTED,
        spaceAfter=1.5,
    )
    s_bullet = ParagraphStyle(
        "Bullet",
        fontName="Helvetica",
        fontSize=8.9,
        leading=11.6,
        textColor=DARK,
        leftIndent=10,
        firstLineIndent=-7,
        spaceAfter=1.2,
    )

    def section(title: str) -> list:
        return [
            Paragraph(title.upper(), s_section),
            HRFlowable(width="100%", thickness=0.8, color=NAVY, spaceBefore=0, spaceAfter=4),
        ]

    def header_row(left_text: str, right_text: str) -> Table:
        tbl = Table(
            [[Paragraph(left_text, s_role), Paragraph(right_text, s_date)]],
            colWidths=[page_w * 0.72, page_w * 0.28],
        )
        tbl.setStyle(
            TableStyle(
                [
                    ("LEFTPADDING", (0, 0), (-1, -1), 0),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                    ("TOPPADDING", (0, 0), (-1, -1), 2),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        return tbl

    story: list = []

    # Header
    story.append(Paragraph("MAXIME NAVELLIER", s_name))
    subtitle_text = (
        "ALTERNANCE DATA ANALYST / BUSINESS INTELLIGENCE — RENTRÉE SEPTEMBRE 2027 (MASTER 2 SIAD)"
        if is_alt
        else "STAGE DATA ANALYST / BUSINESS INTELLIGENCE — 3 MOIS (MAI À JUILLET 2027)"
    )
    story.append(Paragraph(subtitle_text, s_subtitle))
    story.append(
        Paragraph(
            "59600 Gognies-Chaussée (Mobile Lille, Valenciennes, Maubeuge & Remote) &nbsp;|&nbsp; "
            "07 89 36 54 17 &nbsp;|&nbsp; maximenavellier12@gmail.com<br/>"
            "Permis B1 &nbsp;|&nbsp; github.com/Maximenavellier &nbsp;|&nbsp; LinkedIn : Maxime Navellier",
            s_contact,
        )
    )
    story.append(HRFlowable(width="100%", thickness=0.6, color=RULE, spaceBefore=0, spaceAfter=2))

    # Profil
    story.extend(section("Profil"))
    profil_text = (
        "Étudiant en Master SIAD (Systèmes d'Information et Aide à la Décision) à l'Université de Lille, "
        "doté d'une solide maîtrise de SQL, Python et des outils de Business Intelligence (Power BI, Tableau). "
        "Expérimenté en développement d'outils analytiques, automatisation et traitement de données complexes, "
        "je recherche une alternance Data Analyst / BI de 12 mois à partir de septembre 2027 (Master 2) pour "
        "m'investir durablement sur vos projets de pilotage, modélisation de données et aide à la décision."
        if is_alt
        else "Étudiant en Master 1 SIAD (Systèmes d'Information et Aide à la Décision) à l'Université de Lille, "
        "doté d'une solide maîtrise de SQL, Python et des outils de Business Intelligence (Power BI, Tableau). "
        "Expérimenté en développement d'outils analytiques, automatisation et traitement de données complexes, "
        "je recherche un stage Data Analyst / BI de 3 mois (mai à juillet 2027) pour apporter rigueur, esprit de synthèse "
        "et opérationnalité rapide à une équipe data."
    )
    story.append(Paragraph(profil_text, s_body))

    # Compétences techniques
    story.extend(section("Compétences techniques"))
    skills = [
        ("<b>Langages & Bases de données :</b> SQL (Niveau avancé), Python (Pandas, Streamlit, traitement et analyse de données), JavaScript (Intermédiaire), C, Prolog."),
        ("<b>Data Visualisation & BI :</b> Power BI (tableaux de bord dynamiques, corrélations), Tableau, Excel (Intermédiaire), suivi de KPIs."),
        ("<b>Ingénierie, Automatisation & DevOps :</b> Liquibase (gestion de bases de données), GitLab CI/CD, Docker, Cypress (tests E2E), JSON, YAML, APIs REST."),
        ("<b>Méthodes analytiques :</b> Probabilités et statistiques appliquées, exploration de données, ajustement d'hyperparamètres."),
    ]
    for line in skills:
        story.append(Paragraph(line, s_skill))

    # Expérience professionnelle
    story.extend(section("Expérience professionnelle"))
    story.append(header_row("Stagiaire QA & Automatisation", "Avril 2026 – Juin 2026"))
    story.append(Paragraph("DRASI — Rectorat de Lille", s_org))
    for b in [
        "Développement de scripts JavaScript pour l'automatisation des tests de bout en bout avec Cypress (application ORAEEE).",
        "Rédaction de scripts SQL et fichiers YAML, et gestion de l'évolution des bases de données avec Liquibase.",
        "Manipulation de fichiers JSON et intégration dans les chaînes CI/CD (GitLab CI/CD et Docker).",
    ]:
        story.append(Paragraph(f"• &nbsp;{b}", s_bullet))

    # Projets Data & IA
    story.extend(section("Projets Data & Analytiques"))
    story.append(header_row("Création d'une application IA de veille presse (« CulturIA »)", "Oct. 2025 – Mars 2026"))
    story.append(Paragraph("Projet universitaire — INSA Hauts-de-France, Valenciennes", s_org))
    for b in [
        "Co-développement d'une application web Python (Streamlit) d'agrégation et d'analyse d'articles de presse.",
        "Appel et intégration de l'API GNews pour la collecte automatisée et la recherche contextuelle d'articles.",
        "Optimisation des performances du modèle par ajustement des hyperparamètres.",
    ]:
        story.append(Paragraph(f"• &nbsp;{b}", s_bullet))

    story.append(Spacer(1, 2.5))
    story.append(header_row("Analyse statistique de données planétaires de la NASA", "Nov. 2025 – Déc. 2025"))
    story.append(Paragraph("Projet personnel — Python & Power BI", s_org))
    for b in [
        "Développement d'algorithmes d'exploitation et d'interprétation de jeux de données spatiales issus de la NASA.",
        "Recherche statistique d'exoplanètes présentant des conditions de viabilité similaires à la Terre.",
        "Conception de nuages de points dynamiques et analyse visuelle des corrélations sous Power BI.",
    ]:
        story.append(Paragraph(f"• &nbsp;{b}", s_bullet))

    # Formation
    story.extend(section("Formation"))
    story.append(header_row("Master SIAD — Systèmes d'Information et Aide à la Décision", "Sept. 2026 – Présent"))
    story.append(Paragraph("Université de Lille, Villeneuve-d'Ascq", s_org))

    story.append(Spacer(1, 1.5))
    story.append(header_row("Licence 3 Informatique", "2023 – 2026"))
    story.append(Paragraph("INSA Hauts-de-France, Valenciennes", s_org))
    story.append(
        Paragraph(
            "• &nbsp;Enseignements clés : Bases de données (SQL), Algorithmique (C, Python, Prolog), Probabilités et statistiques appliquées.",
            s_bullet,
        )
    )

    story.append(Spacer(1, 1.5))
    story.append(header_row("Baccalauréat Général", "2023"))
    story.append(Paragraph("Lycée des Nerviens, Bavay — Spécialités SES et NSI, option Mathématiques complémentaires", s_org))

    # Certifications, Langues & Centres d'intérêt
    story.extend(section("Certification, Langues & Centres d'intérêt"))
    story.append(Paragraph("<b>Certification :</b> IBM — Statistics for Data Science with Python.", s_skill))
    story.append(Paragraph("<b>Langues :</b> Français (natif) &nbsp;|&nbsp; Anglais (technique et conversationnel).", s_skill))
    story.append(
        Paragraph(
            "<b>Centres d'intérêt :</b> Finances & Investissement, Astronomie, Photographie, Sport Automobile (WRC) & Simracing.",
            s_skill,
        )
    )

    doc.build(story)

    reader = PdfReader(str(output_path))
    print(f"Generated {output_path} -> {len(reader.pages)} page(s)")
    if len(reader.pages) != 1:
        raise RuntimeError(f"Expected strictly 1 page, got {len(reader.pages)}")


if __name__ == "__main__":
    build_cv(pathlib.Path("CV_Maxime_Navellier_Data_Analyst_ATS.pdf"), mode="stage")
    build_cv(pathlib.Path("CV_Maxime_Navellier_Data_Analyst_Alternance_ATS.pdf"), mode="alternance")
