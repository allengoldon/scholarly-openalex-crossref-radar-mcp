"""Official OpenAlex & Crossref URL builders, Zero-PII normalizers, and DOI merger."""

from __future__ import annotations

import urllib.parse
from typing import Any, Dict, List, Mapping, Optional, Tuple

from src.models import (
    ALLOWED_SCHOLARLY_PATH_PREFIXES,
    CROSSREF_API_BASE,
    DEFAULT_POLITE_EMAIL,
    OPENALEX_API_BASE,
    FunderGrant,
    InstitutionalAffiliation,
    RadarConfig,
    ScholarlyEntitySignal,
    ScholarlyWorkSignal,
    normalize_doi,
    sanitize_polite_email,
    scrub_pii_text,
)


def build_openalex_works_url(config: RadarConfig) -> str:
    """Build official unauthenticated OpenAlex /works query URL with polite mailto."""
    email = sanitize_polite_email(config.polite_email)
    if config.doi:
        encoded_doi = urllib.parse.quote(f"doi:{config.doi}", safe=":/")
        params = urllib.parse.urlencode({"mailto": email})
        return f"{OPENALEX_API_BASE}/works/{encoded_doi}?{params}"

    query_params: List[Tuple[str, str]] = []
    if config.query:
        query_params.append(("search", config.query))

    filters: List[str] = []
    if config.min_year > 0 and config.max_year > 0:
        filters.append(f"publication_year:{config.min_year}-{config.max_year}")
    elif config.min_year > 0:
        filters.append(f"from_publication_date:{config.min_year}-01-01")
    elif config.max_year > 0:
        filters.append(f"to_publication_date:{config.max_year}-12-31")
    if config.open_access_only:
        filters.append("is_oa:true")

    if filters:
        query_params.append(("filter", ",".join(filters)))

    per_page = min(100, max(config.max_results, 25))
    query_params.append(("per-page", str(per_page)))
    query_params.append(("mailto", email))
    return f"{OPENALEX_API_BASE}/works?{urllib.parse.urlencode(query_params)}"


def build_openalex_entity_url(
    entity_type: str,
    query: str,
    per_page: int = 10,
    polite_email: str = DEFAULT_POLITE_EMAIL,
) -> str:
    """Build official OpenAlex /authors, /institutions, or /funders URL."""
    if entity_type not in ("authors", "institutions", "funders"):
        raise ValueError(f"Unsupported OpenAlex entity type: {entity_type}")
    email = sanitize_polite_email(polite_email)
    params: List[Tuple[str, str]] = []
    if query.strip():
        params.append(("search", query.strip()))
    params.append(("per-page", str(max(1, min(50, per_page)))))
    params.append(("mailto", email))
    return f"{OPENALEX_API_BASE}/{entity_type}?{urllib.parse.urlencode(params)}"


def build_crossref_works_url(config: RadarConfig) -> str:
    """Build official unauthenticated Crossref /works query URL with polite mailto."""
    email = sanitize_polite_email(config.polite_email)
    if config.doi:
        encoded_doi = urllib.parse.quote(config.doi, safe="")
        params = urllib.parse.urlencode({"mailto": email})
        return f"{CROSSREF_API_BASE}/works/{encoded_doi}?{params}"

    query_params: List[Tuple[str, str]] = []
    if config.query:
        query_params.append(("query", config.query))

    filters: List[str] = []
    if config.min_year > 0:
        filters.append(f"from-pub-date:{config.min_year}-01-01")
    if config.max_year > 0:
        filters.append(f"until-pub-date:{config.max_year}-12-31")
    if config.has_funder_only:
        filters.append("has-funder:true")
    if filters:
        query_params.append(("filter", ",".join(filters)))

    rows = min(100, max(config.max_results, 25))
    query_params.append(("rows", str(rows)))
    query_params.append(("mailto", email))
    return f"{CROSSREF_API_BASE}/works?{urllib.parse.urlencode(query_params)}"


