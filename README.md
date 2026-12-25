# OpenAlex & Crossref Academic Papers, Citations & Funder Radar MCP

**Query official unauthenticated OpenAlex (`/works`, `/authors`, `/institutions`, `/funders`) and Crossref (`/works`) APIs for normalized DOIs, citation velocity, FWCI/percentile impact scores, open-access PDFs, and funder grants — zero scraping, zero API keys.**

| ☁️ Try Hosted Cloud MCP (24×7) | ⚡ Run Zero-Install via `uvx` | 📄 White-Label Preview & Starter Kit |
| --- | --- | --- |
| [**Launch on Apify Cloud MCP →**](https://mcp.apify.com/?actors=devpulse_labs/scholarly-openalex-crossref-radar-mcp)<br>[Apify Store (`devpulse_labs`)](https://apify.com/devpulse_labs/scholarly-openalex-crossref-radar-mcp) | [**Copy `.vscode/mcp.json` & `uvx` →**](#quick-start-zero-install-uvx--ide-mcp-setup)<br>[GitHub Source](https://github.com/allengoldon/scholarly-openalex-crossref-radar-mcp) | [**Preview White-Label PDF Dossier (`Cmd/Ctrl+P`) →**](https://allengoldon.github.io/previews/devsecops-compliance-dossier.html)<br>[**Buy MCP Starter Kit ($29/$49)**](https://havsoul.gumroad.com/l/mcp-production-starter-kit) · [**All-Access ($99/$149)**](https://havsoul.gumroad.com/l/devpulse-all-access-bundle) |

> **Free Browser Sandboxes, Playbook & CI Gate:** [**Free MCP Client Sandbox Tester**](https://allengoldon.github.io/mcp-client-sandbox-tester/) · [**Free MCP Config Studio**](https://allengoldon.github.io/mcp-config-studio/) · [**MCP Server SSRF & DNS-Pinning Production Guide**](https://allengoldon.github.io/guides/mcp-server-ssrf-dns-pinning-production-guide.html) · [**DevPulse AI-Ready PR Gate (GitHub Marketplace)**](https://github.com/marketplace/actions/devpulse-ai-ready-pr-gate)

---

## Live Sample Output (Real Engine JSON + `SCHOLARLY_RESEARCH_BRIEF.md`)

Running `scholarly-openalex-crossref-radar-mcp` merges OpenAlex and Crossref DOI records with FWCI percentiles, open-access PDF links, funder grant IDs, and Zero-PII institutional affiliations:

```json
{
  "doi": "10.48550/arxiv.1706.03762",
  "title": "Attention Is All You Need",
  "publication_year": 2017,
  "citation_count": 148200,
  "citations_per_year_velocity": 16466.7,
  "fwci": 84.2,
  "citation_percentile": 99.9,
  "is_in_top_1_percent": true,
  "is_open_access": true,
  "oa_status": "green",
  "open_access_pdf_url": "https://arxiv.org/pdf/1706.03762.pdf",
  "primary_topic": "Natural Language Processing and Transformers",
  "funder_names": ["National Science Foundation"],
  "institution_names": ["Google Research", "University of Toronto"],
  "source_feeds": ["openalex", "crossref"],
  "impact_score": 98.5,
  "impact_tier": "LANDMARK"
}
```

Sample `SCHOLARLY_RESEARCH_BRIEF.md` Impact Leaderboard:

| # | Impact | Tier | Year | Citations (Vel/Yr) | FWCI | OA PDF | Funder(s) | Title |
| ---: | ---: | --- | ---: | ---: | ---: | :---: | --- | --- |
| 1 | **98.5** | `LANDMARK` | 2017 | 148,200 (16,467/yr) | 84.2 | YES | NSF | [Attention Is All You Need](https://doi.org/10.48550/arxiv.1706.03762) |

---

## Quick Start: Zero-Install `uvx` & IDE MCP Setup

No third-party dependencies required for CLI or MCP server mode (Python 3.9+ standard library only).

### 1. Run Immediately via `uvx` (Zero Clone)

```bash
# Search Open-Access papers with FWCI & funder grants via uvx
uvx --from git+https://github.com/allengoldon/scholarly-openalex-crossref-radar-mcp \
  scholarly-openalex-crossref-radar-mcp \
  --query "CRISPR Cas9" \
  --open-access-only \
  --max-results 10 \
  --format markdown

# Local CLI run exporting JSON + SCHOLARLY_RESEARCH_BRIEF.md
python3 -B -m src.main \
  --query "attention is all you need" \
  --funder-query "National Science Foundation" \
  --max-results 15 \
  --output-json ./out/scholarly.json \
  --output-md ./out/SCHOLARLY_RESEARCH_BRIEF.md
```

### 2. VS Code (`.vscode/mcp.json`)

```json
{
  "servers": {
    "scholarly-openalex-crossref-radar": {
      "type": "stdio",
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

### 3. Claude Desktop / Cursor / Windsurf (`mcp.json`)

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

### 4. Hosted Streamable JSON-RPC 2.0 HTTP Mode (`/mcp` & `/health`)

- **One-Click Cloud MCP:** [`https://mcp.apify.com/?actors=devpulse_labs/scholarly-openalex-crossref-radar-mcp`](https://mcp.apify.com/?actors=devpulse_labs/scholarly-openalex-crossref-radar-mcp)
- **Local HTTP Server:** `python3 -B -m src.main --mcp-http --http-host 127.0.0.1 --http-port 8080`

---

## Free CLI/MCP vs. Commercial Production Kits ($29–$49 / $99–$149 Bundle)

| Capability | Free Open-Source CLI & MCP (MIT) | [MCP Production Starter Kit ($29 Starter / $49 Pro)](https://havsoul.gumroad.com/l/mcp-production-starter-kit) | [DevPulse All-Access Bundle ($99 Solo / $149 Team)](https://havsoul.gumroad.com/l/devpulse-all-access-bundle) |
| --- | :---: | :---: | :---: |
| Live OpenAlex + Crossref DOI, FWCI, OA PDF & funder JSON + MD | ✅ | ✅ | ✅ |
| `uvx` Stdio MCP + Hosted HTTP `/mcp` Server | ✅ | ✅ | ✅ |
| **5 Hardened Python & TypeScript MCP Server Templates (DNS-Pinned SSRF + PPE Guards)** | — | ✅ | ✅ |
| **White-label Print/PDF Dossiers + DevSecOps, FinOps & GEO/SEO Kits** ([Live Preview](https://allengoldon.github.io/previews/devsecops-compliance-dossier.html)) | — | — | ✅ |
| **All 10+ Engineering, DevSecOps, AI FinOps, GEO/SEO & MCP Starter Kits (Save 60%+)** | — | — | ✅ |
| **Pricing Model** | Free (MIT) / Pay-Per-Event on Apify | **One-time purchase (Commercial source license)** | **One-time purchase (All future v1.x updates)** |

---

## Official Public JSON Endpoints & 0–100 Impact Pillars

Every run queries strictly official unauthenticated scholarly JSON APIs with a polite `mailto` User-Agent: `https://api.openalex.org/works`, `/authors`, `/institutions`, `/funders`, and `https://api.crossref.org/works`.

1. **Citation Velocity & Volume (`0–40` pts):** Log-scaled `citations_per_year_velocity` (`0–25`) plus total `citation_count` (`0–15`).
2. **FWCI & Citation Percentile (`0–30` pts):** OpenAlex Field-Weighted Citation Impact (`0–15`) plus `citation_percentile` (`0–15`).
3. **Open Access & Funder Backing (`0–20` pts):** Verified OA PDF URL (`+7`), funder/grant awards (`+8`), and public institutional affiliations (`+5`).
4. **Cross-Source Verification (`0–10` pts):** OpenAlex + Crossref match (`+5`), DOI (`+2`), primary topic (`+2`), publication year (`+1`).

- **DNS-Pinned HTTPS SSRF Allowlist & Zero-PII Scrubbing:** Restricts HTTPS port `443` strictly to `api.openalex.org` and `api.crossref.org`, enforces `32 MiB` bounded reads, honors `Retry-After` backoff on HTTP `429`/`5xx`, and strips personal emails/phones/addresses.

---

## Pay-Per-Event (PPE) Pricing & MCP Interface

| Event Name | Description | Unit Price (USD) |
| --- | --- | ---: |
| `actor-start` | Charged once per Actor run initialization | `$0.005` |
| `scholarly-api-query` | Charged per official OpenAlex / Crossref API request executed | `$0.006` |
| `paper-record-emitted` | Charged per Zero-PII normalized scholarly record emitted | `$0.002` |

Example default run (OpenAlex + Crossref + 20 ranked papers): `$0.005 + 2 × $0.006 + 20 × $0.002 = $0.057`.

- **Tools:** `search_scholarly_papers`, `lookup_doi_citation_funder`, `search_openalex_entities`, `get_scholarly_research_brief`, `list_scholarly_radar_sources`
- **Resources:** `scholarly-radar://sources`, `scholarly-radar://pricing`
- **Output Artifacts:** Apify Dataset (`items`), Key-Value Store `OUTPUT`, Key-Value Store `SCHOLARLY_RESEARCH_BRIEF.md`.

### Companion R&D & Grant Intelligence Radars

- [**Global R&D Topic Radar (arXiv + GitHub + OpenAlex) MCP**](https://github.com/allengoldon/rd-topic-radar-mcp) ([Hosted MCP](https://mcp.apify.com/?actors=devpulse_labs/rd-topic-radar-mcp))
- [**US Grants.gov & USASpending Federal Funding Radar MCP**](https://github.com/allengoldon/grants-gov-funding-radar-mcp) ([Hosted MCP](https://mcp.apify.com/?actors=devpulse_labs/grants-gov-funding-radar-mcp))

---

## Testing

```bash
python3 -B -m unittest discover -s tests -v
```

---

## Upgrade to Production Automation, White-Label Packs & 24×7 Hosted MCP

- **Vertical Toolkit:** [**MCP Production Starter Kit ($29 Starter / $49 Pro)**](https://havsoul.gumroad.com/l/mcp-production-starter-kit) — 5 battle-tested Python stdlib & TypeScript MCP templates (`stdio` + Streamable HTTP) with DNS-pinned SSRF defense and PPE budget circuit breakers ([**White-Label PDF Preview**](https://allengoldon.github.io/previews/devsecops-compliance-dossier.html) — `Cmd/Ctrl+P`).
- **Full 10-in-1 Engineering, FinOps, GEO & DevSecOps Suite (Save 60%+):** Unlock [**DevPulse All-Access Bundle ($99 Solo / $149 Team)**](https://havsoul.gumroad.com/l/devpulse-all-access-bundle).
- **Automated GitHub CI/CD PR Blocking Gate:** Install [**DevPulse AI-Ready PR Gate (GitHub Marketplace)**](https://github.com/marketplace/actions/devpulse-ai-ready-pr-gate) ([Source](https://github.com/allengoldon/devpulse-ai-ready-pr-gate)).
- **24×7 Hosted Cloud MCP & Apify Store:** Schedule recurring bibliometric briefs on [Apify Store (`devpulse_labs/scholarly-openalex-crossref-radar-mcp`)](https://apify.com/devpulse_labs/scholarly-openalex-crossref-radar-mcp) or wire Claude Desktop, Cursor, and Windsurf directly to [`https://mcp.apify.com/?actors=devpulse_labs/scholarly-openalex-crossref-radar-mcp`](https://mcp.apify.com/?actors=devpulse_labs/scholarly-openalex-crossref-radar-mcp) · [GitHub Source](https://github.com/allengoldon/scholarly-openalex-crossref-radar-mcp).
