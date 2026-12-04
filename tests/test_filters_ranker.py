from __future__ import annotations

import re

from pypdf import PdfReader

from src.filters import filter_offer, load_criteria
from src.kit_generator import _safe_id_suffix, build_kit_folder_name, generate_kit_for_offer
from src.mail_tracker import classify_reply
from src.models import DEFAULT_SHEET_HEADERS, Offer, company_initial, index_to_col_letter, resolve_sheet_columns
from src.ranker import detect_company_summary, load_companies, rank_and_sort
from src.storage.gsheets_sync import sort_rows_by_priority
from src.storage.state import SeenStateStore


def test_strict_duration_accepts_3_months_and_may_july_2027():
    criteria = load_criteria()
    o1 = Offer(
        title="Stage Data Analyst (3 mois)",
        company="Decathlon",
        location="Villeneuve-d'Ascq",
        url="https://example.com/1",
        source="Test",
        description="Stage de 3 mois de mai à juillet 2027. Tickets restaurant et hybride.",
        contract_type="Stage",
    )
    ok, reason = filter_offer(o1, criteria)
    assert ok, reason
    assert o1.geo_tier == "priority"

    o2 = Offer(
        title="Stage Business Intelligence Power BI",
        company="Alstom",
        location="Valenciennes",
        url="https://example.com/2",
        source="Test",
        description="Stage dès mai 2027 à juillet 2027 sur le site de Petite-Forêt.",
        contract_type="Stage",
    )
    ok2, reason2 = filter_offer(o2, criteria)
    assert ok2, reason2
    assert o2.geo_tier == "priority"


def test_strict_duration_accepts_longer_paid_and_rejects_short_unpaid():
    criteria = load_criteria()
    o_six = Offer(
        title="Stage Data Analyst",
        company="Leroy Merlin",
        location="Lille",
        url="https://example.com/6m",
        source="Test",
        description="Stage de fin d'études de 6 mois à pourvoir dès que possible.",
        contract_type="Stage",
    )
    ok, _ = filter_offer(o_six, criteria)
    assert ok
    assert "à négocier 3 mois" in o_six.duration_text

    o_range = Offer(
        title="Stage Data Analyst",
        company="Leroy Merlin",
        location="Lille",
        url="https://example.com/3to6",
        source="Test",
        description="Stage de 3 à 6 mois.",
        contract_type="Stage",
    )
    ok_r, _ = filter_offer(o_range, criteria)
    assert ok_r
    assert "à négocier 3 mois" in o_range.duration_text

    o_short = Offer(
        title="Stage Data Analyst",
        company="PME Lille",
        location="Lille",
        url="https://example.com/2m",
        source="Test",
        description="Stage non rémunéré de 2 mois.",
        contract_type="Stage",
    )
    ok_s, _ = filter_offer(o_short, criteria)
    assert not ok_s

    o_missing = Offer(
        title="Stage Data Analyst",
        company="OVHcloud",
        location="Roubaix",
        url="https://example.com/nodur",
        source="Test",
        description="Rejoignez notre équipe BI pour analyser nos KPI.",
        contract_type="Stage",
    )
    ok_m, _ = filter_offer(o_missing, criteria)
    assert ok_m
    assert "⚠️" in o_missing.duration_text


def test_geography_tiers_and_remote():
    criteria = load_criteria()
    o_maubeuge = Offer(
        title="Stage Data Analyst",
        company="Renault",
        location="Maubeuge",
        url="https://example.com/m",
        source="Test",
        description="Stage 3 mois.",
        contract_type="Stage",
    )
    ok_m, _ = filter_offer(o_maubeuge, criteria)
    assert ok_m and o_maubeuge.geo_tier == "priority"

    o_arras = Offer(
        title="Stage Analytics Reporting",
        company="PME Arras",
        location="Arras",
        url="https://example.com/a",
        source="Test",
        description="Durée 12 semaines.",
        contract_type="Stage",
    )
    ok_a, _ = filter_offer(o_arras, criteria)
    assert ok_a and o_arras.geo_tier == "nearby"

    o_remote = Offer(
        title="Stage Data Analyst Full Remote",
        company="Doctolib",
        location="Paris / France",
        url="https://example.com/r",
        source="Test",
        description="Stage 3 mois en 100% télétravail.",
        contract_type="Stage",
    )
    ok_r, _ = filter_offer(o_remote, criteria)
    assert ok_r and o_remote.geo_tier == "remote"

    o_lyon = Offer(
        title="Stage Data Analyst",
        company="Boite Lyon",
        location="Lyon",
        url="https://example.com/lyon",
        source="Test",
        description="Stage 3 mois présentiel à Lyon.",
        contract_type="Stage",
    )
    ok_l, _ = filter_offer(o_lyon, criteria)
    assert not ok_l