def _safe_int(value: Any, default: Optional[int] = None) -> Optional[int]:
    if value is None or isinstance(value, bool):
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _safe_float(value: Any, default: Optional[float] = None) -> Optional[float]:
    if value is None or isinstance(value, bool):
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _extract_openalex_pdf_url(item: Mapping[str, Any]) -> str:
    oa = item.get("open_access") or {}
    best = item.get("best_oa_location") or {}
    primary = item.get("primary_location") or {}
    for candidate in (
        best.get("pdf_url") if isinstance(best, Mapping) else None,
        primary.get("pdf_url") if isinstance(primary, Mapping) else None,
        oa.get("oa_url") if isinstance(oa, Mapping) else None,
        best.get("landing_page_url") if isinstance(best, Mapping) else None,
    ):
        if isinstance(candidate, str) and candidate.strip().startswith("http"):
            return candidate.strip()
    return ""


def _extract_openalex_funders(item: Mapping[str, Any]) -> List[FunderGrant]:
    by_key: Dict[str, FunderGrant] = {}

    raw_funders = item.get("funders") or []
    if isinstance(raw_funders, list):
        for f in raw_funders:
            if not isinstance(f, Mapping):
                continue
            name = scrub_pii_text(str(f.get("display_name") or "").strip())
            fid = str(f.get("id") or "").strip()
            ror = str(f.get("ror") or "").strip()
            if not name and not fid:
                continue
            key = fid or name.lower()
            if key not in by_key:
                by_key[key] = FunderGrant(
                    funder_name=name or fid,
                    funder_id=fid,
                    ror_id=ror,
                    award_ids=[],
                )

    raw_awards = item.get("awards") or []
    if isinstance(raw_awards, list):
        for aw in raw_awards:
            if not isinstance(aw, Mapping):
                continue
            fid = str(aw.get("funder_id") or "").strip()
            fname = scrub_pii_text(str(aw.get("funder_display_name") or "").strip())
            award_num = scrub_pii_text(
                str(aw.get("funder_award_id") or "").strip()
            )
            key = fid or fname.lower()
            if not key:
                continue
            if key not in by_key:
                by_key[key] = FunderGrant(
                    funder_name=fname or fid,
                    funder_id=fid,
                    award_ids=[],
                )
            if award_num and award_num not in by_key[key].award_ids:
                by_key[key].award_ids.append(award_num)

    return list(by_key.values())


def _extract_openalex_institutions(
    item: Mapping[str, Any],
) -> List[InstitutionalAffiliation]:
    seen: Dict[str, InstitutionalAffiliation] = {}

    def _add_inst(inst: Mapping[str, Any]) -> None:
        name = scrub_pii_text(str(inst.get("display_name") or "").strip())
        if not name:
            return
        oid = str(inst.get("id") or "").strip()
        ror = str(inst.get("ror") or "").strip()
        country = str(inst.get("country_code") or "").strip().upper()
        inst_type = str(inst.get("type") or "").strip().lower()
        key = oid or ror or name.lower()
        if key not in seen:
            seen[key] = InstitutionalAffiliation(
                institution_name=name,
                openalex_id=oid,
                ror_id=ror,
                country_code=country,
                institution_type=inst_type,
            )

    raw_insts = item.get("institutions") or []
    if isinstance(raw_insts, list):
        for inst in raw_insts:
            if isinstance(inst, Mapping):
                _add_inst(inst)

    raw_authorships = item.get("authorships") or []
    if isinstance(raw_authorships, list):
        for auth in raw_authorships:
            if not isinstance(auth, Mapping):
                continue
            for inst in auth.get("institutions") or []:
                if isinstance(inst, Mapping):
                    _add_inst(inst)

    return list(seen.values())


