"""Apify Actor and local CLI / MCP entrypoint for Scholarly OpenAlex & Crossref Radar."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, Optional, Sequence

from src.engine import ScholarlyRadarEngine
from src.mcp_server import run_mcp_http, run_mcp_stdio
from src.models import (
    DEFAULT_POLITE_EMAIL,
    DEFAULT_SOURCES,
    SUPPORTED_ENTITY_TYPES,
    SUPPORTED_SORT_MODES,
    RadarConfig,
)


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="scholarly-openalex-crossref-radar-mcp",
        description=(
            "Query strictly official unauthenticated scholarly JSON APIs (OpenAlex /works, /authors, "
            "/institutions, /funders and Crossref /works) to normalize DOI, citations, citation velocity, "
            "FWCI/percentile impact score, open-access PDF URL, primary topic, funder grants, and "
            "Zero-PII institutional affiliations."
        ),
    )
    parser.add_argument(
        "--query",
        type=str,
        default="foundation models",
        help="Search query across scholarly works or entities.",
    )
    parser.add_argument(
        "--doi",
        type=str,
        default="",
        help="Optional exact DOI or doi.org URL to look up.",
    )
    parser.add_argument(
        "--entity-type",
        choices=SUPPORTED_ENTITY_TYPES,
        default="works",
        help="Target resource: works (OpenAlex + Crossref), authors, institutions, or funders.",
    )
    parser.add_argument(
        "--sources",
        type=str,
        default=",".join(DEFAULT_SOURCES),
        help="Comma-separated official scholarly APIs ('openalex,crossref').",
    )
    parser.add_argument(
        "--funder-query",
        type=str,
        default="",
        help="Optional funder name to enrich via OpenAlex /funders.",
    )
    parser.add_argument(
        "--institution-query",
        type=str,
        default="",
        help="Optional institution name to enrich via OpenAlex /institutions.",
    )
    parser.add_argument(
        "--author-query",
        type=str,
        default="",
        help="Optional scholar name to enrich via OpenAlex /authors (Zero-PII).",
    )
    parser.add_argument(
        "--min-year",
        type=int,
        default=0,
        help="Minimum publication year filter (0 = disabled).",
    )
    parser.add_argument(
        "--max-year",
        type=int,
        default=0,
        help="Maximum publication year filter (0 = disabled).",
    )
    parser.add_argument(
        "--min-citations",
        type=int,
        default=0,
        help="Minimum citation count threshold.",
    )
    parser.add_argument(
        "--open-access-only",
        action="store_true",
        help="Emit only open-access works.",
    )
    parser.add_argument(
        "--has-funder-only",
        action="store_true",
        help="Emit only works with funder/grant metadata.",
    )
    parser.add_argument(
        "--no-dedupe",
        action="store_true",
        help="Disable canonical DOI merging across OpenAlex and Crossref.",
    )
    parser.add_argument(
        "--sort-by",
        choices=SUPPORTED_SORT_MODES,
        default="impact_score_desc",
        help="Ranking sort order.",
    )
    parser.add_argument(
        "--max-results",
        type=int,
        default=20,
        help="Maximum normalized records emitted (1-100).",
    )
    parser.add_argument(
        "--polite-email",
        type=str,
        default=DEFAULT_POLITE_EMAIL,
        help="Polite mailto contact email sent in User-Agent & query string.",
    )
    parser.add_argument(
        "--user-agent",
        type=str,
        default="",
        help="Optional descriptive User-Agent header.",
    )
    parser.add_argument(
        "--max-budget-usd",
        type=float,
        default=None,
        help="Optional finite PPE budget cap in USD.",
    )
    parser.add_argument(
        "--format",
        choices=("json", "markdown"),
        default="json",
        help="Stdout format for local CLI execution.",
    )
    parser.add_argument(
        "--output-json",
        type=str,
        default=None,
        help="Optional file path to write the full JSON report.",
    )
    parser.add_argument(
        "--output-md",
        type=str,
        default=None,
        help="Optional file path to write SCHOLARLY_RESEARCH_BRIEF.md.",
    )
    parser.add_argument(
        "--mcp",
        action="store_true",
        help="Run as a JSON-RPC 2.0 stdio Model Context Protocol (MCP) server.",
    )
    parser.add_argument(
        "--mcp-http",
        action="store_true",
        help="Run as a Hosted JSON-RPC 2.0 HTTP MCP server (default 127.0.0.1:8080).",
    )
    parser.add_argument(
        "--http-host",
        type=str,
        default="127.0.0.1",
        help="Bind host for --mcp-http mode.",
    )
    parser.add_argument(
        "--http-port",
        type=int,
        default=8080,
        help="Bind port for --mcp-http mode.",
    )
    return parser


def _config_from_cli_args(args: argparse.Namespace) -> RadarConfig:
    raw: Dict[str, Any] = {
        "query": args.query,
        "doi": args.doi,
        "entity_type": args.entity_type,
        "sources": args.sources,
        "funder_query": args.funder_query,
        "institution_query": args.institution_query,
        "author_query": args.author_query,
        "min_year": args.min_year,
        "max_year": args.max_year,
        "min_citations": args.min_citations,
        "open_access_only": args.open_access_only,
        "has_funder_only": args.has_funder_only,
        "deduplicate_doi": not args.no_dedupe,
        "sort_by": args.sort_by,
        "max_results": args.max_results,
        "polite_email": args.polite_email,
        "user_agent": args.user_agent,
    }
    if args.max_budget_usd is not None:
        raw["max_budget_usd"] = args.max_budget_usd

    return RadarConfig.from_input(
        raw,
        env_max_charge_usd=os.environ.get("ACTOR_MAX_TOTAL_CHARGE_USD"),
        env_user_agent=os.environ.get("SCHOLARLY_RADAR_USER_AGENT"),
    )


def run_cli(
    argv: Optional[Sequence[str]] = None,
    engine: Optional[ScholarlyRadarEngine] = None,
) -> int:
    """Execute the standalone CLI, stdio MCP server, or HTTP MCP server."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.mcp:
        return run_mcp_stdio(engine=engine)
    if args.mcp_http:
        return run_mcp_http(host=args.http_host, port=args.http_port, engine=engine)

    config = _config_from_cli_args(args)
    active_engine = engine or ScholarlyRadarEngine()
    result = active_engine.run(config)
    summary = result.to_summary_dict()

    if args.output_json:
        out_json = Path(args.output_json)
        out_json.parent.mkdir(parents=True, exist_ok=True)
        out_json.write_text(
            json.dumps(summary, indent=2, ensure_ascii=True) + "\n",
            encoding="utf-8",
        )

    if args.output_md:
        out_md = Path(args.output_md)
        out_md.parent.mkdir(parents=True, exist_ok=True)
        out_md.write_text(result.markdown_brief, encoding="utf-8")

    if args.format == "markdown":
        sys.stdout.write(result.markdown_brief)
    else:
        sys.stdout.write(json.dumps(summary, indent=2, ensure_ascii=True) + "\n")
    sys.stdout.flush()
    return 0