def test_ranking_orders_best_to_least_advantageous():
    criteria = load_criteria()
    companies = load_companies()

    top_offer = Offer(
        title="Stage Data Analyst",
        company="Decathlon",
        location="Lille",
        url="https://example.com/top",
        source="Test",
        description="Stage 3 mois, tickets restaurant, hybride, gratification 1200€, remboursement transport 75%.",
        contract_type="Stage",
    )
    mid_offer = Offer(
        title="Stage BI Analyst",
        company="Vertbaudet",
        location="Douai",
        url="https://example.com/mid",
        source="Test",
        description="Stage 3 mois.",
        contract_type="Stage",
    )
    remote_small = Offer(
        title="Stage Data Analyst",
        company="Startup Inconnue",
        location="France",
        url="https://example.com/low",
        source="Test",
        description="Stage 3 mois full remote.",
        contract_type="Stage",
    )

    for o in (top_offer, mid_offer, remote_small):
        ok, reason = filter_offer(o, criteria)
        assert ok, reason

    ranked = rank_and_sort([remote_small, mid_offer, top_offer], criteria, companies)
    assert ranked[0].company == "Decathlon"
    assert ranked[0].rank == "S"
    assert ranked[-1].company == "Startup Inconnue"
    assert ranked[0].sort_weight > ranked[1].sort_weight > ranked[2].sort_weight


def test_paris_only_accepted_if_full_remote_or_1_to_2_days_onsite():
    criteria = load_criteria()
    o_paris_ok = Offer(
        title="Stage Data Analyst",
        company="Doctolib",
        location="Paris",
        url="https://example.com/p1",
        source="Test",
        description="Stage 3 mois avec 3 jours de télétravail par semaine (2 jours sur site).",
        contract_type="Stage",
    )
    ok1, _ = filter_offer(o_paris_ok, criteria)
    assert ok1 and o_paris_ok.geo_tier == "remote"

    o_paris_bad = Offer(
        title="Stage Data Analyst",
        company="Boite Paris",
        location="Paris",
        url="https://example.com/p2",
        source="Test",
        description="Stage 3 mois en présentiel à Paris (1 jour de télétravail).",
        contract_type="Stage",
    )
    ok2, _ = filter_offer(o_paris_bad, criteria)
    assert not ok2


def test_alternance_is_accepted_and_labeled():
    criteria = load_criteria()
    o_alt = Offer(
        title="Alternance Data Analyst H/F",
        company="Decathlon",
        location="Villeneuve-d'Ascq",
        url="https://example.com/alt",
        source="Test",
        description="Contrat d'apprentissage 12 mois à partir de septembre 2027.",
        contract_type="Alternance",
    )
    ok, reason = filter_offer(o_alt, criteria)
    assert ok, reason
    assert o_alt.duration_text.startswith("Alternance")
    assert o_alt.geo_tier == "priority"


def test_title_only_rejects_quality_engineer_and_excluded_schools():
    criteria = load_criteria()
    o_qual = Offer(
        title="Stage - Ingénieur Process Qualité H/F",
        company="HEINEKEN France",
        location="Mons-en-Baroeul",
        url="https://example.com/q",
        source="Test",
        description="Stage 6 mois avec utilisation de Power BI pour le reporting qualité.",
        contract_type="Stage",
    )
    ok_q, reason_q = filter_offer(o_qual, criteria)
    assert not ok_q and reason_q == "irrelevant_role"

    o_cfa = Offer(
        title="Alternance - Data Analyst H/F",
        company="Studi CFA",
        location="Lille",
        url="https://example.com/cfa",
        source="Test",
        description="Alternance 12 mois.",
        contract_type="Alternance",
    )
    ok_c, reason_c = filter_offer(o_cfa, criteria)
    assert not ok_c and reason_c.startswith("excluded_company:")