def normalize_openalex_work_item(item: Mapping[str, Any]) -> Optional[ScholarlyWorkSignal]:
    """Normalize a single OpenAlex Work JSON object into a Zero-PII ScholarlyWorkSignal."""
    if not isinstance(item, Mapping):
        return None
    openalex_id = str(item.get("id") or "").strip()
    title = scrub_pii_text(
        str(item.get("title") or item.get("display_name") or "").strip()
    )
    if not title and not openalex_id:
        return None

    doi = normalize_doi(str(item.get("doi") or ""))
    if not doi and isinstance(item.get("ids"), Mapping):
        doi = normalize_doi(str(item["ids"].get("doi") or ""))
    doi_url = f"https://doi.org/{doi}" if doi else ""

    pub_year = _safe_int(item.get("publication_year"))
    pub_date = str(item.get("publication_date") or "").strip()
    if not pub_year and len(pub_date) >= 4 and pub_date[:4].isdigit():
        pub_year = int(pub_date[:4])

    citation_count = max(0, _safe_int(item.get("cited_by_count"), 0) or 0)
    fwci = _safe_float(item.get("fwci"))
    if fwci is not None:
        fwci = round(fwci, 4)

    cnp = item.get("citation_normalized_percentile") or {}
    percentile: Optional[float] = None
    top_1 = False
    top_10 = False
    if isinstance(cnp, Mapping):
        raw_pct = _safe_float(cnp.get("value"))
        if raw_pct is not None:
            percentile = round(raw_pct * 100.0 if raw_pct <= 1.0 else raw_pct, 2)
        top_1 = bool(cnp.get("is_in_top_1_percent", False))
        top_10 = bool(cnp.get("is_in_top_10_percent", False))

    oa = item.get("open_access") or {}
    is_oa = bool(oa.get("is_oa", False)) if isinstance(oa, Mapping) else False
    oa_status = (
        str(oa.get("oa_status") or ("oa" if is_oa else "closed")).strip().lower()
        if isinstance(oa, Mapping)
        else "closed"
    )
    oa_pdf_url = _extract_openalex_pdf_url(item)

    primary_loc = item.get("primary_location") or {}
    landing_page = ""
    venue_name = ""
    publisher = ""
    if isinstance(primary_loc, Mapping):
        landing_page = str(primary_loc.get("landing_page_url") or "").strip()
        src = primary_loc.get("source") or {}
        if isinstance(src, Mapping):
            venue_name = scrub_pii_text(str(src.get("display_name") or "").strip())
            publisher = scrub_pii_text(
                str(src.get("host_organization_name") or "").strip()
            )
    if not landing_page:
        landing_page = doi_url or openalex_id

    topic_obj = item.get("primary_topic") or {}
    primary_topic = ""
    topic_field = ""
    topic_domain = ""
    if isinstance(topic_obj, Mapping):
        primary_topic = scrub_pii_text(str(topic_obj.get("display_name") or "").strip())
        fld = topic_obj.get("field") or {}
        if isinstance(fld, Mapping):
            topic_field = scrub_pii_text(str(fld.get("display_name") or "").strip())
        dom = topic_obj.get("domain") or {}
        if isinstance(dom, Mapping):
            topic_domain = scrub_pii_text(str(dom.get("display_name") or "").strip())

    funder_grants = _extract_openalex_funders(item)
    funder_names = [fg.funder_name for fg in funder_grants]
    award_ids: List[str] = []
    for fg in funder_grants:
        for aw in fg.award_ids:
            if aw not in award_ids:
                award_ids.append(aw)

    institutions = _extract_openalex_institutions(item)
    inst_names = [inst.institution_name for inst in institutions]
    countries: List[str] = []
    for inst in institutions:
        if inst.country_code and inst.country_code not in countries:
            countries.append(inst.country_code)

    authorships = item.get("authorships") or []
    author_count = len(authorships) if isinstance(authorships, list) else 0

    record_id = doi or openalex_id or title[:80]

    return ScholarlyWorkSignal(
        record_id=record_id,
        doi=doi,
        doi_url=doi_url,
        openalex_id=openalex_id,
        title=title or record_id,
        publication_year=pub_year,
        publication_date=pub_date,
        work_type=str(item.get("type") or "article").strip().lower(),
        venue_name=venue_name,
        publisher=publisher,
        language=str(item.get("language") or "").strip().lower(),
        citation_count=citation_count,
        fwci=fwci,
        citation_percentile=percentile,
        is_in_top_1_percent=top_1,
        is_in_top_10_percent=top_10,
        is_open_access=is_oa or bool(oa_pdf_url),
        oa_status=oa_status,
        open_access_pdf_url=oa_pdf_url,
        landing_page_url=landing_page,
        primary_topic=primary_topic,
        topic_field=topic_field,
        topic_domain=topic_domain,
        author_count=author_count,
        funder_grants=funder_grants,
        funder_names=funder_names,
        award_ids=award_ids,
        has_funder_grants=bool(funder_grants),
        institutional_affiliations=institutions,
        institution_names=inst_names,
        affiliation_countries=countries,
        source_feeds=["openalex"],
    )


