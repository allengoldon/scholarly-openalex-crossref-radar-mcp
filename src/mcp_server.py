"""Hosted HTTP and JSON-RPC 2.0 stdio MCP Server for Scholarly OpenAlex & Crossref Radar."""

from __future__ import annotations

import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, IO, List, Mapping, Optional

from src import __version__
from src.billing import get_pricing_plan_dict
from src.engine import ScholarlyRadarEngine
from src.models import RadarConfig, parse_optional_budget_usd
from src.sources import get_supported_sources_catalog

MCP_PROTOCOL_VERSION: str = "2024-11-05"
PACKAGE_ROOT: Path = Path(__file__).resolve().parent.parent


def _load_pricing_plan() -> Dict[str, Any]:
    plan_path = PACKAGE_ROOT / ".actor" / "pay_per_event_plan.json"
    if plan_path.is_file():
        return json.loads(plan_path.read_text(encoding="utf-8"))
    return get_pricing_plan_dict()


TOOL_DEFINITIONS: List[Dict[str, Any]] = [
    {
        "name": "search_scholarly_papers",
        "description": (
            "Query official unauthenticated scholarly JSON APIs (OpenAlex /works and Crossref /works) "
            "with zero API keys, DNS-pinned HTTPS SSRF protection, and Zero-PII institutional scrubbing. "
            "Normalizes DOI, title, publication year, citation count, citations-per-year velocity, FWCI, "
            "citation percentile, 0-100 impact score, open-access PDF URL, primary topic, funder grants, "
            "and public institutional affiliations."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Research topic or keyword query (e.g., 'attention is all you need', 'CRISPR Cas9').",
                },
                "doi": {
                    "type": "string",
                    "description": "Optional exact DOI or doi.org URL to look up.",
                },
                "sources": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Official APIs to query: ['openalex', 'crossref'].",
                },
                "min_year": {"type": "integer", "default": 0},
                "max_year": {"type": "integer", "default": 0},
                "min_citations": {"type": "integer", "default": 0},
                "open_access_only": {"type": "boolean", "default": False},
                "has_funder_only": {"type": "boolean", "default": False},
                "deduplicate_doi": {"type": "boolean", "default": True},
                "sort_by": {
                    "type": "string",
                    "description": "impact_score_desc, citation_velocity_desc, citations_desc, fwci_desc, or year_desc.",
                    "default": "impact_score_desc",
                },
                "max_results": {"type": "integer", "default": 20},
                "max_budget_usd": {"type": "number"},
            },
        },
    },
    {
        "name": "lookup_doi_citation_funder",
        "description": (
            "Fetch cross-verified citation count, citations-per-year velocity, FWCI/percentile impact score, "
            "open-access PDF URL, primary topic, funder grant awards, and public institutional affiliations "
            "for a specific DOI across OpenAlex and Crossref."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "doi": {
                    "type": "string",
                    "description": "Canonical DOI or doi.org URL (e.g., '10.1136/archdischild-2016-310459').",
                },
                "sources": {"type": "array", "items": {"type": "string"}},
                "max_budget_usd": {"type": "number"},
            },
            "required": ["doi"],
        },
    },
    {
        "name": "search_openalex_entities",
        "description": (
            "Query official OpenAlex /authors, /institutions, or /funders directory endpoints for "
            "Zero-PII public scholarly metadata (works count, citations, h-index, ROR ID, ORCID, country code)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "entity_type": {
                    "type": "string",
                    "enum": ["authors", "institutions", "funders"],
                    "description": "OpenAlex directory endpoint to query.",
                },
                "query": {
                    "type": "string",
                    "description": "Name or keyword to search (e.g., 'National Science Foundation', 'MIT', 'Yoshua Bengio').",
                },
                "max_results": {"type": "integer", "default": 10},
                "min_citations": {"type": "integer", "default": 0},
                "max_budget_usd": {"type": "number"},
            },
            "required": ["entity_type", "query"],
        },
    },
    {
        "name": "get_scholarly_research_brief",
        "description": (
            "Generate SCHOLARLY_RESEARCH_BRIEF.md executive Markdown table ranking papers by 0-100 "
            "impact score, citation velocity, FWCI/percentile, open-access PDF links, funders, and institutions."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "doi": {"type": "string"},
                "sources": {"type": "array", "items": {"type": "string"}},
                "funder_query": {"type": "string"},
                "institution_query": {"type": "string"},
                "author_query": {"type": "string"},
                "min_year": {"type": "integer", "default": 0},
                "open_access_only": {"type": "boolean", "default": False},
                "has_funder_only": {"type": "boolean", "default": False},
                "sort_by": {"type": "string", "default": "impact_score_desc"},
                "max_results": {"type": "integer", "default": 15},
            },
        },
    },
    {
        "name": "list_scholarly_radar_sources",
        "description": (
            "List official OpenAlex & Crossref endpoints, DNS-pinned SSRF allowlist rules, "
            "Zero-PII controls, impact scoring pillars, and Apify Pay-Per-Event rates."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
]


RESOURCE_DEFINITIONS: List[Dict[str, Any]] = [
    {
        "uri": "scholarly-radar://sources",
        "name": "Official OpenAlex & Crossref Endpoints & SSRF/Zero-PII Controls",
        "description": "Allowlisted OpenAlex & Crossref endpoints, Zero-PII controls, and impact scoring rules.",
        "mimeType": "application/json",
    },
    {
        "uri": "scholarly-radar://pricing",
        "name": "Pay-Per-Event Pricing Plan",
        "description": "Apify Pay-Per-Event (PPE) event definitions and USD rates.",
        "mimeType": "application/json",
    },
]


class ScholarlyRadarMcpServer:
    """Stateless JSON-RPC 2.0 MCP Server wrapping ScholarlyRadarEngine (stdio + HTTP)."""

    def __init__(self, engine: Optional[ScholarlyRadarEngine] = None) -> None:
        self._engine = engine or ScholarlyRadarEngine()

    def handle_request(self, request: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
        if not isinstance(request, Mapping):
            return self._error(None, -32600, "Invalid Request: expected JSON object.")

        req_id = request.get("id")
        method = request.get("method")
        params = request.get("params") if isinstance(request.get("params"), Mapping) else {}

        if not isinstance(method, str) or not method:
            return self._error(req_id, -32600, "Invalid Request: missing method.")

        if method.startswith("notifications/"):
            return None

        if method == "initialize":
            return self._result(
                req_id,
                {
                    "protocolVersion": MCP_PROTOCOL_VERSION,
                    "capabilities": {
                        "tools": {"listChanged": False},
                        "resources": {"subscribe": False, "listChanged": False},
                    },
                    "serverInfo": {
                        "name": "scholarly-openalex-crossref-radar-mcp",
                        "version": __version__,
                    },
                },
            )

        if method == "ping":
            return self._result(req_id, {})

        if method == "tools/list":
            return self._result(req_id, {"tools": TOOL_DEFINITIONS})

        if method == "tools/call":
            return self._handle_tool_call(req_id, params)

        if method == "resources/list":
            return self._result(req_id, {"resources": RESOURCE_DEFINITIONS})

        if method == "resources/read":
            return self._handle_resource_read(req_id, params)

        return self._error(req_id, -32601, f"Method not found: {method}")

    def _handle_tool_call(
        self, req_id: Any, params: Mapping[str, Any]
    ) -> Dict[str, Any]:
        tool_name = str(params.get("name") or "").strip()
        arguments = params.get("arguments")
        if arguments is None:
            arguments = {}
        if not isinstance(arguments, Mapping):
            return self._error(req_id, -32602, "Tool arguments must be a JSON object.")

        env_ua = os.environ.get("SCHOLARLY_RADAR_USER_AGENT")

        if tool_name == "list_scholarly_radar_sources":
            return self._tool_ok(req_id, get_supported_sources_catalog())

        if tool_name == "search_scholarly_papers":
            config = RadarConfig.from_input(arguments, env_user_agent=env_ua)
            result = self._engine.run(config)
            return self._tool_ok(req_id, result.to_summary_dict())

        if tool_name == "lookup_doi_citation_funder":
            doi_val = str(arguments.get("doi") or "").strip()
            if not doi_val:
                return self._error(req_id, -32602, "Missing required argument: doi.")
            budget_usd = parse_optional_budget_usd(
                arguments.get("max_budget_usd", arguments.get("maxBudgetUsd"))
            )
            try:
                payload = self._engine.lookup_doi(
                    doi_val,
                    sources=arguments.get("sources"),
                    max_budget_usd=budget_usd,
                    user_agent=env_ua or "",
                )
            except ValueError as exc:
                return self._error(req_id, -32602, str(exc))
            return self._tool_ok(req_id, payload)

        if tool_name == "search_openalex_entities":
            etype = str(arguments.get("entity_type") or "").strip().lower()
            query_val = str(arguments.get("query") or "").strip()
            if etype not in ("authors", "institutions", "funders"):
                return self._error(
                    req_id,
                    -32602,
                    "entity_type must be one of: authors, institutions, funders.",
                )
            if not query_val:
                return self._error(req_id, -32602, "Missing required argument: query.")
            budget_usd = parse_optional_budget_usd(
                arguments.get("max_budget_usd", arguments.get("maxBudgetUsd"))
            )
            payload = self._engine.search_entities(
                etype,
                query_val,
                max_results=int(arguments.get("max_results", 10)),
                min_citations=int(arguments.get("min_citations", 0)),
                max_budget_usd=budget_usd,
                user_agent=env_ua or "",
            )
            return self._tool_ok(req_id, payload)

        if tool_name == "get_scholarly_research_brief":
            config = RadarConfig.from_input(arguments, env_user_agent=env_ua)
            result = self._engine.run(config)
            return self._result(
                req_id,
                {
                    "content": [{"type": "text", "text": result.markdown_brief}],
                    "structuredContent": {
                        "run_timestamp": result.run_timestamp,
                        "total_returned": result.total_returned,
                        "billing": result.billing,
                        "markdown_brief": result.markdown_brief,
                    },
                    "isError": False,
                },
            )

        return self._error(req_id, -32602, f"Unknown tool: {tool_name}")

    def _tool_ok(self, req_id: Any, payload: Dict[str, Any]) -> Dict[str, Any]:
        return self._result(
            req_id,
            {
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps(payload, indent=2, ensure_ascii=True),
                    }
                ],
                "structuredContent": payload,
                "isError": False,
            },
        )

    def _handle_resource_read(
        self, req_id: Any, params: Mapping[str, Any]
    ) -> Dict[str, Any]:
        uri = str(params.get("uri") or "").strip()
        if uri == "scholarly-radar://sources":
            text = json.dumps(
                get_supported_sources_catalog(), indent=2, ensure_ascii=True
            )
            return self._result(
                req_id,
                {"contents": [{"uri": uri, "mimeType": "application/json", "text": text}]},
            )
        if uri == "scholarly-radar://pricing":
            text = json.dumps(_load_pricing_plan(), indent=2, ensure_ascii=True)
            return self._result(
                req_id,
                {"contents": [{"uri": uri, "mimeType": "application/json", "text": text}]},
            )
        return self._error(req_id, -32602, f"Unknown resource URI: {uri}")

    def serve_stdio(
        self,
        stdin: Optional[IO[str]] = None,
        stdout: Optional[IO[str]] = None,
    ) -> None:
        in_stream = stdin or sys.stdin
        out_stream = stdout or sys.stdout

        for raw_line in in_stream:
            line = raw_line.strip()
            if not line:
                continue
            try:
                request = json.loads(line)
            except json.JSONDecodeError as exc:
                resp = self._error(None, -32700, f"Parse error: {exc}")
                out_stream.write(json.dumps(resp, ensure_ascii=True) + "\n")
                out_stream.flush()
                continue

            response = self.handle_request(request)
            if response is not None:
                out_stream.write(json.dumps(response, ensure_ascii=True) + "\n")
                out_stream.flush()

    @staticmethod
    def _result(req_id: Any, result: Dict[str, Any]) -> Dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    @staticmethod
    def _error(req_id: Any, code: int, message: str) -> Dict[str, Any]:
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": code, "message": message},
        }