def test_english_duration_in_title_and_company_tiers():
    criteria = load_criteria()
    companies = load_companies()

    o_en = Offer(
        title="Data Analyst Internship (M/F) - 6 Months",
        company="Lesaffre",
        location="Marcq-en-Baroeul",
        url="https://example.com/en6m",
        source="WTTJ",
        description="Join our data team.",
        contract_type="Stage",
    )
    ok, _ = filter_offer(o_en, criteria)
    assert ok
    assert "6 months" in o_en.duration_text.lower()
    assert "à négocier 3 mois" in o_en.duration_text

    o_casto = Offer(
        title="STAGE - Data Analyst Retail & E-commerce (F/H)",
        company="Castorama France",
        location="Templemars",
        url="https://wttj.com/casto",
        source="WTTJ",
        description="Stage 6 mois.",
        contract_type="Stage",
    )
    o_casto_hw = Offer(
        title="Stage - Data Analyst Retail & E-commerce H/F",
        company="Castorama",
        location="Templemars (59175)",
        url="https://hw.com/casto",
        source="HelloWork",
        description="Stage 6 mois.",
        contract_type="Stage",
    )
    assert o_casto.dedup_id == o_casto_hw.dedup_id
    filter_offer(o_casto, criteria)
    ranked = rank_and_sort([o_casto], criteria, companies)
    assert ranked[0].notoriety_label == "Grand groupe / Top Data"
    assert ranked[0].rank == "S"


def test_excludes_non_data_analyst_roles_and_but_level():
    criteria = load_criteria()
    rejected_titles = [
        ("Stage Data Scientist - Computer Vision & Retail F - M - D H/F", "Stage"),
        ("Stage Data Scientist - ai Engineer - Genai & Retail F - M - D H/F", "Stage"),
        ("Stage Data Engineer (H/F)", "Stage"),
        ("STAGE - Chargé de Customer Success & Adoption de Plateforme Data (F/H)", "Stage"),
        ("STAGE - Data Modeler Junior F/H - LILLE", "Stage"),
        ("ALTERNANCE (1 an) - Contrôle de Gestion Data", "Alternance"),
        ("Alternance : Alternance Data Analyst (H/F) - BUT Science des Données", "Alternance"),
    ]
    for title, ctype in rejected_titles:
        o = Offer(
            title=title,
            company="Test Corp",
            location="Lille",
            url="https://example.com/x",
            source="Test",
            description="Stage 3 mois ou alternance 12 mois.",
            contract_type=ctype,
        )
        ok, reason = filter_offer(o, criteria)
        assert not ok, f"Expected rejection for '{title}', got ok ({reason})"

    for title in ("Stage Data - 2027", "Stage 2027 Data Analyst Ressources Humaines H/F"):
        o = Offer(
            title=title,
            company="Exotec",
            location="Lille",
            url="https://example.com/ok",
            source="Test",
            description="Stage 3 mois : analyse de données, SQL et Python.",
            contract_type="Stage",
        )
        ok, reason = filter_offer(o, criteria)
        assert ok, f"Expected acceptance for '{title}', got {reason}"


