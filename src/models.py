"""Data models, official scholarly API allowlists, Zero-PII scrubbers, and config."""

from __future__ import annotations

import math
import re
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, FrozenSet, Iterable, List, Mapping, Optional, Tuple

DEFAULT_POLITE_EMAIL: str = "support@devpulselabs.org"
DEFAULT_USER_AGENT: str = (
    "DevPulseLabs scholarly-openalex-crossref-radar-mcp/0.1.0 "
    "(mailto:support@devpulselabs.org)"
)

OPENALEX_API_BASE: str = "https://api.openalex.org"
CROSSREF_API_BASE: str = "https://api.crossref.org"

ALLOWED_SCHOLARLY_PATH_PREFIXES: Dict[str, Tuple[str, ...]] = {
    "api.openalex.org": ("/works", "/authors", "/institutions", "/funders"),
    "api.crossref.org": ("/works",),
}

DEFAULT_SOURCES: Tuple[str, ...] = ("openalex", "crossref")
SUPPORTED_SOURCES: FrozenSet[str] = frozenset({"openalex", "crossref"})
SUPPORTED_ENTITY_TYPES: Tuple[str, ...] = ("works", "authors", "institutions", "funders")

SUPPORTED_SORT_MODES: Tuple[str, ...] = (
    "impact_score_desc",
    "citation_velocity_desc",
    "citations_desc",
    "fwci_desc",
    "year_desc",
)

_SENSITIVE_KEY_NAMES: FrozenSet[str] = frozenset(
    {
        "email",
        "e_mail",
        "personal_email",
        "corresponding_email",
        "phone",
        "telephone",
        "mobile",
        "ssn",
        "address",
        "street_address",
        "home_address",
        "api_key",
        "apikey",
        "access_token",
        "authorization",
        "secret",
        "password",
    }
)

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(
    r"(?<!\w)(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}(?!\w)"
)
_INTL_PHONE_RE = re.compile(r"(?<!\w)\+\d{1,3}[-.\s]?\d{2,4}[-.\s]?\d{3,4}[-.\s]?\d{3,4}(?!\w)")
_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_ZIP4_RE = re.compile(r"\b\d{5}-\d{4}\b")
_STREET_RE = re.compile(
    r"\b\d{1,5}\s+[A-Za-z0-9.\s]{2,32}\s+(?:Street|St|Avenue|Ave|Boulevard|Blvd|Road|Rd|Drive|Dr|Lane|Ln|Way|Court|Ct)\b",
    re.IGNORECASE,
)
_SECRET_TOKEN_RE = re.compile(
    r"\b(?:sk-(?:proj-|live-|test-)?[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|apify_api_[A-Za-z0-9]{16,}|AIza[0-9A-Za-z_-]{24,})\b"
)


def sanitize_polite_email(raw: Optional[str]) -> str:
    """Validate optional polite mailto contact email safely."""
    if not raw or not isinstance(raw, str):
        return DEFAULT_POLITE_EMAIL
    cleaned = re.sub(r"[\r\n\x00-\x1f\x7f\s]+", "", raw).strip()
    if _EMAIL_RE.fullmatch(cleaned):
        return cleaned[:120]
    return DEFAULT_POLITE_EMAIL


def sanitize_user_agent(
    raw: Optional[str], polite_email: Optional[str] = None
) -> str:
    """Return a single-line polite descriptive User-Agent header with mailto."""
    email = sanitize_polite_email(polite_email)
    if not raw or not isinstance(raw, str):
        return f"DevPulseLabs scholarly-openalex-crossref-radar-mcp/0.1.0 (mailto:{email})"
    cleaned = re.sub(r"[\r\n\x00-\x1f\x7f]+", " ", raw).strip()
    if len(cleaned) < 4:
        return f"DevPulseLabs scholarly-openalex-crossref-radar-mcp/0.1.0 (mailto:{email})"
    if "mailto:" not in cleaned.lower():
        cleaned = f"{cleaned} (mailto:{email})"
    return cleaned[:180]


