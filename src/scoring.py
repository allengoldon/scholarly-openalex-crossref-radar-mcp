"""Citation velocity, FWCI/percentile impact scoring, filtering, and brief generation."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Mapping, Optional

from src.models import RadarConfig, ScholarlyEntitySignal, ScholarlyWorkSignal


def compute_citations_per_year_velocity(
    citation_count: int,
    publication_year: Optional[int],
    reference_year: int,
) -> float:
    """Compute average citations accrued per year since publication."""
    if citation_count <= 0:
        return 0.0
    if publication_year is None or publication_year <= 0 or publication_year > reference_year:
        return round(float(citation_count), 2)
    years_elapsed = max(1, reference_year - publication_year + 1)
    return round(citation_count / float(years_elapsed), 2)


def _assign_impact_tier(score: float) -> str:
    if score >= 80.0:
        return "SEMINAL"
    if score >= 60.0:
        return "HIGH_IMPACT"
    if score >= 40.0:
        return "EMERGING"
    return "STANDARD"


def score_work_signal(
    signal: ScholarlyWorkSignal,
    reference_year: int = 2026,
) -> ScholarlyWorkSignal:
    """Compute citation velocity and 0-100 Scholarly Impact Score for a work."""
    velocity = compute_citations_per_year_velocity(
        signal.citation_count, signal.publication_year, reference_year
    )
    signal.citations_per_year_velocity = velocity

    # 1. Citation Velocity & Volume (0-40 pts)
    vel_pts = min(25.0, (math.log10(1.0 + velocity) / 4.0) * 25.0)
    vol_pts = min(15.0, (math.log10(1.0 + signal.citation_count) / 5.0) * 15.0)
    citation_pts = round(vel_pts + vol_pts, 2)

    # 2. FWCI & Citation Percentile Impact (0-30 pts)
    fwci_pts = 0.0
    if signal.fwci is not None and signal.fwci > 0:
        if signal.fwci >= 10.0:
            fwci_pts = 15.0
        else:
            fwci_pts = min(15.0, (math.log1p(signal.fwci) / math.log1p(10.0)) * 15.0)

    pct_pts = 0.0
    if signal.citation_percentile is not None and signal.citation_percentile > 0:
        pct_norm = min(1.0, max(0.0, signal.citation_percentile / 100.0))
        pct_pts = pct_norm * 15.0
    elif signal.is_in_top_1_percent:
        pct_pts = 15.0
    elif signal.is_in_top_10_percent:
        pct_pts = 13.5

    field_impact_pts = round(fwci_pts + pct_pts, 2)

    # 3. Open Access & Funder Backing (0-20 pts)
    oa_pts = 7.0 if signal.open_access_pdf_url else (4.0 if signal.is_open_access else 0.0)
    funder_pts = 8.0 if signal.has_funder_grants else 0.0
    inst_pts = 5.0 if signal.institutional_affiliations else 0.0
    access_funder_pts = round(oa_pts + funder_pts + inst_pts, 2)

    # 4. Cross-Source Verification & Completeness (0-10 pts)
    cross_verified_pts = 5.0 if len(signal.source_feeds) >= 2 else 2.0
    doi_pts = 2.0 if signal.doi else 0.0
    topic_pts = 2.0 if signal.primary_topic else 0.0
    year_pts = 1.0 if signal.publication_year else 0.0
    verification_pts = round(cross_verified_pts + doi_pts + topic_pts + year_pts, 2)

    total_score = round(
        min(
            100.0,
            citation_pts + field_impact_pts + access_funder_pts + verification_pts,
        ),
        2,
    )
    signal.impact_score = total_score
    signal.impact_tier = _assign_impact_tier(total_score)
    signal.score_breakdown = {
        "citation_velocity_volume": citation_pts,
        "fwci_percentile_impact": field_impact_pts,
        "open_access_and_funders": access_funder_pts,
        "verification_completeness": verification_pts,
    }
    return signal


def score_entity_signal(entity: ScholarlyEntitySignal) -> ScholarlyEntitySignal:
    """Compute 0-100 Scholarly Reach & Impact Score for an author/institution/funder."""
    works_pts = min(25.0, (math.log10(1.0 + entity.works_count) / 6.0) * 25.0)
    cites_pts = min(35.0, (math.log10(1.0 + entity.cited_by_count) / 8.0) * 35.0)
    h_pts = (
        min(25.0, (math.log10(1.0 + entity.h_index) / 3.2) * 25.0)
        if entity.h_index is not None and entity.h_index > 0
        else 0.0
    )
    meta_pts = 0.0
    if entity.ror_id or entity.orcid or entity.funder_doi:
        meta_pts += 8.0
    if entity.two_yr_mean_citedness is not None and entity.two_yr_mean_citedness > 0:
        meta_pts += min(7.0, entity.two_yr_mean_citedness / 4.0)

    total = round(min(100.0, works_pts + cites_pts + h_pts + meta_pts), 2)
    entity.impact_score = total
    entity.impact_tier = _assign_impact_tier(total)
    return entity


def filter_and_sort_works(
    signals: List[ScholarlyWorkSignal], config: RadarConfig
) -> List[ScholarlyWorkSignal]:
    """Apply post-merge filters and sort scholarly works."""
    filtered: List[ScholarlyWorkSignal] = []
    for sig in signals:
        if config.min_year > 0 and (
            sig.publication_year is None or sig.publication_year < config.min_year
        ):
            continue
        if config.max_year > 0 and (
            sig.publication_year is None or sig.publication_year > config.max_year
        ):
            continue
        if sig.citation_count < config.min_citations:
            continue
        if config.open_access_only and not (
            sig.is_open_access or sig.open_access_pdf_url
        ):
            continue
        if config.has_funder_only and not sig.has_funder_grants:
            continue
        filtered.append(sig)

    if config.sort_by == "citation_velocity_desc":
        filtered.sort(
            key=lambda s: (-s.citations_per_year_velocity, -s.citation_count, s.title.lower())
        )
    elif config.sort_by == "citations_desc":
        filtered.sort(
            key=lambda s: (-s.citation_count, -s.citations_per_year_velocity, s.title.lower())
        )
    elif config.sort_by == "fwci_desc":
        filtered.sort(
            key=lambda s: (
                -(s.fwci if s.fwci is not None else -1.0),
                -s.impact_score,
                s.title.lower(),
            )
        )
    elif config.sort_by == "year_desc":
        filtered.sort(
            key=lambda s: (
                -(s.publication_year if s.publication_year is not None else 0),
                -s.impact_score,
                s.title.lower(),
            )
        )
    else:
        filtered.sort(
            key=lambda s: (
                -s.impact_score,
                -s.citations_per_year_velocity,
                -s.citation_count,
                s.title.lower(),
            )
        )
    return filtered


def filter_and_sort_entities(
    entities: List[ScholarlyEntitySignal], config: RadarConfig
) -> List[ScholarlyEntitySignal]:
    """Filter and sort OpenAlex entity records."""
    filtered = [e for e in entities if e.cited_by_count >= config.min_citations]
    if config.sort_by == "citations_desc":
        filtered.sort(key=lambda e: (-e.cited_by_count, -e.works_count, e.display_name.lower()))
    else:
        filtered.sort(key=lambda e: (-e.impact_score, -e.cited_by_count, e.display_name.lower()))
    return filtered


def render_scholarly_brief_markdown(
    *,
    run_timestamp: str,
    config: RadarConfig,
    works: List[ScholarlyWorkSignal],
    entities: List[ScholarlyEntitySignal],
    entity_context: Mapping[str, List[ScholarlyEntitySignal]],
    feeds_status: Mapping[str, Any],
    total_raw_scanned: int,
    total_matched_filters: int,
    billing: Mapping[str, Any],
    warnings: List[str],
) -> str:
    """Render SCHOLARLY_RESEARCH_BRIEF.md executive research intelligence brief."""
    lines: List[str] = [
        "# SCHOLARLY_RESEARCH_BRIEF.md",
        "",
        f"**Generated:** `{run_timestamp}` | **Mode:** `{config.entity_type}` | "
        f"**Query:** `{config.doi or config.query or 'entity_lookup'}`",
        "",
        "## Executive Summary",
        "",
        f"- **Official Sources Queried:** {', '.join(f'`{s}`' for s in feeds_status.keys()) or 'None'}",
        f"- **Records Scanned / Matched / Emitted:** `{total_raw_scanned}` scanned -> "
        f"`{total_matched_filters}` matched -> `{len(works) if config.entity_type == 'works' else len(entities)}` emitted",
    ]

    if config.entity_type == "works" and works:
        oa_count = sum(1 for w in works if w.is_open_access or w.open_access_pdf_url)
        funded_count = sum(1 for w in works if w.has_funder_grants)
        avg_vel = round(
            sum(w.citations_per_year_velocity for w in works) / len(works), 2
        )
        top_work = works[0]
        lines.extend(
            [
                f"- **Top Impact Work:** `{top_work.title}` (`{top_work.doi or top_work.openalex_id}`, "
                f"Impact `{top_work.impact_score}/100`, `{top_work.citation_count:,}` citations, "
                f"`{top_work.citations_per_year_velocity:,.1f}/yr`)",
                f"- **Open-Access Coverage:** `{oa_count}/{len(works)}` works | "
                f"**Funder-Backed:** `{funded_count}/{len(works)}` works | "
                f"**Mean Velocity:** `{avg_vel:,.2f}` citations/yr",
            ]
        )

    lines.extend(
        [
            f"- **Zero-PII & SSRF Controls:** DNS-pinned HTTPS allowlist (`api.openalex.org`, `api.crossref.org`), "
            f"32 MiB bounded reads, personal emails/phones scrubbed.",
            f"- **PPE Billing Total:** `${billing.get('total_usd', 0.0):.4f}` USD",
            "",
        ]
    )

    if config.entity_type == "works":
        lines.extend(
            [
                "## Normalized Scholarly Works & Impact Matrix",
                "",
                "| DOI | Title | Year | Citations | Vel/Yr | FWCI | Pct | OA PDF | Topic | Funders | Institutions | Score |",
                "| --- | --- | ---: | ---: | ---: | ---: | ---: | --- | --- | --- | --- | ---: |",
            ]
        )
        if not works:
            lines.append("| — | No matching works found | — | 0 | 0.0 | — | — | — | — | — | — | 0.0 |")
        for w in works:
            doi_cell = f"`{w.doi}`" if w.doi else (f"`{w.openalex_id}`" if w.openalex_id else "—")
            short_title = (w.title[:58] + "...") if len(w.title) > 61 else w.title
            short_title = short_title.replace("|", "/")
            yr = str(w.publication_year or "—")
            fwci_str = f"{w.fwci:.2f}" if w.fwci is not None else "—"
            pct_str = f"{w.citation_percentile:.1f}%" if w.citation_percentile is not None else "—"
            oa_cell = f"[PDF]({w.open_access_pdf_url})" if w.open_access_pdf_url else ("OA" if w.is_open_access else "Closed")
            topic_cell = (w.primary_topic[:28] or "—").replace("|", "/")
            funder_cell = (", ".join(w.funder_names[:2]) or "—").replace("|", "/")
            inst_cell = (", ".join(w.institution_names[:2]) or "—").replace("|", "/")
            lines.append(
                f"| {doi_cell} | {short_title} | {yr} | {w.citation_count:,} | "
                f"{w.citations_per_year_velocity:,.1f} | {fwci_str} | {pct_str} | "
                f"{oa_cell} | {topic_cell} | {funder_cell} | {inst_cell} | "
                f"**{w.impact_score:.1f}** ({w.impact_tier}) |"
            )

        # Top Funders & Institutions summary
        funder_counts: Dict[str, int] = {}
        inst_counts: Dict[str, int] = {}
        for w in works:
            for fn in w.funder_names:
                funder_counts[fn] = funder_counts.get(fn, 0) + 1
            for inst in w.institution_names:
                inst_counts[inst] = inst_counts.get(inst, 0) + 1

        if funder_counts:
            lines.extend(["", "## Top Funder Grants Observed", ""])
            for fn, cnt in sorted(funder_counts.items(), key=lambda kv: (-kv[1], kv[0]))[:10]:
                lines.append(f"- **{fn}**: `{cnt}` work(s)")

        if inst_counts:
            lines.extend(["", "## Top Institutional Affiliations Observed (Public Metadata)", ""])
            for inst, cnt in sorted(inst_counts.items(), key=lambda kv: (-kv[1], kv[0]))[:10]:
                lines.append(f"- **{inst}**: `{cnt}` work(s)")

    else:
        lines.extend(
            [
                f"## Normalized OpenAlex `{config.entity_type}` Directory",
                "",
                "| OpenAlex ID | Name | Country | Works | Citations | H-Index | Topic / Description | Score |",
                "| --- | --- | --- | ---: | ---: | ---: | --- | ---: |",
            ]
        )
        for ent in entities:
            oid = ent.openalex_id.rsplit("/", 1)[-1]
            h_str = str(ent.h_index) if ent.h_index is not None else "—"
            desc = (ent.primary_topic or ent.description or "—")[:45].replace("|", "/")
            lines.append(
                f"| `{oid}` | {ent.display_name.replace('|', '/')} | {ent.country_code or '—'} | "
                f"{ent.works_count:,} | {ent.cited_by_count:,} | {h_str} | {desc} | **{ent.impact_score:.1f}** |"
            )

    if entity_context:
        lines.extend(["", "## Enriched OpenAlex Entity Context", ""])
        for etype, items in entity_context.items():
            if not items:
                continue
            lines.append(f"### {etype.capitalize()}")
            for ent in items[:5]:
                lines.append(
                    f"- **{ent.display_name}** (`{ent.openalex_id}`): "
                    f"`{ent.works_count:,}` works, `{ent.cited_by_count:,}` citations, "
                    f"country `{ent.country_code or 'N/A'}`, ROR `{ent.ror_id or 'N/A'}`"
                )

    if warnings:
        lines.extend(["", "## Diagnostics & Warnings", ""])
        for w_msg in warnings:
            lines.append(f"- {w_msg}")

    lines.append("")
    return "\n".join(lines)