def test_data_quality_and_data_centered_business_analyst():
    criteria = load_criteria()

    o_dq = Offer(
        title="Stage Data Quality Analyst H/F",
        company="Oney",
        location="Croix",
        url="https://example.com/dq",
        source="Test",
        description="Stage 3 mois qualité de la donnée.",
        contract_type="Stage",
    )
    ok_dq, reason_dq = filter_offer(o_dq, criteria)
    assert ok_dq, reason_dq

    o_qd_alt = Offer(
        title="Alternance Chargé Qualité de la Donnée H/F",
        company="Decathlon",
        location="Lille",
        url="https://example.com/qd",
        source="Test",
        description="Alternance 12 mois.",
        contract_type="Alternance",
    )
    ok_qd, reason_qd = filter_offer(o_qd_alt, criteria)
    assert ok_qd, reason_qd

    o_ba_data = Offer(
        title="Stage Business Analyst H/F",
        company="Leroy Merlin",
        location="Lille",
        url="https://example.com/ba_data",
        source="Test",
        description="Stage 3 mois : SQL, Power BI et tableaux de bord KPI.",
        contract_type="Stage",
    )
    ok_bad, reason_bad = filter_offer(o_ba_data, criteria)
    assert ok_bad, reason_bad

    o_ba_amoa = Offer(
        title="Stage Business Analyst - Défense & Sécurité",
        company="Sopra Steria SAS",
        location="Lille",
        url="https://example.com/ba_amoa",
        source="Test",
        description="Stage 3 mois chez Sopra Steria SAS : cahier des charges, user stories, recette, Scrum.",
        contract_type="Stage",
    )
    ok_amoa, reason_amoa = filter_offer(o_ba_amoa, criteria)
    assert not ok_amoa and reason_amoa == "hybrid_role_not_data_centered"

    o_risk_non_data = Offer(
        title="Stage Analyste Risque Conformité H/F",
        company="Banque X",
        location="Lille",
        url="https://example.com/risk_no",
        source="Test",
        description="Stage 3 mois conformité réglementaire, contrôle permanent et rédaction de procédures.",
        contract_type="Stage",
    )
    ok_rno, reason_rno = filter_offer(o_risk_non_data, criteria)
    assert not ok_rno and reason_rno == "hybrid_role_not_data_centered"

    o_risk_data = Offer(
        title="Stage Analyste Risques Transverses F/H",
        company="Oney",
        location="Croix",
        url="https://example.com/risk_ok",
        source="Test",
        description="Stage 4 à 6 mois : PowerBI, SQL, Python, qualité des données sources et KPI.",
        contract_type="Stage",
    )
    ok_rok, reason_rok = filter_offer(o_risk_data, criteria)
    assert ok_rok, reason_rok

    o_ba_sap = Offer(
        title="Stage Business Analyst SAP / ERP",
        company="OVHcloud",
        location="Croix",
        url="https://example.com/ba_sap",
        source="Test",
        description="Stage 3 mois avec SQL.",
        contract_type="Stage",
    )
    ok_sap, reason_sap = filter_offer(o_ba_sap, criteria)
    assert not ok_sap and reason_sap == "excluded_title:sap"

    o_tech = Offer(
        title="Stage Technicien Qualité Laboratoire H/F",
        company="L'Oréal",
        location="Lille",
        url="https://example.com/tech",
        source="Test",
        description="Stage 3 mois qualité.",
        contract_type="Stage",
    )
    ok_tech, reason_tech = filter_offer(o_tech, criteria)
    assert not ok_tech and reason_tech in ("excluded_title:technicien", "irrelevant_role")


