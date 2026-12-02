from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date


def normalize_text(value: str) -> str:
    """Lowercase, strip accents, collapse whitespace."""
    if not value:
        return ""
    nfkd = unicodedata.normalize("NFKD", value.lower())
    without_accents = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", without_accents).strip()


@dataclass
class Offer:
    title: str
    company: str
    location: str
    url: str
    source: str
    description: str = ""
    contract_type: str = ""
    duration_text: str = ""
    work_mode: str = "Non précisé"
    discovered_at: str = field(default_factory=lambda: date.today().isoformat())

    # Populated by filter & ranker
    geo_tier: str = ""
    zone_label: str = ""
    notoriety_label: str = "PME / Autre"
    benefits: list[str] = field(default_factory=list)
    rank: str = "C"
    sort_weight: int = 0
    justification: str = ""

    @property
    def dedup_id(self) -> str:
        """Stable hash based on normalized company + title + city to deduplicate across sources."""
        norm_company = normalize_text(self.company)
        # Strip common legal/geo suffixes (e.g. "Castorama France" -> "Castorama")
        norm_company = re.sub(
            r"\b(?:france|group|groupe|services|sa|sas|technology|technologies)\b",
            " ",
            norm_company,
        )

        norm_title = normalize_text(self.title)
        # Strip leading contract prefixes ("stage - ", "stage : ", "alternance - ", etc.)
        norm_title = re.sub(r"^\s*(?:stage|alternance|apprentissage|internship)\s*(?:[-:–|]\s*|\s+)", "", norm_title)
        # Remove gender markers like H/F, F/H, (H/F), (F/H), M/F, (F/H/X)
        norm_title = re.sub(r"\(\s*(?:h\s*/\s*f|f\s*/\s*h|m\s*/\s*f|f\s*/\s*h\s*/\s*x)\s*\)", " ", norm_title)
        norm_title = re.sub(r"\b(?:h\s*/\s*f|f\s*/\s*h|m\s*/\s*f|f\s*/\s*h\s*/\s*x)\b", " ", norm_title)

        norm_loc = normalize_text(self.location.split(",")[0])
        # Remove postal codes in parentheses e.g. "Croix (59170)" -> "Croix"
        norm_loc = re.sub(r"\(\s*\d{5}\s*\)", " ", norm_loc)

        clean_company = re.sub(r"[^a-z0-9]", "", norm_company)
        clean_title = re.sub(r"[^a-z0-9]", "", norm_title)
        clean_loc = re.sub(r"[^a-z0-9]", "", norm_loc)
        raw = f"{clean_company}|{clean_title}|{clean_loc}"
        return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]

    def to_sheet_row(self) -> list[str]:
        return [
            self.rank,
            "À voir",
            self.company.strip(),
            self.notoriety_label,
            self.title.strip(),
            self.zone_label or self.location.strip(),
            self.work_mode,
            self.duration_text or "3 mois / Mai–Juillet 2027",
            ", ".join(self.benefits) if self.benefits else "Non précisé",
            self.justification,
            self.source,
            self.url.strip(),
            self.discovered_at,
            "",
            "",
            "",
            self.dedup_id,
            "À remplir soi-même",
            "",
        ]
