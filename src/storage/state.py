from __future__ import annotations

import json
import pathlib
from typing import Any

from src.models import Offer


class SeenStateStore:
    def __init__(self, path: str | pathlib.Path = "data/seen_offers.json") -> None:
        self.path = pathlib.Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._seen: dict[str, dict[str, Any]] = self._load()

    def _load(self) -> dict[str, dict[str, Any]]:
        if not self.path.exists():
            return {}
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def is_seen(self, dedup_id: str) -> bool:
        return dedup_id in self._seen

    def filter_new(self, offers: list[Offer]) -> list[Offer]:
        new_offers: list[Offer] = []
        batch_ids: set[str] = set()
        for offer in offers:
            did = offer.dedup_id
            if did in self._seen or did in batch_ids:
                continue
            batch_ids.add(did)
            new_offers.append(offer)
        return new_offers

    def mark_seen(self, offers: list[Offer]) -> None:
        for offer in offers:
            self._seen[offer.dedup_id] = {
                "company": offer.company,
                "title": offer.title,
                "location": offer.zone_label or offer.location,
                "url": offer.url,
                "rank": offer.rank,
                "discovered_at": offer.discovered_at,
            }
        self.path.write_text(json.dumps(self._seen, ensure_ascii=False, indent=2), encoding="utf-8")
