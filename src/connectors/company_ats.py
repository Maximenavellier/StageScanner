from __future__ import annotations

import logging
import re
from typing import Any

from bs4 import BeautifulSoup

from src.connectors.base import BaseConnector
from src.connectors.hellowork import parse_jobposting_ld
from src.models import Offer

logger = logging.getLogger(__name__)


class CompanyATSConnector(BaseConnector):
    """Queries public ATS endpoints (SmartRecruiters, Greenhouse, Lever) configured in companies_nord.json."""

    name = "Portails Entreprises (ATS)"

    def __init__(self, companies: list[dict[str, Any]], timeout: int = 15) -> None:
        super().__init__(timeout=timeout)
        self.companies = companies

    def _fetch_smartrecruiters(self, company_name: str, slug: str) -> list[Offer]:
        offers: list[Offer] = []
        url = f"https://api.smartrecruiters.com/v1/companies/{slug}/postings"
        for q in ("data analyst", "business intelligence", "stage data", "analytics"):
            try:
                resp = self.session.get(
                    url,
                    params={"q": q, "country": "fr", "limit": 50},
                    timeout=self.timeout,
                )
                if resp.status_code != 200:
                    continue
                for item in resp.json().get("content", []):
                    posting_id = item.get("id", "")
                    loc_obj = item.get("location", {})
                    city = loc_obj.get("city", "")
                    region = loc_obj.get("region", "")
                    location = ", ".join(p for p in (city, region) if p) or "France"
                    work_mode = "Full remote" if loc_obj.get("remote") else "Non précisé"
                    detail_url = f"https://jobs.smartrecruiters.com/{slug}/{posting_id}"

                    # Fetch detail description only for internship/data candidates to save requests
                    title = item.get("name", "")
                    emp_type = item.get("typeOfEmployment", {}).get("label", "")
                    desc = ""
                    if any(
                        k in f"{title} {emp_type}".lower()
                        for k in ("stage", "intern", "stagiaire", "alternance", "apprenti", "apprenticeship")
                    ):
                        try:
                            dresp = self.session.get(f"{url}/{posting_id}", timeout=self.timeout)
                            if dresp.status_code == 200:
                                sections = (
                                    dresp.json()
                                    .get("jobAd", {})
                                    .get("sections", {})
                                )
                                desc = " ".join(
                                    str(sec.get("text", ""))
                                    for sec in sections.values()
                                    if isinstance(sec, dict)
                                )
                        except Exception:
                            pass

                    offers.append(
                        Offer(
                            title=title,
                            company=company_name,
                            location=location,
                            url=detail_url,
                            source=f"Portail {company_name}",
                            description=desc,
                            contract_type=emp_type,
                            work_mode=work_mode,
                        )
                    )
            except Exception as exc:
                logger.warning("SmartRecruiters %s (%s) failed: %s", slug, q, exc)
        return offers

    def _fetch_workday(self, company_name: str, host: str, tenant: str, site: str) -> list[Offer]:
        offers: list[Offer] = []
        base_url = f"https://{host}/wday/cxs/{tenant}/{site}"
        jobs_url = f"{base_url}/jobs"
        seen_paths: set[str] = set()

        for q in ("Maubeuge", "Douai", "Lille", "Valenciennes", "stage data", "alternance data", "data analyst"):
            try:
                resp = self.session.post(
                    jobs_url,
                    json={"appliedFacets": {}, "limit": 50, "offset": 0, "searchText": q},
                    headers={"Content-Type": "application/json", "Accept": "application/json"},
                    timeout=self.timeout,
                )
                if resp.status_code != 200:
                    continue
                for item in resp.json().get("jobPostings", []):
                    ext_path = item.get("externalPath", "")
                    if not ext_path or ext_path in seen_paths:
                        continue
                    seen_paths.add(ext_path)

                    title = item.get("title", "")
                    location = item.get("locationsText", "") or "France"
                    detail_url = f"https://{host}/{site}{ext_path}"
                    desc = ""
                    contract_type = ""

                    if any(
                        k in title.lower()
                        for k in ("stage", "intern", "stagiaire", "alternance", "apprenti", "apprenticeship")
                    ):
                        contract_type = (
                            "Alternance"
                            if any(k in title.lower() for k in ("alternance", "apprenti", "apprenticeship"))
                            else "Stage"
                        )
                        try:
                            dresp = self.session.get(
                                f"{base_url}{ext_path}",
                                headers={"Accept": "application/json"},
                                timeout=self.timeout,
                            )
                            if dresp.status_code == 200:
                                info = dresp.json().get("jobPostingInfo", {})
                                desc = str(info.get("jobDescription", ""))
                                if info.get("location"):
                                    location = str(info.get("location"))
                        except Exception:
                            pass

                    offers.append(
                        Offer(
                            title=title,
                            company=company_name,
                            location=location,
                            url=detail_url,
                            source=f"Portail {company_name} (Workday)",
                            description=desc,
                            contract_type=contract_type,
                        )
                    )
            except Exception as exc:
                logger.warning("Workday %s (%s) failed: %s", company_name, q, exc)
        return offers

    def _fetch_sitemap(self, company_name: str, sitemap_url: str) -> list[Offer]:
        """Scan a company career sitemap (e.g. Decathlon DigitalRecruiters) and parse JobPosting JSON-LD."""
        offers: list[Offer] = []
        try:
            resp = self.session.get(sitemap_url, timeout=self.timeout)
            if resp.status_code != 200:
                return offers
            locs = re.findall(r"<loc>([^<]+)</loc>", resp.text)
            candidate_urls = [
                u
                for u in locs
                if "/annonce/" in u.lower()
                and any(k in u.lower() for k in ("data", "analyst", "bi-", "power-bi", "analytics", "statist"))
            ]
            for job_url in candidate_urls[:25]:
                try:
                    dresp = self.session.get(job_url, timeout=self.timeout)
                    if dresp.status_code != 200:
                        continue
                    ld = parse_jobposting_ld(dresp.text)
                    if ld:
                        title = str(ld.get("title") or "").strip()
                        loc_obj = ld.get("jobLocation") or {}
                        if isinstance(loc_obj, list) and loc_obj:
                            loc_obj = loc_obj[0]
                        addr = loc_obj.get("address", {}) if isinstance(loc_obj, dict) else {}
                        city = str(addr.get("addressLocality") or "").strip()
                        postal = str(addr.get("postalCode") or "").strip()
                        location = f"{city} ({postal})" if city and postal else (city or "France")
                        desc = BeautifulSoup(str(ld.get("description") or ""), "html.parser").get_text(" ", strip=True)
                        emp = ld.get("employmentType") or ""
                        if isinstance(emp, list):
                            emp = ", ".join(str(x) for x in emp)
                    else:
                        slug = job_url.rstrip("/").split("/")[-1].replace("-", " ")
                        title, location, desc, emp = slug, "France", "", ""
                    offers.append(
                        Offer(
                            title=title,
                            company=company_name,
                            location=location,
                            url=job_url,
                            source=f"Portail {company_name}",
                            description=desc,
                            contract_type=str(emp),
                        )
                    )
                except Exception:
                    continue
        except Exception as exc:
            logger.warning("Sitemap %s failed: %s", company_name, exc)
        return offers

    def fetch(self) -> list[Offer]:
        all_offers: list[Offer] = []
        for entry in self.companies:
            ats = entry.get("ats", {})
            ats_type = ats.get("type", "none")
            if ats_type == "smartrecruiters":
                all_offers.extend(self._fetch_smartrecruiters(entry["name"], ats["company"]))
            elif ats_type == "workday":
                all_offers.extend(
                    self._fetch_workday(
                        entry["name"],
                        ats["host"],
                        ats["tenant"],
                        ats["site"],
                    )
                )
            elif ats_type == "sitemap":
                all_offers.extend(self._fetch_sitemap(entry["name"], ats["url"]))
        return all_offers