def test_new_filter_rules_ia_bac_description_dates_and_mel():
    criteria = load_criteria()

    # 1. Word-boundary IA / AI exclusions must not block SIAD or Lille
    for bad_title in ("Stage Data & IA", "Stage AI Analyst", "Stage Intelligence Artificielle Data", "Stage Ingénieur Data"):
        o = Offer(title=bad_title, company="Acme", location="Lille", url="https://e.com/1", source="Test", description="Stage 3 mois SQL.")
        ok, _ = filter_offer(o, criteria)
        assert not ok, f"Expected rejection for {bad_title}"

    o_siad = Offer(
        title="Stagiaire Data Analyst (Master SIAD)",
        company="Acme",
        location="Lille",
        url="https://e.com/siad",
        source="Test",
        description="Stage 3 mois SQL Power BI.",
    )
    ok_siad, reason_siad = filter_offer(o_siad, criteria)
    assert ok_siad, reason_siad

    # 2. bac+3 rejected alone, accepted if paired with bac+4/bac+5/master
    o_b3 = Offer(title="Stage Data Analyst Bac+3", company="Acme", location="Lille", url="https://e.com/b3", source="Test", description="Stage 3 mois.")
    ok_b3, _ = filter_offer(o_b3, criteria)
    assert not ok_b3

    for ok_title in ("Stage Data Analyst Bac+3/Bac+5", "Stage Data Analyst Bac+3 à Master"):
        o = Offer(title=ok_title, company="Acme", location="Lille", url="https://e.com/b35", source="Test", description="Stage 3 mois.")
        ok, reason = filter_offer(o, criteria)
        assert ok, f"Expected acceptance for '{ok_title}', got {reason}"

    # 3. Heavy AI / DE description rejection (>= 2 keywords, with word boundaries so 'rag' doesn't match 'courage')
    o_heavy = Offer(
        title="Stage Data Analyst H/F",
        company="Acme",
        location="Lille",
        url="https://e.com/heavy",
        source="Test",
        description="Stage 3 mois : entraînement PyTorch, orchestration Kubernetes et LLM.",
    )
    ok_h, reason_h = filter_offer(o_heavy, criteria)
    assert not ok_h and reason_h == "heavy_ai_or_de_description"

    o_french_rag = Offer(
        title="Stage Data Analyst H/F",
        company="Acme",
        location="Lille",
        url="https://e.com/fr",
        source="Test",
        description="Stage 3 mois : avec courage, storage SQL, Spark et paragraphe de synthèse Power BI.",
    )
    ok_fr, reason_fr = filter_offer(o_french_rag, criteria)
    assert ok_fr, reason_fr

    # 4. Moved generic titles & 'tableau' vs 'Tableau Software'/'Tableau Desktop'
    o_tab_fr = Offer(
        title="Stage Data - 2027",
        company="Acme",
        location="Lille",
        url="https://e.com/tab_fr",
        source="Test",
        description="Stage 3 mois : dresser un tableau comparatif des projets.",
    )
    ok_tf, reason_tf = filter_offer(o_tab_fr, criteria)
    assert not ok_tf and reason_tf == "hybrid_role_not_data_centered"

    for ctx in ("Tableau Software et KPI", "Tableau Desktop"):
        o_tab_bi = Offer(title="Stage Data - 2027", company="Acme", location="Lille", url="https://e.com/tab_bi", source="Test", description=f"Stage 3 mois : {ctx}.")
        ok_tb, reason_tb = filter_offer(o_tab_bi, criteria)
        assert ok_tb, reason_tb

    # 5. New include_keywords & conditional titles
    for direct_title in ("Stage Master Data / MDM H/F", "Stage Pilote de la performance H/F"):
        o = Offer(title=direct_title, company="Acme", location="Lille", url="https://e.com/new", source="Test", description="Stage 3 mois.")
        ok, reason = filter_offer(o, criteria)
        assert ok, reason

    o_etude_no = Offer(title="Stage Chargé d'études H/F", company="Acme", location="Lille", url="https://e.com/et0", source="Test", description="Stage 3 mois terrain qualitatif.")
    assert not filter_offer(o_etude_no, criteria)[0]
    o_etude_ok = Offer(title="Stage Chargé d'études H/F", company="Acme", location="Lille", url="https://e.com/et1", source="Test", description="Stage 3 mois SQL et Power BI.")
    assert filter_offer(o_etude_ok, criteria)[0]

    # 6. Excluded schools
    for school in ("Epitech", "Doranco", "ISEFAC"):
        o = Offer(title="Alternance Data Analyst H/F", company=school, location="Lille", url="https://e.com/sch", source="Test", description="Alternance 12 mois.")
        ok, reason = filter_offer(o, criteria)
        assert not ok and reason.startswith("excluded_company:")

    # 7. Early 2027 start dates rejected for stages only
    for early in ("janvier 2027", "février 2027", "mars 2027"):
        o = Offer(title="Stage Data Analyst H/F", company="Acme", location="Lille", url="https://e.com/early", source="Test", description=f"Stage 3 mois dès {early}.")
        ok, reason = filter_offer(o, criteria)
        assert not ok and reason.startswith("rejected_duration:")

    o_alt_early = Offer(title="Alternance Data Analyst H/F", company="Acme", location="Lille", url="https://e.com/alte", source="Test", description="Alternance 12 mois démarrage janvier 2027.")
    assert filter_offer(o_alt_early, criteria)[0]

    # 8. Priority MEL communes
    for loc in ("Ronchin", "Bondues", "MEL", "Métropole Lilloise"):
        o = Offer(title="Stage Data Analyst H/F", company="Acme", location=loc, url="https://e.com/mel", source="Test", description="Stage 3 mois.")
        ok, reason = filter_offer(o, criteria)
        assert ok and o.geo_tier == "priority", f"Failed for {loc}: {reason}"