def normalize_openalex_works(payload: Mapping[str, Any]) -> List[ScholarlyWorkSignal]:
    """Normalize either an OpenAlex /works list response or single /works/{doi} object."""
    if not isinstance(payload, Mapping):
        return []
    if isinstance(payload.get("results"), list):
        items = payload["results"]
    elif payload.get("id") or payload.get("title"):
        items = [payload]
    else:
        items = []

    signals: List[ScholarlyWorkSignal] = []
    for item in items:
        norm = normalize_openalex_work_item(item)
        if norm is not None:
            signals.append(norm)
    return signals


def _extract_crossref_year_and_date(item: Mapping[str, Any]) -> Tuple[Optional[int], str]:
    for key in ("published-online", "published-print", "issued", "published", "created"):
        block = item.get(key)
        if not isinstance(block, Mapping):
            continue
        date_parts = block.get("date-parts")
        if isinstance(date_parts, list) and date_parts and isinstance(date_parts[0], list):
            parts = date_parts[0]
            if parts and isinstance(parts[0], int):
                year = parts[0]
                month = parts[1] if len(parts) > 1 and isinstance(parts[1], int) else None
                day = parts[2] if len(parts) > 2 and isinstance(parts[2], int) else None
                if month and day:
                    return year, f"{year:04d}-{month:02d}-{day:02d}"
                if month:
                    return year, f"{year:04d}-{month:02d}"
                return year, f"{year:04d}"
    return None, ""


