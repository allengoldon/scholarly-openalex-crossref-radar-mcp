"""Core execution engine for Scholarly OpenAlex & Crossref Radar."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional

from src.billing import (
    EVENT_ACTOR_START,
    EVENT_PAPER_RECORD_EMITTED,
    EVENT_SCHOLARLY_API_QUERY,
    BillingLedger,
)
from src.fetcher import (
    EndpointBlockedError,
    FetchError,
    HttpNotFoundError,
    RateLimitError,
    SSRFBlockedError,
    SafeScholarlyFetcher,
)
from src.models import (
    RadarConfig,
    ScholarlyEntitySignal,
    ScholarlyWorkSignal,
    normalize_doi,
    scrub_pii_dict,
    scrub_pii_text,
)
from src.scoring import (
    filter_and_sort_entities,
    filter_and_sort_works,
    render_scholarly_brief_markdown,
    score_entity_signal,
    score_work_signal,
)
from src.sources import (
    build_crossref_works_url,
    build_openalex_entity_url,
    build_openalex_works_url,
    merge_canonical_doi_works,
    normalize_crossref_works,
    normalize_openalex_entities,
    normalize_openalex_works,
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class ScholarlyRadarResult:
    """Complete structured output from a ScholarlyRadarEngine run."""

    run_timestamp: str
    entity_type: str
    query: str
    doi: str
    sources_queried: List[str]
    feeds_status: Dict[str, Any]
    total_raw_scanned: int
    total_matched_filters: int
    total_returned: int
    tier_counts: Dict[str, int]
    open_access_count: int
    funded_works_count: int
    average_impact_score: float
    top_record_id: Optional[str]
    top_impact_score: Optional[float]
    signals: List[ScholarlyWorkSignal]
    entities: List[ScholarlyEntitySignal]
    entity_context: Dict[str, List[ScholarlyEntitySignal]]
    billing: Dict[str, Any]
    markdown_brief: str
    warnings: List[str] = field(default_factory=list)

    def dataset_items(self) -> List[Dict[str, Any]]:
        if self.entity_type == "works":
            return [item.to_dict() for item in self.signals]
        return [item.to_dict() for item in self.entities]

    def to_summary_dict(self) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "run_timestamp": self.run_timestamp,
            "entity_type": self.entity_type,
            "query": self.query,
            "doi": self.doi,
            "sources_queried": self.sources_queried,
            "feeds_status": self.feeds_status,
            "total_raw_scanned": self.total_raw_scanned,
            "total_matched_filters": self.total_matched_filters,
            "total_returned": self.total_returned,
            "tier_counts": self.tier_counts,
            "open_access_count": self.open_access_count,
            "funded_works_count": self.funded_works_count,
            "average_impact_score": self.average_impact_score,
            "top_record_id": self.top_record_id,
            "top_impact_score": self.top_impact_score,
            "warnings": self.warnings,
            "billing": self.billing,
            "entity_context": {
                k: [e.to_dict() for e in v] for k, v in self.entity_context.items()
            },
            "signals": self.dataset_items(),
        }
        return scrub_pii_dict(payload)


class ScholarlyRadarEngine:
    """Orchestrates SSRF-safe OpenAlex & Crossref querying, Zero-PII normalization, scoring, and PPE."""

    def __init__(
        self,
        fetcher: Optional[SafeScholarlyFetcher] = None,
        now_fn: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._fetcher = fetcher
        self._now_fn = now_fn

    def _get_fetcher(self, config: RadarConfig) -> SafeScholarlyFetcher:
        if self._fetcher is not None:
            return self._fetcher
        return SafeScholarlyFetcher(user_agent=config.user_agent)

    def run(self, config: RadarConfig) -> ScholarlyRadarResult:
        now = self._now_fn()
        run_ts = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        ledger = BillingLedger(max_budget_usd=config.max_budget_usd)
        fetcher = self._get_fetcher(config)
        warnings: List[str] = []

        if not ledger.charge(EVENT_ACTOR_START, 1):
            warnings.append("Soft budget cap reached prior to actor-start.")
            return self._empty_result(run_ts, config, {}, ledger, warnings)

        if config.entity_type in ("authors", "institutions", "funders"):
            return self._run_entity_mode(now, run_ts, config, ledger, fetcher, warnings)

        return self._run_works_mode(now, run_ts, config, ledger, fetcher, warnings)

    def _query_url_safe(
        self,
        fetcher: SafeScholarlyFetcher,
        url: str,
        feed_key: str,
        feeds_status: Dict[str, Any],
        warnings: List[str],
    ) -> Optional[Dict[str, Any]]:
        try:
            res = fetcher.get_json_with_meta(url)
            feeds_status[feed_key] = {
                "url": url,
                "available": True,
                "http_status": res.status,
                "bytes_decoded": res.raw_bytes_len,
            }
            return res.data if isinstance(res.data, dict) else None
        except HttpNotFoundError as exc:
            safe_err = scrub_pii_text(str(exc))
            warnings.append(f"Endpoint '{feed_key}' returned 404: {safe_err}")
            feeds_status[feed_key] = {
                "url": url,
                "available": False,
                "http_status": 404,
                "error": safe_err,
            }
        except (
            EndpointBlockedError,
            RateLimitError,
            SSRFBlockedError,
            FetchError,
        ) as exc:
            safe_err = scrub_pii_text(str(exc))
            warnings.append(f"Endpoint '{feed_key}' unavailable: {safe_err}")
            feeds_status[feed_key] = {
                "url": url,
                "available": False,
                "error": safe_err,
            }
        return None

    def _run_entity_mode(
        self,
        now: datetime,
        run_ts: str,
        config: RadarConfig,
        ledger: BillingLedger,
        fetcher: SafeScholarlyFetcher,
        warnings: List[str],
    ) -> ScholarlyRadarResult:
        feeds_status: Dict[str, Any] = {}
        queried_sources: List[str] = []
        raw_entities: List[ScholarlyEntitySignal] = []

        entity_q = (
            config.query
            or (config.author_query if config.entity_type == "authors" else "")
            or (config.institution_query if config.entity_type == "institutions" else "")
            or (config.funder_query if config.entity_type == "funders" else "")
        )
        feed_key = f"openalex_{config.entity_type}"
        url = build_openalex_entity_url(
            config.entity_type,
            entity_q,
            per_page=config.max_results,
            polite_email=config.polite_email,
        )

        if not ledger.charge(EVENT_SCHOLARLY_API_QUERY, 1):
            warnings.append(f"Soft budget cap reached before querying '{feed_key}'.")
            feeds_status[feed_key] = {
                "url": url,
                "available": False,
                "error": "budget_cap_reached",
            }
        else:
            queried_sources.append(feed_key)
            data = self._query_url_safe(fetcher, url, feed_key, feeds_status, warnings)
            if data is not None:
                raw_entities = normalize_openalex_entities(config.entity_type, data)
                feeds_status[feed_key]["raw_count"] = len(raw_entities)

        for ent in raw_entities:
            score_entity_signal(ent)

        matched = filter_and_sort_entities(raw_entities, config)
        emitted: List[ScholarlyEntitySignal] = []
        for ent in matched[: config.max_results]:
            if not ledger.charge(EVENT_PAPER_RECORD_EMITTED, 1):
                warnings.append(
                    f"Soft budget cap reached after emitting {len(emitted)} entity record(s)."
                )
                break
            emitted.append(ent)

        tier_counts = {"SEMINAL": 0, "HIGH_IMPACT": 0, "EMERGING": 0, "STANDARD": 0}
        for ent in emitted:
            tier_counts[ent.impact_tier] = tier_counts.get(ent.impact_tier, 0) + 1

        avg_score = (
            round(sum(e.impact_score for e in emitted) / len(emitted), 2)
            if emitted
            else 0.0
        )
        billing_dict = ledger.to_dict()
        brief = render_scholarly_brief_markdown(
            run_timestamp=run_ts,
            config=config,
            works=[],
            entities=emitted,
            entity_context={},
            feeds_status=feeds_status,
            total_raw_scanned=len(raw_entities),
            total_matched_filters=len(matched),
            billing=billing_dict,
            warnings=warnings,
        )
        return ScholarlyRadarResult(
            run_timestamp=run_ts,
            entity_type=config.entity_type,
            query=entity_q,
            doi=config.doi,
            sources_queried=queried_sources,
            feeds_status=feeds_status,
            total_raw_scanned=len(raw_entities),
            total_matched_filters=len(matched),
            total_returned=len(emitted),
            tier_counts=tier_counts,
            open_access_count=0,
            funded_works_count=0,
            average_impact_score=avg_score,
            top_record_id=emitted[0].openalex_id if emitted else None,
            top_impact_score=emitted[0].impact_score if emitted else None,
            signals=[],
            entities=emitted,
            entity_context={},
            billing=billing_dict,
            markdown_brief=brief,
            warnings=warnings,
        )

    def _run_works_mode(
        self,
        now: datetime,
        run_ts: str,
        config: RadarConfig,
        ledger: BillingLedger,
        fetcher: SafeScholarlyFetcher,
        warnings: List[str],
    ) -> ScholarlyRadarResult:
        feeds_status: Dict[str, Any] = {}
        queried_sources: List[str] = []
        openalex_works: List[ScholarlyWorkSignal] = []
        crossref_works: List[ScholarlyWorkSignal] = []
        entity_context: Dict[str, List[ScholarlyEntitySignal]] = {}

        if "openalex" in config.sources:
            oa_url = build_openalex_works_url(config)
            if not ledger.charge(EVENT_SCHOLARLY_API_QUERY, 1):
                warnings.append("Soft budget cap reached before querying OpenAlex /works.")
                feeds_status["openalex_works"] = {
                    "url": oa_url,
                    "available": False,
                    "error": "budget_cap_reached",
                }
            else:
                queried_sources.append("openalex_works")
                data = self._query_url_safe(
                    fetcher, oa_url, "openalex_works", feeds_status, warnings
                )
                if data is not None:
                    openalex_works = normalize_openalex_works(data)
                    feeds_status["openalex_works"]["raw_count"] = len(openalex_works)

        if "crossref" in config.sources:
            cr_url = build_crossref_works_url(config)
            if not ledger.charge(EVENT_SCHOLARLY_API_QUERY, 1):
                warnings.append("Soft budget cap reached before querying Crossref /works.")
                feeds_status["crossref_works"] = {
                    "url": cr_url,
                    "available": False,
                    "error": "budget_cap_reached",
                }
            else:
                queried_sources.append("crossref_works")
                data = self._query_url_safe(
                    fetcher, cr_url, "crossref_works", feeds_status, warnings
                )
                if data is not None:
                    crossref_works = normalize_crossref_works(data)
                    feeds_status["crossref_works"]["raw_count"] = len(crossref_works)

        # Optional OpenAlex /authors, /institutions, /funders contextual lookups
        optional_entities = (
            ("funders", config.funder_query),
            ("institutions", config.institution_query),
            ("authors", config.author_query),
        )
        for etype, qtext in optional_entities:
            if not qtext.strip():
                continue
            feed_key = f"openalex_{etype}"
            eurl = build_openalex_entity_url(
                etype, qtext, per_page=5, polite_email=config.polite_email
            )
            if not ledger.charge(EVENT_SCHOLARLY_API_QUERY, 1):
                warnings.append(f"Soft budget cap reached before querying '{feed_key}'.")
                break
            queried_sources.append(feed_key)
            edata = self._query_url_safe(fetcher, eurl, feed_key, feeds_status, warnings)
            if edata is not None:
                ents = normalize_openalex_entities(etype, edata)
                for ent in ents:
                    score_entity_signal(ent)
                entity_context[etype] = ents
                feeds_status[feed_key]["raw_count"] = len(ents)

        if config.deduplicate_doi and openalex_works and crossref_works:
            merged = merge_canonical_doi_works(openalex_works, crossref_works)
        else:
            merged = [*openalex_works, *crossref_works]

        ref_year = max(2026, now.year)
        for sig in merged:
            score_work_signal(sig, reference_year=ref_year)

        matched = filter_and_sort_works(merged, config)
        emitted: List[ScholarlyWorkSignal] = []
        for sig in matched[: config.max_results]:
            if not ledger.charge(EVENT_PAPER_RECORD_EMITTED, 1):
                warnings.append(
                    f"Soft budget cap reached after emitting {len(emitted)} work record(s)."
                )
                break
            emitted.append(sig)

        tier_counts = {"SEMINAL": 0, "HIGH_IMPACT": 0, "EMERGING": 0, "STANDARD": 0}
        for sig in emitted:
            tier_counts[sig.impact_tier] = tier_counts.get(sig.impact_tier, 0) + 1

        oa_count = sum(
            1 for sig in emitted if sig.is_open_access or sig.open_access_pdf_url
        )
        funded_count = sum(1 for sig in emitted if sig.has_funder_grants)
        avg_score = (
            round(sum(sig.impact_score for sig in emitted) / len(emitted), 2)
            if emitted
            else 0.0
        )
        billing_dict = ledger.to_dict()
        brief = render_scholarly_brief_markdown(
            run_timestamp=run_ts,
            config=config,
            works=emitted,
            entities=[],
            entity_context=entity_context,
            feeds_status=feeds_status,
            total_raw_scanned=len(merged),
            total_matched_filters=len(matched),
            billing=billing_dict,
            warnings=warnings,
        )

        return ScholarlyRadarResult(
            run_timestamp=run_ts,
            entity_type="works",
            query=config.query,
            doi=config.doi,
            sources_queried=queried_sources,
            feeds_status=feeds_status,
            total_raw_scanned=len(merged),
            total_matched_filters=len(matched),
            total_returned=len(emitted),
            tier_counts=tier_counts,
            open_access_count=oa_count,
            funded_works_count=funded_count,
            average_impact_score=avg_score,
            top_record_id=emitted[0].record_id if emitted else None,
            top_impact_score=emitted[0].impact_score if emitted else None,
            signals=emitted,
            entities=[],
            entity_context=entity_context,
            billing=billing_dict,
            markdown_brief=brief,
            warnings=warnings,
        )

    def lookup_doi(
        self,
        doi: str,
        *,
        sources: Any = None,
        max_budget_usd: Optional[float] = None,
        polite_email: str = "",
        user_agent: str = "",
    ) -> Dict[str, Any]:
        cleaned_doi = normalize_doi(doi)
        if not cleaned_doi:
            raise ValueError("Invalid DOI format; expected e.g. '10.1136/archdischild-2016-310459'.")
        config = RadarConfig.from_input(
            {
                "doi": cleaned_doi,
                "query": "",
                "sources": sources or ["openalex", "crossref"],
                "max_results": 5,
                "max_budget_usd": max_budget_usd,
                "polite_email": polite_email,
                "user_agent": user_agent,
            }
        )
        return self.run(config).to_summary_dict()

    def search_entities(
        self,
        entity_type: str,
        query: str,
        *,
        max_results: int = 10,
        min_citations: int = 0,
        max_budget_usd: Optional[float] = None,
        polite_email: str = "",
        user_agent: str = "",
    ) -> Dict[str, Any]:
        if entity_type not in ("authors", "institutions", "funders"):
            raise ValueError("entity_type must be one of: authors, institutions, funders.")
        config = RadarConfig.from_input(
            {
                "entity_type": entity_type,
                "query": query,
                "max_results": max_results,
                "min_citations": min_citations,
                "max_budget_usd": max_budget_usd,
                "polite_email": polite_email,
                "user_agent": user_agent,
            }
        )
        return self.run(config).to_summary_dict()

    def _empty_result(
        self,
        run_ts: str,
        config: RadarConfig,
        feeds_status: Dict[str, Any],
        ledger: BillingLedger,
        warnings: List[str],
    ) -> ScholarlyRadarResult:
        billing_dict = ledger.to_dict()
        brief = render_scholarly_brief_markdown(
            run_timestamp=run_ts,
            config=config,
            works=[],
            entities=[],
            entity_context={},
            feeds_status=feeds_status,
            total_raw_scanned=0,
            total_matched_filters=0,
            billing=billing_dict,
            warnings=warnings,
        )
        return ScholarlyRadarResult(
            run_timestamp=run_ts,
            entity_type=config.entity_type,
            query=config.query,
            doi=config.doi,
            sources_queried=[],
            feeds_status=feeds_status,
            total_raw_scanned=0,
            total_matched_filters=0,
            total_returned=0,
            tier_counts={"SEMINAL": 0, "HIGH_IMPACT": 0, "EMERGING": 0, "STANDARD": 0},
            open_access_count=0,
            funded_works_count=0,
            average_impact_score=0.0,
            top_record_id=None,
            top_impact_score=None,
            signals=[],
            entities=[],
            entity_context={},
            billing=billing_dict,
            markdown_brief=brief,
            warnings=warnings,
        )