def test_mail_reply_classification_and_kit_generation(tmp_path):
    assert classify_reply("Suite à votre candidature", "Nous souhaitons vous proposer un entretien visio.") == "Entretien"
    assert classify_reply("Votre candidature Data Analyst", "Nous sommes au regret de ne pas retenir votre dossier.") == "Refus"
    assert classify_reply("Accusé de réception", "Nous avons bien reçu votre candidature.") == "AR"
    assert classify_reply("Newsletter", "Découvrez nos nouveautés du mois.") is None

    folder = generate_kit_for_offer(
        company="Oney",
        title="Stage Data Analyst F/H",
        location="Croix",
        duration_text="Stage — ⚠️ 6 mois (à négocier 3 mois)",
        dedup_id="abcdef1234567890",
        is_alternance=False,
        base_dir=tmp_path,
    )
    cv_file = folder / "CV_Maxime_Navellier_oney.pdf"
    lm_file = folder / "LM_Maxime_Navellier_oney.pdf"
    msg_file = folder / "message_court.txt"
    assert cv_file.exists()
    assert lm_file.exists()
    assert msg_file.exists()

    cv_reader = PdfReader(str(cv_file))
    lm_reader = PdfReader(str(lm_file))
    assert len(cv_reader.pages) == 1
    assert len(lm_reader.pages) == 1

    cv_text = " ".join((cv_reader.pages[0].extract_text() or "").split())
    for expected in ("SAS", "AMBIANCE SIAD", "mariage", "Master SIAD", "CulturIA", "Power BI", "Permis B", "12 fichiers", "5 203", "96 départements", "coupe transversale", "données géographiques"):
        assert expected in cv_text
    for removed in ("NASA", "PROC AUTOREG", "Durbin-Watson", "Tableau", "Permis B1", "Débutant", "Intermédiaire", "Niveau avancé"):
        assert removed not in cv_text

    lm_text = " ".join((lm_reader.pages[0].extract_text() or "").split())
    assert "SAS" in lm_text
    assert "économétrique" in lm_text
    assert "NASA" not in lm_text
    assert "Tableau" not in lm_text

    msg_text = msg_file.read_text(encoding="utf-8")
    assert "SAS" in msg_text
    assert "économétrique" in msg_text
    assert "NASA" not in msg_text
    assert "Tableau" not in msg_text

    # Ensure '&' in company names renders safely without XML issues
    amp_folder = generate_kit_for_offer(
        company="Crédit Agricole Personal Finance & Mobility",
        title="Stage 2027 Data Analyst Ressources Humaines H/F",
        location="Roubaix, Lille",
        duration_text="Stage — ⚠️ 6 mois (à négocier 3 mois)",
        dedup_id="a5ba016c3a5be80f",
        is_alternance=False,
        base_dir=tmp_path,
    )
    assert len(PdfReader(str(amp_folder / "CV_Maxime_Navellier_credit_agricole_personal_finance_mobilit.pdf")).pages) == 1
    assert len(PdfReader(str(amp_folder / "LM_Maxime_Navellier_credit_agricole_personal_finance_mobilit.pdf")).pages) == 1


def test_priority_sorting_orders_status_rank_and_date():
    def mk(rank: str, status: str, company: str, dt: str) -> list[str]:
        row = [""] * 17
        row[0], row[1], row[2], row[12] = rank, status, company, dt
        return row

    rows = [
        mk("S", "Refus", "OldRefus", "2026-12-02"),
        mk("B", "À voir", "VoirB", "2026-12-02"),
        mk("S", "Postulé", "PostuleS", "2026-12-02"),
        mk("A", "À postuler", "ReadyA", "2026-12-01"),
        mk("S", "À voir", "VoirS_Old", "2026-12-01"),
        mk("S", "À voir", "VoirS_New", "2026-12-02"),
        mk("A", "Entretien", "EntretienA", "2026-12-02"),
    ]
    ordered = [r[2] for r in sort_rows_by_priority(rows)]
    assert ordered == [
        "ReadyA",
        "VoirS_New",
        "VoirS_Old",
        "VoirB",
        "EntretienA",
        "PostuleS",
        "OldRefus",
    ]


def test_deduplication_across_sources(tmp_path):
    store = SeenStateStore(tmp_path / "seen.json")
    o1 = Offer(
        title="Stage Data Analyst F/H",
        company="Oney",
        location="Croix, France",
        url="https://wttj.com/1",
        source="WTTJ",
    )
    o2 = Offer(
        title="Stage Data Analyst (H/F) ",
        company="ONEY",
        location="Croix (59170)",
        url="https://hellowork.com/2",
        source="HelloWork",
    )
    assert o1.dedup_id == o2.dedup_id
    new = store.filter_new([o1, o2])
    assert len(new) == 1
    store.mark_seen(new)
    assert store.filter_new([o2]) == []