def normalize_crossref_work_item(item: Mapping[str, Any]) -> Optional[ScholarlyWorkSignal]:
    """Normalize a single Crossref Work JSON object into a Zero-PII ScholarlyWorkSignal."""
    if not isinstance(item, Mapping):
        return None
    doi = normalize_doi(str(item.get("DOI") or ""))
    titles = item.get("title")
    raw_title = ""
    if isinstance(titles, list) and titles:
        raw_title = str(titles[0] or "")
    elif isinstance(titles, str):
        raw_title = titles
    title = scrub_pii_text(raw_title.strip())
    if not title and not doi:
        return None

    doi_url = f"https://doi.org/{doi}" if doi else str(item.get("URL") or "").strip()
    pub_year, pub_date = _extract_crossref_year_and_date(item)
    citations = max(0, _safe_int(item.get("is-referenced-by-count"), 0) or 0)

    container_list = item.get("container-title") or []
    venue_name = ""
    if isinstance(container_list, list) and container_list:
        venue_name = scrub_pii_text(str(container_list[0] or "").strip())
    publisher = scrub_pii_text(str(item.get("publisher") or "").strip())

    oa_pdf_url = ""
    for link in item.get("link") or []:
        if not isinstance(link, Mapping):
            continue
        url = str(link.get("URL") or "").strip()
        ctype = str(link.get("content-type") or "").lower()
        if url.startswith("http") and ("pdf" in ctype or url.lower().endswith(".pdf")):
            oa_pdf_url = url
            break

    is_oa = False
    for lic in item.get("license") or []:
        if isinstance(lic, Mapping):
            lic_url = str(lic.get("URL") or "").lower()
            if "creativecommons.org" in lic_url:
                is_oa = True
                break

    funder_grants: List[FunderGrant] = []
    funder_by_key: Dict[str, FunderGrant] = {}
    for f in item.get("funder") or []:
        if not isinstance(f, Mapping):
            continue
        fname = scrub_pii_text(str(f.get("name") or "").strip())
        fdoi = normalize_doi(str(f.get("DOI") or ""))
        if not fname and not fdoi:
            continue
        awards_raw = f.get("award") or []
        awards: List[str] = []
        if isinstance(awards_raw, list):
            for aw in awards_raw:
                cleaned_aw = scrub_pii_text(str(aw or "").strip())
                if cleaned_aw and cleaned_aw not in awards:
                    awards.append(cleaned_aw)
        key = fdoi or fname.lower()
        if key not in funder_by_key:
            funder_by_key[key] = FunderGrant(
                funder_name=fname or fdoi,
                funder_doi=fdoi,
                award_ids=awards,
            )
            funder_grants.append(funder_by_key[key])
        else:
            for aw in awards:
                if aw not in funder_by_key[key].award_ids:
                    funder_by_key[key].award_ids.append(aw)

    funder_names = [fg.funder_name for fg in funder_grants]
    award_ids: List[str] = []
    for fg in funder_grants:
        for aw in fg.award_ids:
            if aw not in award_ids:
                award_ids.append(aw)

    institutions: List[InstitutionalAffiliation] = []
    inst_seen: Dict[str, InstitutionalAffiliation] = {}
    authors = item.get("author") or []
    author_count = len(authors) if isinstance(authors, list) else 0
    if isinstance(authors, list):
        for auth in authors:
            if not isinstance(auth, Mapping):
                continue
            for aff in auth.get("affiliation") or []:
                if not isinstance(aff, Mapping):
                    continue
                inst_name = scrub_pii_text(str(aff.get("name") or "").strip())
                if not inst_name:
                    continue
                ror_id = ""
                for id_obj in aff.get("id") or []:
                    if isinstance(id_obj, Mapping) and str(id_obj.get("id-type") or "").upper() == "ROR":
                        ror_id = str(id_obj.get("id") or "").strip()
                        break
                key = ror_id or inst_name.lower()
                if key not in inst_seen:
                    inst_obj = InstitutionalAffiliation(
                        institution_name=inst_name,
                        ror_id=ror_id,
                    )
                    inst_seen[key] = inst_obj
                    institutions.append(inst_obj)

    subjects = item.get("subject") or []
    primary_topic = (
        scrub_pii_text(str(subjects[0] or "").strip())
        if isinstance(subjects, list) and subjects
        else ""
    )

    return ScholarlyWorkSignal(
        record_id=doi or title[:80],
        doi=doi,
        doi_url=doi_url,
        openalex_id="",
        title=title or doi,
        publication_year=pub_year,
        publication_date=pub_date,
        work_type=str(item.get("type") or "journal-article").strip().lower(),
        venue_name=venue_name,
        publisher=publisher,
        language=str(item.get("language") or "").strip().lower(),
        citation_count=citations,
        crossref_citation_count=citations,
        is_open_access=is_oa,
        oa_status="green_or_cc" if is_oa else ("pdf_link" if oa_pdf_url else "closed"),
        open_access_pdf_url=oa_pdf_url,
        landing_page_url=doi_url,
        primary_topic=primary_topic,
        author_count=author_count,
        funder_grants=funder_grants,
        funder_names=funder_names,
        award_ids=award_ids,
        has_funder_grants=bool(funder_grants),
        institutional_affiliations=institutions,
        institution_names=[i.institution_name for i in institutions],
        affiliation_countries=[],
        source_feeds=["crossref"],
    )


def normalize_crossref_works(payload: Mapping[str, Any]) -> List[ScholarlyWorkSignal]:
    """Normalize either a Crossref /works list response or /works/{doi} single work."""
    if not isinstance(payload, Mapping):
        return []
    msg = payload.get("message")
    if not isinstance(msg, Mapping):
        return []
    if isinstance(msg.get("items"), list):
        items = msg["items"]
    elif msg.get("DOI") or msg.get("title"):
        items = [msg]
    else:
        items = []

    signals: List[ScholarlyWorkSignal] = []
    for item in items:
        norm = normalize_crossref_work_item(item)
        if norm is not None:
            signals.append(norm)
    return signals