def scrub_pii_text(text: Optional[str]) -> str:
    """Strip personal emails, phone numbers, SSNs, street addresses, and tokens."""
    if not text or not isinstance(text, str):
        return ""
    cleaned = _EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    cleaned = _SSN_RE.sub("[REDACTED_SSN]", cleaned)
    cleaned = _INTL_PHONE_RE.sub("[REDACTED_PHONE]", cleaned)
    cleaned = _PHONE_RE.sub("[REDACTED_PHONE]", cleaned)
    cleaned = _ZIP4_RE.sub("[REDACTED_ZIP]", cleaned)
    cleaned = _STREET_RE.sub("[REDACTED_ADDRESS]", cleaned)
    cleaned = _SECRET_TOKEN_RE.sub("[REDACTED_TOKEN]", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def scrub_pii_dict(payload: Any) -> Any:
    """Recursively strip sensitive keys and scrub PII strings from a JSON-like object."""
    if isinstance(payload, dict):
        sanitized: Dict[str, Any] = {}
        for k, v in payload.items():
            key_str = str(k)
            if key_str.strip().lower() in _SENSITIVE_KEY_NAMES:
                continue
            sanitized[key_str] = scrub_pii_dict(v)
        return sanitized
    if isinstance(payload, list):
        return [scrub_pii_dict(item) for item in payload]
    if isinstance(payload, str):
        return scrub_pii_text(payload)
    return payload


def normalize_doi(raw: Optional[str]) -> str:
    """Normalize DOI string to canonical lowercase bare DOI (e.g. 10.1136/...)."""
    if not raw or not isinstance(raw, str):
        return ""
    cleaned = raw.strip()
    for prefix in (
        "https://doi.org/",
        "http://doi.org/",
        "https://dx.doi.org/",
        "http://dx.doi.org/",
        "doi:",
        "DOI:",
    ):
        if cleaned.lower().startswith(prefix.lower()):
            cleaned = cleaned[len(prefix) :].strip()
            break
    cleaned = cleaned.strip("/")
    if not cleaned.startswith("10.") or "/" not in cleaned:
        return ""
    return cleaned.lower()


def parse_optional_budget_usd(
    raw_value: Any, *, is_cents: bool = False
) -> Optional[float]:
    """Parse optional finite budget cap (in USD or cents) safely."""
    if raw_value is None or raw_value == "":
        return None
    try:
        numeric = float(raw_value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(numeric) or numeric <= 0.0:
        return None
    return round(numeric / 100.0, 6) if is_cents else round(numeric, 6)


def parse_string_list(raw_value: Any) -> List[str]:
    """Normalize either a comma-separated string or list of strings."""
    if raw_value is None:
        return []
    if isinstance(raw_value, str):
        tokens = [part.strip() for part in raw_value.split(",")]
        return [t for t in tokens if t]
    if isinstance(raw_value, Iterable) and not isinstance(raw_value, (bytes, Mapping)):
        result: List[str] = []
        for item in raw_value:
            text = str(item).strip()
            if text:
                result.append(text)
        return result
    return []


def _parse_bool(value: Any, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in ("true", "1", "yes", "y", "on"):
            return True
        if lowered in ("false", "0", "no", "n", "off"):
            return False
    return bool(value)


def _parse_int(value: Any, default: int, minimum: int = 0, maximum: int = 10_000) -> int:
    if value is None or value == "":
        return default
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, parsed))


@dataclass(frozen=True)
class RadarConfig:
    """Validated runtime configuration for Scholarly OpenAlex & Crossref Radar."""

    query: str = "foundation models"
    doi: str = ""
    entity_type: str = "works"
    sources: Tuple[str, ...] = DEFAULT_SOURCES
    funder_query: str = ""
    institution_query: str = ""
    author_query: str = ""
    min_year: int = 0
    max_year: int = 0
    min_citations: int = 0
    open_access_only: bool = False
    has_funder_only: bool = False
    deduplicate_doi: bool = True
    sort_by: str = "impact_score_desc"
    max_results: int = 20
    polite_email: str = DEFAULT_POLITE_EMAIL
    user_agent: str = DEFAULT_USER_AGENT
    max_budget_usd: Optional[float] = None

    @classmethod
    def from_input(
        cls,
        raw: Optional[Mapping[str, Any]] = None,
        *,
        env_max_charge_usd: Optional[str] = None,
        env_user_agent: Optional[str] = None,
    ) -> "RadarConfig":
        data = dict(raw or {})

        raw_sources = parse_string_list(data.get("sources"))
        normalized_sources: List[str] = []
        for src in raw_sources:
            slug = src.lower()
            if slug in SUPPORTED_SOURCES and slug not in normalized_sources:
                normalized_sources.append(slug)
        if not normalized_sources:
            normalized_sources = list(DEFAULT_SOURCES)

        entity_type = str(
            data.get("entityType", data.get("entity_type", "works")) or "works"
        ).strip().lower()
        if entity_type not in SUPPORTED_ENTITY_TYPES:
            entity_type = "works"

        doi_raw = str(data.get("doi") or "").strip()
        doi = normalize_doi(doi_raw) if doi_raw else ""

        query = scrub_pii_text(str(data.get("query") or "").strip())
        if not query and not doi and entity_type == "works":
            # Only default when neither query nor entity queries are given
            if not (
                data.get("funderQuery")
                or data.get("funder_query")
                or data.get("institutionQuery")
                or data.get("institution_query")
                or data.get("authorQuery")
                or data.get("author_query")
            ):
                query = "foundation models"

        sort_by = str(
            data.get("sortBy", data.get("sort_by", "impact_score_desc"))
            or "impact_score_desc"
        ).strip().lower()
        if sort_by not in SUPPORTED_SORT_MODES:
            sort_by = "impact_score_desc"

        polite_email = sanitize_polite_email(
            data.get("politeEmail", data.get("polite_email"))
        )
        raw_ua = data.get("userAgent", data.get("user_agent")) or env_user_agent
        user_agent = sanitize_user_agent(raw_ua, polite_email=polite_email)

        budget_usd = parse_optional_budget_usd(
            data.get("maxBudgetUsd", data.get("max_budget_usd"))
        )
        if budget_usd is None:
            budget_usd = parse_optional_budget_usd(
                data.get("maxBudgetCents", data.get("max_budget_cents")),
                is_cents=True,
            )
        if budget_usd is None and env_max_charge_usd:
            budget_usd = parse_optional_budget_usd(env_max_charge_usd)

        min_year = _parse_int(
            data.get("minYear", data.get("min_year")), 0, minimum=0, maximum=2100
        )
        max_year = _parse_int(
            data.get("maxYear", data.get("max_year")), 0, minimum=0, maximum=2100
        )

        return cls(
            query=query,
            doi=doi,
            entity_type=entity_type,
            sources=tuple(normalized_sources),
            funder_query=scrub_pii_text(
                str(data.get("funderQuery", data.get("funder_query", "")) or "")
            ),
            institution_query=scrub_pii_text(
                str(
                    data.get(
                        "institutionQuery", data.get("institution_query", "")
                    )
                    or ""
                )
            ),
            author_query=scrub_pii_text(
                str(data.get("authorQuery", data.get("author_query", "")) or "")
            ),
            min_year=min_year,
            max_year=max_year,
            min_citations=_parse_int(
                data.get("minCitations", data.get("min_citations")),
                0,
                minimum=0,
                maximum=10_000_000,
            ),
            open_access_only=_parse_bool(
                data.get("openAccessOnly", data.get("open_access_only")), False
            ),
            has_funder_only=_parse_bool(
                data.get("hasFunderOnly", data.get("has_funder_only")), False
            ),
            deduplicate_doi=_parse_bool(
                data.get("deduplicateDoi", data.get("deduplicate_doi")), True
            ),
            sort_by=sort_by,
            max_results=_parse_int(
                data.get("maxResults", data.get("max_results")),
                20,
                minimum=1,
                maximum=100,
            ),
            polite_email=polite_email,
            user_agent=user_agent,
            max_budget_usd=budget_usd,
        )


@dataclass
class FunderGrant:
    """Normalized public funder and award grant metadata (Zero-PII)."""

    funder_name: str
    funder_id: str = ""
    funder_doi: str = ""
    ror_id: str = ""
    award_ids: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class InstitutionalAffiliation:
    """Normalized public scholarly institutional metadata (Zero-PII)."""

    institution_name: str
    openalex_id: str = ""
    ror_id: str = ""
    country_code: str = ""
    institution_type: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ScholarlyWorkSignal:
    """Normalized scholarly work/paper record from OpenAlex & Crossref (Zero-PII)."""

    record_id: str
    doi: str
    doi_url: str
    openalex_id: str
    title: str
    publication_year: Optional[int]
    publication_date: str
    work_type: str
    venue_name: str
    publisher: str
    language: str
    citation_count: int
    crossref_citation_count: Optional[int] = None
    citations_per_year_velocity: float = 0.0
    fwci: Optional[float] = None
    citation_percentile: Optional[float] = None
    is_in_top_1_percent: bool = False
    is_in_top_10_percent: bool = False
    is_open_access: bool = False
    oa_status: str = "closed"
    open_access_pdf_url: str = ""
    landing_page_url: str = ""
    primary_topic: str = ""
    topic_field: str = ""
    topic_domain: str = ""
    author_count: int = 0
    funder_grants: List[FunderGrant] = field(default_factory=list)
    funder_names: List[str] = field(default_factory=list)
    award_ids: List[str] = field(default_factory=list)
    has_funder_grants: bool = False
    institutional_affiliations: List[InstitutionalAffiliation] = field(default_factory=list)
    institution_names: List[str] = field(default_factory=list)
    affiliation_countries: List[str] = field(default_factory=list)
    source_feeds: List[str] = field(default_factory=list)
    impact_score: float = 0.0
    impact_tier: str = "STANDARD"
    score_breakdown: Dict[str, float] = field(default_factory=dict)

    @property
    def funder_names_label(self) -> str:
        return "; ".join(self.funder_names[:4]) if self.funder_names else "None listed"

    @property
    def institution_names_label(self) -> str:
        return (
            "; ".join(self.institution_names[:4])
            if self.institution_names
            else "None listed"
        )

    @property
    def source_feeds_label(self) -> str:
        return "+".join(self.source_feeds) if self.source_feeds else "none"

    def to_dict(self) -> Dict[str, Any]:
        payload = {
            "record_type": "work",
            "record_id": self.record_id,
            "doi": self.doi,
            "doi_url": self.doi_url,
            "openalex_id": self.openalex_id,
            "title": self.title,
            "publication_year": self.publication_year,
            "publication_date": self.publication_date,
            "work_type": self.work_type,
            "venue_name": self.venue_name,
            "publisher": self.publisher,
            "language": self.language,
            "citation_count": self.citation_count,
            "crossref_citation_count": self.crossref_citation_count,
            "citations_per_year_velocity": self.citations_per_year_velocity,
            "fwci": self.fwci,
            "citation_percentile": self.citation_percentile,
            "is_in_top_1_percent": self.is_in_top_1_percent,
            "is_in_top_10_percent": self.is_in_top_10_percent,
            "is_open_access": self.is_open_access,
            "oa_status": self.oa_status,
            "open_access_pdf_url": self.open_access_pdf_url,
            "landing_page_url": self.landing_page_url,
            "primary_topic": self.primary_topic,
            "topic_field": self.topic_field,
            "topic_domain": self.topic_domain,
            "author_count": self.author_count,
            "funder_grants": [fg.to_dict() for fg in self.funder_grants],
            "funder_names": list(self.funder_names),
            "funder_names_label": self.funder_names_label,
            "award_ids": list(self.award_ids),
            "has_funder_grants": self.has_funder_grants,
            "institutional_affiliations": [
                inst.to_dict() for inst in self.institutional_affiliations
            ],
            "institution_names": list(self.institution_names),
            "institution_names_label": self.institution_names_label,
            "affiliation_countries": list(self.affiliation_countries),
            "source_feeds": list(self.source_feeds),
            "source_feeds_label": self.source_feeds_label,
            "impact_score": self.impact_score,
            "impact_tier": self.impact_tier,
            "score_breakdown": dict(self.score_breakdown),
        }
        return scrub_pii_dict(payload)


@dataclass
class ScholarlyEntitySignal:
    """Normalized OpenAlex /authors, /institutions, or /funders metadata (Zero-PII)."""

    entity_type: str
    openalex_id: str
    display_name: str
    country_code: str = ""
    ror_id: str = ""
    orcid: str = ""
    crossref_funder_id: str = ""
    funder_doi: str = ""
    homepage_url: str = ""
    description: str = ""
    works_count: int = 0
    cited_by_count: int = 0
    awards_count: int = 0
    h_index: Optional[int] = None
    i10_index: Optional[int] = None
    two_yr_mean_citedness: Optional[float] = None
    primary_topic: str = ""
    institutional_affiliations: List[InstitutionalAffiliation] = field(default_factory=list)
    institution_names: List[str] = field(default_factory=list)
    impact_score: float = 0.0
    impact_tier: str = "STANDARD"
    source_feeds: List[str] = field(default_factory=lambda: ["openalex"])

    def to_dict(self) -> Dict[str, Any]:
        payload = {
            "record_type": self.entity_type,
            "entity_type": self.entity_type,
            "record_id": self.openalex_id,
            "openalex_id": self.openalex_id,
            "display_name": self.display_name,
            "title": self.display_name,
            "doi": self.funder_doi,
            "country_code": self.country_code,
            "ror_id": self.ror_id,
            "orcid": self.orcid,
            "crossref_funder_id": self.crossref_funder_id,
            "funder_doi": self.funder_doi,
            "homepage_url": self.homepage_url,
            "description": self.description,
            "works_count": self.works_count,
            "citation_count": self.cited_by_count,
            "cited_by_count": self.cited_by_count,
            "awards_count": self.awards_count,
            "h_index": self.h_index,
            "i10_index": self.i10_index,
            "two_yr_mean_citedness": self.two_yr_mean_citedness,
            "primary_topic": self.primary_topic,
            "institutional_affiliations": [
                inst.to_dict() for inst in self.institutional_affiliations
            ],
            "institution_names": list(self.institution_names),
            "institution_names_label": (
                "; ".join(self.institution_names[:4])
                if self.institution_names
                else "None listed"
            ),
            "source_feeds": list(self.source_feeds),
            "source_feeds_label": "+".join(self.source_feeds),
            "impact_score": self.impact_score,
            "impact_tier": self.impact_tier,
        }
        return scrub_pii_dict(payload)