def test_dynamic_sheet_column_mapping_without_justification_and_safe_kit_suffix(tmp_path):
    stages_headers = [h for h in DEFAULT_SHEET_HEADERS if h != "Justification classement"]
    assert len(stages_headers) == 18

    col_map = resolve_sheet_columns(stages_headers)
    assert "justification" not in col_map
    assert "benefits" not in col_map
    assert col_map["company_summary"] == 3
    assert col_map["work_mode"] == 7
    assert col_map["notes"] == 14
    assert col_map["dedup_id"] == 15
    assert col_map["send_mode"] == 16
    assert col_map["kit_folder"] == 17
    assert [index_to_col_letter(i) for i in (14, 15, 16, 17, 18)] == ["O", "P", "Q", "R", "S"]

    offer = Offer(
        title="Stage Data Analyst",
        company="Lesaffre",
        location="Marcq-en-Baroeul",
        url="https://example.com/lesaffre",
        source="WTTJ",
        company_summary="Leader mondial levures et fermentation",
        justification="Top entreprise",
    )
    row_19 = offer.to_sheet_row()
    row_18 = offer.to_sheet_row(stages_headers)
    assert len(row_19) == 19
    assert len(row_18) == 18
    assert row_19[3] == "Leader mondial levures et fermentation"
    assert row_19[9] == "Top entreprise"
    assert row_19[16] == offer.dedup_id
    assert row_18[3] == "Leader mondial levures et fermentation"
    assert row_18[9] == "WTTJ"
    assert row_18[15] == offer.dedup_id
    assert row_18[16] == "À remplir soi-même"
    assert row_18[17] == ""

    def mk18(rank: str, status: str, company: str, dt: str) -> list[str]:
        row = [""] * 18
        row[col_map["rank"]] = rank
        row[col_map["status"]] = status
        row[col_map["company"]] = company
        row[col_map["discovered_at"]] = dt
        return row

    rows_18 = [
        mk18("S", "À voir", "OldCo", "2026-12-01"),
        mk18("S", "À voir", "NewCo", "2026-12-03"),
        mk18("A", "À postuler", "ReadyCo", "2026-12-01"),
    ]
    sorted_18 = sort_rows_by_priority(rows_18, col_map=col_map)
    assert [r[col_map["company"]] for r in sorted_18] == ["ReadyCo", "NewCo", "OldCo"]

    assert _safe_id_suffix("5e1dc6cd5736e297", "Data Analyst Internship") == "5e1d"
    assert _safe_id_suffix("O01", "Stage Data Analyst") == "O01"
    assert _safe_id_suffix("d02", "Stage Data Analyst") == "D02"
    bad_suffix = _safe_id_suffix("À remplir soi-même", "Stage Data Analyst")
    assert re.fullmatch(r"[0-9a-f]{4}", bad_suffix)
    assert "À" not in bad_suffix

    assert (
        build_kit_folder_name("Oney", "Stage Data Analyst F/H", "O01")
        == "Oney - Data Analyst (O01)"
    )
    assert (
        build_kit_folder_name("Oney", "Stage Analyste risques transverses F/H", "O03")
        == "Oney - Analyste risques transverses (O03)"
    )
    assert (
        build_kit_folder_name("Oney", "Stage Data Analyst F/H", "38af145d61fa9b3d")
        == "Oney - Data Analyst (38af)"
    )
    assert (
        build_kit_folder_name("Oney", "Stage Analyste risques transverses F/H", "417e7529d6e605b2")
        == "Oney - Analyste risques transverses (417e)"
    )
    assert (
        build_kit_folder_name("Lesaffre", "Data Analyst Internship (M/F) - 6 Months", "5e1dc6cd5736e297")
        == "Lesaffre - Data Analyst (5e1d)"
    )
    assert (
        build_kit_folder_name("Exotec", "Stage Data - 2027", "13939fa8e6134627")
        == "Exotec - Data 2027 (1393)"
    )
    assert (
        build_kit_folder_name(
            "Crédit Agricole Personal Finance & Mobility",
            "Stage 2027 Data Analyst Ressources Humaines H/F",
            "a5ba016c3a5be80f",
        )
        == "Credit Agricole - Data Analyst Ressources Humaines (a5ba)"
    )
    assert (
        build_kit_folder_name("OVHcloud", "ALTERNANCE (1 an) - Contrôle de Gestion Data", "0426f0d7e71b6659", is_alternance=True)
        == "OVHcloud - Alt Controle de Gestion Data (0426)"
    )

    bad_folder = generate_kit_for_offer(
        company="Lesaffre",
        title="Stage Data Analyst",
        location="Marcq-en-Baroeul",
        duration_text="Stage 3 mois",
        dedup_id="À remplir soi-même",
        base_dir=tmp_path,
    )
    assert bad_folder.name == f"Lesaffre - Data Analyst ({bad_suffix})"
    assert "À rempli" not in bad_folder.name
    assert len(PdfReader(str(bad_folder / "CV_Maxime_Navellier_lesaffre.pdf")).pages) == 1
    assert len(PdfReader(str(bad_folder / "LM_Maxime_Navellier_lesaffre.pdf")).pages) == 1
    assert (bad_folder / "message_court.txt").exists()

    good_folder = generate_kit_for_offer(
        company="Lesaffre",
        title="Data Analyst Internship (M/F) - 6 Months",
        location="Marcq-en-Baroeul",
        duration_text="Stage 6 mois",
        dedup_id="5e1dc6cd5736e297",
        base_dir=tmp_path,
    )
    assert good_folder.name == "Lesaffre - Data Analyst (5e1d)"
    assert len(PdfReader(str(good_folder / "CV_Maxime_Navellier_lesaffre.pdf")).pages) == 1
    assert len(PdfReader(str(good_folder / "LM_Maxime_Navellier_lesaffre.pdf")).pages) == 1
    assert (good_folder / "message_court.txt").exists()