def merge_canonical_doi_works(
    openalex_works: List[ScholarlyWorkSignal],
    crossref_works: List[ScholarlyWorkSignal],
) -> List[ScholarlyWorkSignal]:
    """Merge matching canonical DOIs across OpenAlex and Crossref without losing metadata."""
    by_doi: Dict[str, ScholarlyWorkSignal] = {}
    passthrough: List[ScholarlyWorkSignal] = []

    for work in openalex_works:
        if work.doi:
            by_doi[work.doi] = work
        else:
            passthrough.append(work)

    for cr in crossref_works:
        if not cr.doi or cr.doi not in by_doi:
            if cr.doi:
                by_doi[cr.doi] = cr
            else:
                passthrough.append(cr)
            continue

        oa = by_doi[cr.doi]
        oa.crossref_citation_count = cr.citation_count
        if cr.citation_count > oa.citation_count:
            oa.citation_count = cr.citation_count
        if not oa.publisher and cr.publisher:
            oa.publisher = cr.publisher
        if not oa.venue_name and cr.venue_name:
            oa.venue_name = cr.venue_name
        if not oa.open_access_pdf_url and cr.open_access_pdf_url:
            oa.open_access_pdf_url = cr.open_access_pdf_url
            oa.is_open_access = True
        if not oa.primary_topic and cr.primary_topic:
            oa.primary_topic = cr.primary_topic
        if oa.author_count == 0 and cr.author_count > 0:
            oa.author_count = cr.author_count

        # Merge Crossref funder grants & award numbers
        existing_funders = {fg.funder_name.lower(): fg for fg in oa.funder_grants}
        for cr_fg in cr.funder_grants:
            key = cr_fg.funder_name.lower()
            if key not in existing_funders:
                oa.funder_grants.append(cr_fg)
                existing_funders[key] = cr_fg
                if cr_fg.funder_name not in oa.funder_names:
                    oa.funder_names.append(cr_fg.funder_name)
            else:
                target = existing_funders[key]
                if not target.funder_doi and cr_fg.funder_doi:
                    target.funder_doi = cr_fg.funder_doi
                for aw in cr_fg.award_ids:
                    if aw not in target.award_ids:
                        target.award_ids.append(aw)
            for aw in cr_fg.award_ids:
                if aw not in oa.award_ids:
                    oa.award_ids.append(aw)
        oa.has_funder_grants = bool(oa.funder_grants)

        # Merge institutional affiliations if OpenAlex lacked any
        existing_inst_keys = {
            (i.ror_id or i.institution_name.lower()) for i in oa.institutional_affiliations
        }
        for cr_inst in cr.institutional_affiliations:
            ikey = cr_inst.ror_id or cr_inst.institution_name.lower()
            if ikey not in existing_inst_keys:
                oa.institutional_affiliations.append(cr_inst)
                existing_inst_keys.add(ikey)
                if cr_inst.institution_name not in oa.institution_names:
                    oa.institution_names.append(cr_inst.institution_name)

        if "crossref" not in oa.source_feeds:
            oa.source_feeds.append("crossref")

    return list(by_doi.values()) + passthrough


