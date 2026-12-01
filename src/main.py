from __future__ import annotations

import argparse
import json
import logging
import pathlib
import sys
from collections import Counter

from dotenv import load_dotenv

from src.connectors.adzuna import AdzunaConnector
from src.connectors.company_ats import CompanyATSConnector
from src.connectors.france_travail import FranceTravailConnector
from src.connectors.hellowork import HelloWorkConnector
from src.connectors.jooble import JoobleConnector
from src.connectors.wttj import WTTJConnector
from src.filters import filter_offer, load_criteria
from src.models import Offer
from src.notifier import send_gmail_alert
from src.ranker import load_companies, rank_and_sort
from src.storage.gsheets_sync import sync_offers_to_sheet
from src.storage.state import SeenStateStore

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
)
logger = logging.getLogger("stage-scanner")


def load_external_offers(path: str) -> list[Offer]:
    raw = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    return [Offer(**item) for item in raw]


def run_pipeline(
    dry_run: bool = False,
    no_email: bool = False,
    no_sheet: bool = False,
    import_json: str | None = None,
) -> list[Offer]:
    load_dotenv()
    criteria = load_criteria()
    companies = load_companies()

    raw_offers: list[Offer] = []
    if import_json:
        imported = load_external_offers(import_json)
        logger.info("Import JSON (%s) : %d offre(s) brute(s)", import_json, len(imported))
        raw_offers.extend(imported)
    else:
        connectors = [
            FranceTravailConnector(),
            AdzunaConnector(),
            JoobleConnector(),
            WTTJConnector(),
            HelloWorkConnector(),
            CompanyATSConnector(companies),
        ]
        for conn in connectors:
            try:
                found = conn.fetch()
                logger.info("Connecteur %-26s -> %d offre(s) brute(s)", conn.name, len(found))
                raw_offers.extend(found)
            except Exception as exc:
                logger.warning("Connecteur %s en erreur : %s", conn.name, exc)

    # Strict filtering
    accepted: list[Offer] = []
    reject_reasons: Counter[str] = Counter()
    for offer in raw_offers:
        ok, reason = filter_offer(offer, criteria)
        if ok:
            accepted.append(offer)
        else:
            reject_reasons[reason.split(":")[0]] += 1

    logger.info(
        "Filtrage strict terminé : %d retenue(s) / %d brute(s). Rejets: %s",
        len(accepted),
        len(raw_offers),
        dict(reject_reasons),
    )

    ranked = rank_and_sort(accepted, criteria, companies)
    store = SeenStateStore()
    new_offers = store.filter_new(ranked)
    logger.info("Déduplication : %d nouvelle(s) offre(s) à traiter.", len(new_offers))

    # Save snapshot for inspection
    out_dir = pathlib.Path("data")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "latest_new_offers.json").write_text(
        json.dumps([o.to_sheet_row() for o in new_offers], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    for o in new_offers:
        logger.info("[%s] %s — %s (%s | %s) -> %s", o.rank, o.company, o.title, o.zone_label, o.duration_text, o.url)

    if dry_run:
        logger.info("Mode --dry-run actif : aucune écriture Sheet/état ni envoi d'email.")
        return new_offers

    if new_offers:
        if not no_sheet:
            sync_offers_to_sheet(new_offers)
        if not no_email:
            send_gmail_alert(new_offers)
        store.mark_seen(new_offers)

    return new_offers


def main() -> int:
    parser = argparse.ArgumentParser(description="Scanner quotidien de stages Data Analyst (3 mois, Mai–Juillet 2027).")
    parser.add_argument("--dry-run", action="store_true", help="Affiche les offres sans modifier le Sheet ni envoyer d'email.")
    parser.add_argument("--no-email", action="store_true", help="Désactive l'envoi d'alerte Gmail.")
    parser.add_argument("--no-sheet", action="store_true", help="Désactive la synchronisation Google Sheets.")
    parser.add_argument("--import-json", type=str, default=None, help="Injecte un fichier JSON d'offres brutes dans le pipeline.")
    args = parser.parse_args()

    run_pipeline(
        dry_run=args.dry_run,
        no_email=args.no_email,
        no_sheet=args.no_sheet,
        import_json=args.import_json,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
