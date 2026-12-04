from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date


DEFAULT_SHEET_HEADERS: list[str] = [
    "Rang",
    "Statut",
    "Entreprise",
    "Activité",
    "Notoriété",
    "Intitulé",
    "Ville / Zone",
    "Mode",
    "Durée / Période",
    "Justification classement",
    "Source",
    "Lien offre",
    "Date découverte",
    "Date candidature",
    "Date relance",
    "Notes / Contact",
    "ID_Dédup",
]

SHEET_HEADER_ALIASES: dict[str, tuple[str, ...]] = {
    "rank": ("rang",),
    "status": ("statut",),
    "company": ("entreprise",),
    "company_summary": ("activite", "activite entreprise", "resume entreprise", "secteur"),
    "notoriety": ("notoriete",),
    "title": ("intitule",),
    "location": ("ville / zone", "ville/zone", "lieu"),
    "work_mode": ("mode",),
    "duration": ("duree / periode", "duree/periode"),
    "benefits": ("avantages detectes",),
    "justification": ("justification classement", "justification"),
    "source": ("source",),
    "url": ("lien offre", "lien"),
    "discovered_at": ("date decouverte",),
    "applied_at": ("date candidature",),
    "followup_at": ("date relance",),
    "notes": ("notes / contact", "notes/contact", "notes"),
    "dedup_id": ("id_dedup", "id dedup"),
    "send_mode": ("mode envoi",),
    "kit_folder": ("dossier cv/lm", "dossier cv / lm"),
}


def normalize_text(value: str) -> str:
    """Lowercase, strip accents, collapse whitespace."""
    if not value:
        return ""
    nfkd = unicodedata.normalize("NFKD", value.lower())
    without_accents = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", without_accents).strip()


def index_to_col_letter(idx: int) -> str:
    """Convert a 0-based column index into an A1 column letter (0 -> 'A')."""
    if idx < 0:
        raise ValueError(f"Column index must be non-negative, got {idx}")
    result = ""
    n = idx + 1
    while n > 0:
        n, rem = divmod(n - 1, 26)
        result = chr(65 + rem) + result
    return result


def _match_header_key(header: str) -> str | None:
    norm_h = normalize_text(header)
    if not norm_h:
        return None
    for key, aliases in SHEET_HEADER_ALIASES.items():
        if norm_h in aliases:
            return key
    return None


SHORT_ID_RE = re.compile(r"^([A-Za-z])(\d{2,})$")


def company_initial(company: str) -> str:
    """Return the uppercase ASCII initial letter of a company name (fallback 'X')."""
    norm = normalize_text(company)
    m = re.search(r"[a-z]", norm)
    return m.group(0).upper() if m else "X"


def resolve_sheet_columns(headers: list[str] | None) -> dict[str, int]:
    """Map canonical field keys to 0-based column indices from row-1 headers."""
    effective_headers = headers if headers else DEFAULT_SHEET_HEADERS
    col_map: dict[str, int] = {}
    for idx, header in enumerate(effective_headers):
        key = _match_header_key(str(header))
        if key and key not in col_map:
            col_map[key] = idx
    return col_map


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
    company_summary: str = ""
    benefits: list[str] = field(default_factory=list)
    rank: str = "C"
    sort_weight: int = 0
    justification: str = ""
    short_id: str = ""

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

    def to_sheet_fields(self) -> dict[str, str]:
        return {
            "rank": self.rank,
            "status": "À voir",
            "company": self.company.strip(),
            "company_summary": self.company_summary or "Entreprise (activité à préciser)",
            "notoriety": self.notoriety_label,
            "title": self.title.strip(),
            "location": self.zone_label or self.location.strip(),
            "work_mode": self.work_mode,
            "duration": self.duration_text or "3 mois / Mai–Juillet 2027",
            "benefits": ", ".join(self.benefits) if self.benefits else "Non précisé",
            "justification": self.justification,
            "source": self.source,
            "url": self.url.strip(),
            "discovered_at": self.discovered_at,
            "applied_at": "",
            "followup_at": "",
            "notes": "",
            "dedup_id": self.short_id or self.dedup_id,
            "send_mode": "À remplir soi-même",
            "kit_folder": "",
        }

    def to_sheet_row(self, headers: list[str] | None = None) -> list[str]:
        fields = self.to_sheet_fields()
        if not headers:
            return [
                fields["rank"],
                fields["status"],
                fields["company"],
                fields["company_summary"],
                fields["notoriety"],
                fields["title"],
                fields["location"],
                fields["work_mode"],
                fields["duration"],
                fields["justification"],
                fields["source"],
                fields["url"],
                fields["discovered_at"],
                fields["applied_at"],
                fields["followup_at"],
                fields["notes"],
                fields["dedup_id"],
                fields["send_mode"],
                fields["kit_folder"],
            ]
        row: list[str] = []
        for header in headers:
            key = _match_header_key(str(header))
            row.append(fields.get(key, "") if key else "")
        return row
