# OpenAlex & Crossref Academic Papers, Citations & Funder Radar MCP

Query strictly official unauthenticated scholarly JSON APIs (**OpenAlex `/works`, `/authors`, `/institutions`, `/funders`** and **Crossref `/works`**) with a polite `mailto` User-Agent, **Zero scraping**, **Zero API keys**, and **Zero-PII institutional scrubbing** — packaged as an **Apify Store Actor (Pay-Per-Event)**, zero-dependency Python CLI, and **Hosted/Stdio Model Context Protocol (MCP) Server** (`uvx` zero-clone ready).

> **Run 24×7 Hosted or Upgrade Your Workflow:**
> - **Run Hosted on Apify Store / Cloud MCP:** [Apify Store (`devpulse_labs/scholarly-openalex-crossref-radar-mcp`)](https://apify.com/devpulse_labs/scholarly-openalex-crossref-radar-mcp) · [One-Click Hosted MCP (`mcp.apify.com`)](https://mcp.apify.com/?actors=devpulse_labs/scholarly-openalex-crossref-radar-mcp) · [GitHub Source](https://github.com/allengoldon/scholarly-openalex-crossref-radar-mcp)
> - **Ship Production Zero-Dependency MCP Servers Faster?** → [**MCP Production Starter Kit ($29 Solo / $49 Team)**](https://havsoul.gumroad.com/l/mcp-production-starter-kit) · [**Explore 5 Live White-Label B2B Report Previews**](https://allengoldon.github.io/)
> - **Get All 10+ Engineering, GEO, DevSecOps & MCP Kits (Save 60%+):** → [**DevPulse All-Access Bundle ($99 Solo / $149 Team)**](https://havsoul.gumroad.com/l/devpulse-all-access-bundle)
> - **Enforce Automated GitHub CI/CD PR Blocking Gates:** → [**DevPulse AI-Ready PR Gate (GitHub Marketplace)**](https://github.com/marketplace/actions/devpulse-ai-ready-pr-gate)

Built for **R&D teams, biotech/AI literature monitors, grant & funder intelligence analysts, bibliometric researchers, and autonomous research agents** needing normalized DOI, citation velocity, FWCI/percentile impact scores, open-access PDF URLs, and public institutional metadata.

---

## Official Public JSON Endpoints Queried (Zero Keys, Zero Scraping)

Every run queries strictly official unauthenticated scholarly JSON APIs with a polite `mailto` User-Agent:

- `https://api.openalex.org/works`
- `https://api.openalex.org/authors`
- `https://api.openalex.org/institutions`
- `https://api.openalex.org/funders`
- `https://api.crossref.org/works`

### Normalized Fields & Zero-PII Guarantees

| Field Group | Normalized Attributes |
| --- | --- |
| **Canonical Identity** | `doi`, `doi_url`, `openalex_id`, `title`, `publication_year`, `publication_date`, `work_type`, `venue_name`, `publisher`, `source_feeds` |
| **Citations & Impact** | `citation_count`, `crossref_citation_count`, `citations_per_year_velocity`, `fwci`, `citation_percentile`, `is_in_top_1_percent`, `is_in_top_10_percent`, `impact_score` (`0–100`), `impact_tier` |
| **Open Access & Topic** | `is_open_access`, `oa_status`, `open_access_pdf_url`, `landing_page_url`, `primary_topic`, `topic_field`, `topic_domain` |
| **Funder Grants** | `funder_grants` (`funder_name`, `funder_id`, `funder_doi`, `ror_id`, `award_ids`), `funder_names`, `award_ids`, `has_funder_grants` |
| **Public Institutions (Zero-PII)** | `institutional_affiliations` (`institution_name`, `openalex_id`, `ror_id`, `country_code`, `institution_type`), `institution_names`, `affiliation_countries`, `author_count` |

---

## 0–100 Scholarly Impact & Momentum Scoring Pillars

1. **Citation Velocity & Volume (`0–40` pts):** Log-scaled `citations_per_year_velocity` (`0–25` pts) combined with total `citation_count` (`0–15` pts).
2. **FWCI & Citation Percentile (`0–30` pts):** OpenAlex Field-Weighted Citation Impact (`0–15` pts) plus field-normalized `citation_percentile` (`0–15` pts).
3. **Open Access & Funder Backing (`0–20` pts):** Verified Open-Access PDF URL (`+7`, or `+4` OA status), funder/grant awards (`+8`), and public institutional affiliations (`+5`).
4. **Cross-Source Verification & Completeness (`0–10` pts):** Cross-verified across both OpenAlex & Crossref (`+5`), DOI (`+2`), primary topic (`+2`), and publication year (`+1`).

---

## Security & Compliance by Design

- **DNS-Pinned HTTPS SSRF Allowlist:** Strictly enforces `https://` on port `443` and restricts requests exclusively to `api.openalex.org` (`/works`, `/authors`, `/institutions`, `/funders`) and `api.crossref.org` (`/works`). Resolves DNS prior to connection, pins public IP addresses at the TLS/socket layer, and blocks loopback, RFC 1918 private networks, CGNAT (`100.64.0.0/10`), link-local, cloud IMDS (`169.254.169.254`, `fd00:ec2::254`), obfuscated IP literals, single-label internal hostnames, path traversal, and off-allowlist redirects.
- **32 MiB Bounded Reads:** Enforces a strict `32 MiB` ceiling on both raw HTTP streams and gzip/deflate decompression.
- **Graceful Rate-Limit Backoff & Non-Bypass Handling:** Honors `Retry-After` headers with exponential backoff on HTTP `429`/`5xx`, and cleanly records HTTP `401`/`403`/`404` or timeouts in `feeds_status` without attempting bypasses.
- **Zero-PII Scrubbing:** Strips personal emails, phone numbers, SSNs, street addresses, and sensitive keys (`email`, `phone`, `personal_email`, etc.) from all outputs, emitting only public scholarly institutional metadata.

---

## Pay-Per-Event (PPE) Pricing

| Event Name | Description | Unit Price (USD) |
| --- | --- | ---: |
| `actor-start` | Charged once per Actor run initialization | `$0.005` |
| `scholarly-api-query` | Charged per official OpenAlex / Crossref API request executed | `$0.006` |
| `paper-record-emitted` | Charged per Zero-PII normalized scholarly record emitted | `$0.002` |

Example default run (OpenAlex + Crossref + 20 ranked papers): `$0.005 + 2 × $0.006 + 20 × $0.002 = $0.057`.

---

## Output Artifacts

1. **Apify Dataset (`items`):** Normalized Zero-PII scholarly paper or entity JSON records.
2. **Key-Value Store `OUTPUT`:** Full JSON summary report with `feeds_status`, `tier_counts`, `open_access_count`, `funded_works_count`, `entity_context`, PPE `billing`, and `signals`.
3. **Key-Value Store `SCHOLARLY_RESEARCH_BRIEF.md`:** Executive Markdown research brief with ranked impact table, Open-Access PDF links, top funders, and top institutional affiliations.

---

## Local CLI & Zero-Clone `uvx` Usage

No third-party dependencies are required for CLI or MCP server mode (Python 3.9+ standard library only).

```bash
# Run zero-clone via uvx directly from GitHub
uvx --from git+https://github.com/allengoldon/scholarly-openalex-crossref-radar-mcp \
  scholarly-openalex-crossref-radar-mcp --query "CRISPR Cas9" --open-access-only --max-results 10 --format markdown

# Local CLI run exporting JSON + SCHOLARLY_RESEARCH_BRIEF.md
python3 -B -m src.main \
  --query "attention is all you need" \
  --funder-query "National Science Foundation" \
  --max-results 15 \
  --output-json ./out/scholarly.json \
  --output-md ./out/SCHOLARLY_RESEARCH_BRIEF.md
```

---

## MCP Server Integration (Stdio & Hosted HTTP)

Start over stdio:

```bash
python3 -B -m src.main --mcp
```

Or via zero-clone `uvx` in Claude Desktop / Cursor / Windsurf:

```json
{
  "mcpServers": {
    "scholarly-openalex-crossref-radar": {
      "command": "uvx",
      "args": [
        "--from",
        "git+https://github.com/allengoldon/scholarly-openalex-crossref-radar-mcp",
        "scholarly-openalex-crossref-radar-mcp",
        "--mcp"
      ]
    }
  }
}
```

Or start Hosted JSON-RPC 2.0 HTTP mode (`/mcp` and `/health`):

```bash
python3 -B -m src.main --mcp-http --http-host 127.0.0.1 --http-port 8080
```

### Exposed MCP Tools & Resources

- **Tools:** `search_scholarly_papers`, `lookup_doi_citation_funder`, `search_openalex_entities`, `get_scholarly_research_brief`, `list_scholarly_radar_sources`
- **Resources:** `scholarly-radar://sources`, `scholarly-radar://pricing`

---

## Testing

```bash
python3 -B -m unittest discover -s tests -v
```