def make_mcp_http_server(
    host: str = "127.0.0.1",
    port: int = 8080,
    engine: Optional[ScholarlyRadarEngine] = None,
) -> ThreadingHTTPServer:
    """Create a Hosted/Streamable JSON-RPC 2.0 HTTP server wrapping ScholarlyRadarMcpServer."""
    mcp = ScholarlyRadarMcpServer(engine=engine)

    class _McpHttpHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _send_json(self, status: int, payload: Any) -> None:
            body = json.dumps(payload, ensure_ascii=True).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            if self.path in ("/", "/health", "/healthz"):
                self._send_json(
                    200,
                    {
                        "status": "ok",
                        "server": "scholarly-openalex-crossref-radar-mcp",
                        "version": __version__,
                        "mcp_endpoint": "/mcp",
                    },
                )
                return
            self._send_json(404, {"error": "Not found"})

        def do_POST(self) -> None:  # noqa: N802
            if self.path not in ("/mcp", "/"):
                self._send_json(404, {"error": "Not found"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                self._send_json(400, {"error": "Invalid Content-Length"})
                return
            if length <= 0 or length > 1_048_576:
                self._send_json(400, {"error": "Invalid request body size"})
                return
            raw = self.rfile.read(length)
            try:
                req_obj = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                self._send_json(
                    400,
                    {
                        "jsonrpc": "2.0",
                        "id": None,
                        "error": {"code": -32700, "message": f"Parse error: {exc}"},
                    },
                )
                return
            resp = mcp.handle_request(req_obj)
            if resp is None:
                self.send_response(204)
                self.end_headers()
                return
            self._send_json(200, resp)

    return ThreadingHTTPServer((host, port), _McpHttpHandler)


def run_mcp_stdio(engine: Optional[ScholarlyRadarEngine] = None) -> int:
    server = ScholarlyRadarMcpServer(engine=engine)
    server.serve_stdio()
    return 0


def run_mcp_http(
    host: str = "127.0.0.1",
    port: int = 8080,
    engine: Optional[ScholarlyRadarEngine] = None,
) -> int:
    httpd = make_mcp_http_server(host=host, port=port, engine=engine)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0