def test_sequential_short_ids_per_company_initial(tmp_path):
    assert company_initial("Décathlon") == "D"
    assert company_initial("Crédit Agricole Personal Finance") == "C"
    assert company_initial("Oney") == "O"

    state_file = tmp_path / "seen.json"
    store = SeenStateStore(state_file)
    batch1 = [
        Offer(title="Stage Data Analyst", company="Décathlon", location="Lille", url="https://e.com/d1", source="WTTJ"),
        Offer(title="Stage BI Analyst", company="Deloitte", location="Lille", url="https://e.com/d2", source="WTTJ"),
        Offer(title="Stage Data", company="Décathlon", location="Croix", url="https://e.com/d3", source="WTTJ"),
        Offer(title="Stage Data RH", company="Crédit Agricole", location="Roubaix", url="https://e.com/c1", source="Adzuna"),
        Offer(title="Stage Data Analyst", company="Oney", location="Croix", url="https://e.com/o1", source="WTTJ"),
        Offer(title="Stagiaire Data", company="Oneytrust", location="Croix", url="https://e.com/o2", source="WTTJ"),
        Offer(title="Stage Risques", company="Oney", location="Croix", url="https://e.com/o3", source="WTTJ"),
    ]
    new1 = store.filter_new(batch1)
    store.assign_short_ids(new1)
    assert [o.short_id for o in new1] == ["D01", "D02", "D03", "C01", "O01", "O02", "O03"]

    stages_headers = [h for h in DEFAULT_SHEET_HEADERS if h != "Justification classement"]
    row_18 = new1[0].to_sheet_row(stages_headers)
    assert row_18[15] == "D01"

    store.mark_seen(new1)

    store2 = SeenStateStore(state_file)
    assert store2.filter_new([batch1[0]]) == []

    o_d4 = Offer(title="Stage Analytics", company="Deloitte", location="Paris", url="https://e.com/d4", source="WTTJ")
    new2 = store2.filter_new([o_d4])
    store2.assign_short_ids(new2)
    assert new2[0].short_id == "D04"
    store2.mark_seen(new2)

    o_d6 = Offer(title="Stage Data Ops", company="Deloitte", location="Lille", url="https://e.com/d6", source="WTTJ")
    new3 = store2.filter_new([o_d6])
    store2.assign_short_ids(new3, extra_used_ids={"D05"})
    assert new3[0].short_id == "D06"


def test_company_summary_detection():
    companies = load_companies()
    cases = [
        ("Oney", "", "Banque digitale, paiement et crédit"),
        ("Oneytrust", "", "Anti-fraude et identité numérique"),
        ("Crédit Agricole Personal Finance & Mobility", "", "Crédit conso et financement mobilité"),
        ("Exotec", "", "Robots logistiques autonomes pour entrepôts"),
        ("Lesaffre", "", "Leader mondial levures et fermentation"),
        ("Doctolib", "", "Rendez-vous médicaux en ligne"),
        ("Boutique Nord SARL", "Notre marketplace et boutique en ligne vend des articles maison.", "Commerce en ligne et marketplace"),
    ]
    for company, desc, expected in cases:
        o = Offer(title="Stage Data Analyst", company=company, location="Lille", url="https://e.com", source="Test", description=desc)
        assert detect_company_summary(o, companies) == expected