async def run_apify_actor() -> None:
    """Run inside the Apify platform runtime (Batch Actor or Standby Hosted MCP)."""
    from apify import Actor  # type: ignore[import-not-found]

    async with Actor:
        if os.environ.get("APIFY_META_ORIGIN", "").strip().upper() == "STANDBY":
            standby_port = int(os.environ.get("ACTOR_STANDBY_PORT", "8080"))
            Actor.log.info(
                f"Starting Scholarly OpenAlex & Crossref Radar Hosted MCP HTTP server on 0.0.0.0:{standby_port}"
            )
            await asyncio.to_thread(
                run_mcp_http, "0.0.0.0", standby_port, ScholarlyRadarEngine()
            )
            return

        raw_input = await Actor.get_input() or {}
        config = RadarConfig.from_input(
            raw_input,
            env_max_charge_usd=os.environ.get("ACTOR_MAX_TOTAL_CHARGE_USD"),
            env_user_agent=os.environ.get("SCHOLARLY_RADAR_USER_AGENT"),
        )
        engine = ScholarlyRadarEngine()
        result = await asyncio.to_thread(engine.run, config)

        charge_fn = getattr(Actor, "charge", None)
        if callable(charge_fn):
            for event_name, count in result.billing.get("events", {}).items():
                if count > 0:
                    try:
                        await charge_fn(event_name=event_name, count=int(count))
                    except Exception as exc:  # pragma: no cover - platform SDK fallback
                        Actor.log.warning(
                            f"PPE charge warning for {event_name} x{count}: {exc}"
                        )

        dataset_items = result.dataset_items()
        if dataset_items:
            await Actor.push_data(dataset_items)

        await Actor.set_value("OUTPUT", result.to_summary_dict())
        await Actor.set_value(
            "SCHOLARLY_RESEARCH_BRIEF.md",
            result.markdown_brief,
            content_type="text/markdown",
        )
        Actor.log.info(
            f"Completed Scholarly OpenAlex & Crossref Radar run: scanned={result.total_raw_scanned}, "
            f"returned={result.total_returned}, total_usd={result.billing.get('total_usd')}"
        )


def _should_use_apify_runtime(argv: Sequence[str]) -> bool:
    if argv:
        return False
    if os.environ.get("APIFY_IS_AT_HOME", "").strip().lower() in ("1", "true", "yes"):
        return True
    try:
        import apify  # noqa: F401  # type: ignore[import-not-found]
    except ImportError:
        return False
    return bool(os.environ.get("APIFY_DEFAULT_KEY_VALUE_STORE_ID"))


def main(argv: Optional[Sequence[str]] = None) -> int:
    effective_argv = list(sys.argv[1:] if argv is None else argv)
    if _should_use_apify_runtime(effective_argv):
        asyncio.run(run_apify_actor())
        return 0
    return run_cli(effective_argv)


if __name__ == "__main__":
    raise SystemExit(main())