def normalize_openalex_entities(
    entity_type: str, payload: Mapping[str, Any]
) -> List[ScholarlyEntitySignal]:
    """Normalize OpenAlex /authors, /institutions, or /funders into Zero-PII entity signals."""
    if not isinstance(payload, Mapping):
        return []
    results = payload.get("results")
    if not isinstance(results, list):
        if payload.get("id") and payload.get("display_name"):
            results = [payload]
        else:
            return []

    entities: List[ScholarlyEntitySignal] = []
    for item in results:
        if not isinstance(item, Mapping):
            continue
        oid = str(item.get("id") or "").strip()
        name = scrub_pii_text(str(item.get("display_name") or "").strip())
        if not oid and not name:
            continue

        ids = item.get("ids") if isinstance(item.get("ids"), Mapping) else {}
        stats = (
            item.get("summary_stats")
            if isinstance(item.get("summary_stats"), Mapping)
            else {}
        )
        ror_id = str(item.get("ror") or ids.get("ror") or "").strip()
        orcid = str(item.get("orcid") or ids.get("orcid") or "").strip()
        crossref_id = str(ids.get("crossref") or "").strip()
        funder_doi = normalize_doi(str(ids.get("doi") or ""))

        insts: List[InstitutionalAffiliation] = []
        inst_seen: Dict[str, InstitutionalAffiliation] = {}
        if entity_type == "authors":
            for raw_inst in item.get("last_known_institutions") or []:
                if not isinstance(raw_inst, Mapping):
                    continue
                iname = scrub_pii_text(str(raw_inst.get("display_name") or "").strip())
                if not iname:
                    continue
                ioid = str(raw_inst.get("id") or "").strip()
                iror = str(raw_inst.get("ror") or "").strip()
                key = ioid or iror or iname.lower()
                if key not in inst_seen:
                    obj = InstitutionalAffiliation(
                        institution_name=iname,
                        openalex_id=ioid,
                        ror_id=iror,
                        country_code=str(raw_inst.get("country_code") or "").upper(),
                        institution_type=str(raw_inst.get("type") or "").lower(),
                    )
                    inst_seen[key] = obj
                    insts.append(obj)
        elif entity_type == "institutions":
            insts.append(
                InstitutionalAffiliation(
                    institution_name=name,
                    openalex_id=oid,
                    ror_id=ror_id,
                    country_code=str(item.get("country_code") or "").upper(),
                    institution_type=str(item.get("type") or "").lower(),
                )
            )

        topics = item.get("topics") or []
        primary_topic = ""
        if isinstance(topics, list) and topics and isinstance(topics[0], Mapping):
            primary_topic = scrub_pii_text(
                str(topics[0].get("display_name") or "").strip()
            )

        entities.append(
            ScholarlyEntitySignal(
                entity_type=entity_type,
                openalex_id=oid,
                display_name=name,
                country_code=str(item.get("country_code") or "").strip().upper(),
                ror_id=ror_id,
                orcid=orcid,
                crossref_funder_id=crossref_id,
                funder_doi=funder_doi,
                homepage_url=str(item.get("homepage_url") or "").strip(),
                description=scrub_pii_text(str(item.get("description") or "").strip()),
                works_count=max(0, _safe_int(item.get("works_count"), 0) or 0),
                cited_by_count=max(0, _safe_int(item.get("cited_by_count"), 0) or 0),
                awards_count=max(0, _safe_int(item.get("awards_count"), 0) or 0),
                h_index=_safe_int(stats.get("h_index")),
                i10_index=_safe_int(stats.get("i10_index")),
                two_yr_mean_citedness=(
                    round(_safe_float(stats.get("2yr_mean_citedness"), 0.0) or 0.0, 2)
                    if stats.get("2yr_mean_citedness") is not None
                    else None
                ),
                primary_topic=primary_topic,
                institutional_affiliations=insts,
                institution_names=[i.institution_name for i in insts],
            )
        )
    return entities


def get_supported_sources_catalog() -> Dict[str, Any]:
    """Return metadata describing official OpenAlex & Crossref endpoints and Zero-PII controls."""
    return {
        "official_apis": [
            {
                "id": "openalex",
                "name": "OpenAlex Official Public REST API",
                "base_url": OPENALEX_API_BASE,
                "endpoints": [
                    "https://api.openalex.org/works",
                    "https://api.openalex.org/authors",
                    "https://api.openalex.org/institutions",
                    "https://api.openalex.org/funders",
                ],
                "auth_required": False,
                "polite_pool": "mailto query parameter + descriptive User-Agent",
            },
            {
                "id": "crossref",
                "name": "Crossref Official Public REST API",
                "base_url": CROSSREF_API_BASE,
                "endpoints": ["https://api.crossref.org/works"],
                "auth_required": False,
                "polite_pool": "mailto query parameter + descriptive User-Agent",
            },
        ],
        "ssrf_allowlist": {
            "scheme": "https",
            "port": 443,
            "allowed_hosts": sorted(ALLOWED_SCHOLARLY_PATH_PREFIXES.keys()),
            "allowed_path_prefixes": {
                k: list(v) for k, v in ALLOWED_SCHOLARLY_PATH_PREFIXES.items()
            },
            "max_response_bytes": 32 * 1024 * 1024,
            "dns_pinning": True,
        },
        "zero_pii_policy": {
            "strips_personal_emails_and_phones": True,
            "emits_only_public_scholarly_institutional_metadata": True,
        },
        "impact_scoring_pillars": {
            "citation_velocity_and_volume": "0-40 pts",
            "fwci_and_percentile": "0-30 pts",
            "open_access_and_funder_backing": "0-20 pts",
            "cross_source_verification_and_completeness": "0-10 pts",
        },
    }
