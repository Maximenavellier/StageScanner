from __future__ import annotations

from src.filters import filter_offer, load_criteria
from src.kit_generator import generate_kit_for_offer
from src.mail_tracker import classify_reply
from src.models import Offer
from src.ranker import load_companies, rank_and_sort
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
        title="STAGE - Chargé de Customer Success & Adoption de Plateforme Data (F/H)",
        company="Castorama France",
        location="Templemars",
        url="https://wttj.com/casto",
        source="WTTJ",
        description="Stage 6 mois.",
        contract_type="Stage",
    )
    o_casto_hw = Offer(
        title="Stage - Chargé de Customer Success & Adoption de Plateforme Data H/F",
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
    assert (folder / "CV_Maxime_Navellier_oney.pdf").exists()
    assert (folder / "LM_Maxime_Navellier_oney.pdf").exists()
    assert (folder / "message_court.txt").exists()


def test_priority_sorting_orders_status_rank_and_date():
    def mk(rank: str, status: str, company: str, dt: str) -> list[str]:
        row = [""] * 19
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
