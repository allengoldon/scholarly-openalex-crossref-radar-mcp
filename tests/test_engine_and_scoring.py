"""Unit tests for OpenAlex/Crossref normalization, Zero-PII scrubbing, and impact scoring."""

from __future__ import annotations

import json
import unittest
from datetime import datetime, timezone
from typing import Any, Dict

from src.engine import ScholarlyRadarEngine
from src.fetcher import HttpNotFoundError, JsonFetchResult
from src.models import RadarConfig, normalize_doi, scrub_pii_text


def _fixed_now() -> datetime:
    return datetime(2026, 12, 10, 9, 0, 0, tzinfo=timezone.utc)


SAMPLE_OPENALEX_WORKS: Dict[str, Any] = {
    "results": [
        {
            "id": "https://openalex.org/W2626778328",
            "doi": "https://doi.org/10.1136/archdischild-2016-310459",
            "title": "CRISPR/Cas9 Gene Editing Review (contact jane.doe@example.org or +1-555-234-5678)",
            "publication_year": 2021,
            "publication_date": "2021-06-01",
            "type": "article",
            "language": "en",
            "cited_by_count": 600,
            "fwci": 4.5,
            "citation_normalized_percentile": {
                "value": 0.96,
                "is_in_top_1_percent": False,
                "is_in_top_10_percent": True,
            },
            "open_access": {
                "is_oa": True,
                "oa_status": "gold",
                "oa_url": "https://ep.bmj.com/content/edpract/101/4/213.full.pdf",
            },
            "best_oa_location": {
                "pdf_url": "https://ep.bmj.com/content/edpract/101/4/213.full.pdf",
                "landing_page_url": "https://doi.org/10.1136/archdischild-2016-310459",
            },
            "primary_location": {
                "landing_page_url": "https://doi.org/10.1136/archdischild-2016-310459",
                "source": {
                    "display_name": "Archives of Disease in Childhood",
                    "host_organization_name": "BMJ Publishing Group",
                },
            },
            "primary_topic": {
                "display_name": "CRISPR and Genetic Engineering",
                "field": {"display_name": "Molecular Biology"},
                "domain": {"display_name": "Life Sciences"},
            },
            "funders": [
                {
                    "id": "https://openalex.org/F4320311904",
                    "display_name": "Wellcome Trust",
                    "ror": "https://ror.org/029chgv08",
                }
            ],
            "awards": [
                {
                    "funder_id": "https://openalex.org/F4320311904",
                    "funder_display_name": "Wellcome Trust",
                    "funder_award_id": "108785/Z/15/Z",
                }
            ],
            "authorships": [
                {
                    "author": {"display_name": "M. Researcher", "email": "private@lab.org"},
                    "institutions": [
                        {
                            "id": "https://openalex.org/I52099693",
                            "display_name": "University of York (admin@york.ac.uk)",
                            "ror": "https://ror.org/04m01e293",
                            "country_code": "GB",
                            "type": "education",
                        }
                    ],
                }
            ],
        },
        {
            "id": "https://openalex.org/W9999999999",
            "doi": "https://doi.org/10.48550/arxiv.2401.00001",
            "title": "Closed Low Citation Note",
            "publication_year": 2024,
            "type": "preprint",
            "cited_by_count": 3,
            "fwci": 0.4,
            "open_access": {"is_oa": False, "oa_status": "closed"},
            "authorships": [],
        },
    ]
}

SAMPLE_CROSSREF_WORKS: Dict[str, Any] = {
    "message": {
        "items": [
            {
                "DOI": "10.1136/archdischild-2016-310459",
                "title": ["CRISPR/Cas9 Gene Editing Review"],
                "published-online": {"date-parts": [[2021, 6, 1]]},
                "is-referenced-by-count": 612,
                "publisher": "BMJ",
                "container-title": ["Archives of Disease in Childhood"],
                "funder": [
                    {
                        "name": "National Science Foundation",
                        "DOI": "10.13039/100000001",
                        "award": ["NSF-2041999"],
                    }
                ],
                "author": [
                    {
                        "given": "M.",
                        "family": "Researcher",
                        "affiliation": [
                            {"name": "Massachusetts Institute of Technology, 555-888-9999"}
                        ],
                    }
                ],
            }
        ]
    }
}

SAMPLE_OPENALEX_FUNDERS: Dict[str, Any] = {
    "results": [
        {
            "id": "https://openalex.org/F4320306076",
            "display_name": "National Science Foundation",
            "country_code": "US",
            "description": "United States government agency",
            "homepage_url": "https://www.nsf.gov",
            "works_count": 2289828,
            "cited_by_count": 131213872,
            "awards_count": 693097,
            "summary_stats": {"h_index": 2355, "i10_index": 1441503, "2yr_mean_citedness": 7.22},
            "ids": {
                "ror": "https://ror.org/021nxhr62",
                "crossref": "100000001",
                "doi": "https://doi.org/10.13039/100000001",
            },
        }
    ]
}

SAMPLE_OPENALEX_INSTITUTIONS: Dict[str, Any] = {
    "results": [
        {
            "id": "https://openalex.org/I63966007",
            "ror": "https://ror.org/042nb2s44",
            "display_name": "Massachusetts Institute of Technology",
            "country_code": "US",
            "type": "education",
            "works_count": 441258,
            "cited_by_count": 29895022,
            "summary_stats": {"h_index": 1680, "i10_index": 218637, "2yr_mean_citedness": 8.61},
        }
    ]
}

SAMPLE_OPENALEX_AUTHORS: Dict[str, Any] = {
    "results": [
        {
            "id": "https://openalex.org/A5086198262",
            "orcid": "https://orcid.org/0000-0002-9322-3515",
            "display_name": "Yoshua Bengio",
            "works_count": 1443,
            "cited_by_count": 770679,
            "summary_stats": {"h_index": 241, "i10_index": 882, "2yr_mean_citedness": 30.6},
            "last_known_institutions": [
                {
                    "id": "https://openalex.org/I109736498",
                    "ror": "https://ror.org/01sdtdd95",
                    "display_name": "Canadian Institute for Advanced Research",
                    "country_code": "CA",
                    "type": "facility",
                }
            ],
        }
    ]
}


class _StubFetcher:
    def __init__(self, responses: Dict[str, Any]) -> None:
        self._responses = responses

    def get_json_with_meta(self, url: str) -> JsonFetchResult:
        for prefix, payload in self._responses.items():
            if url.startswith(prefix):
                if isinstance(payload, Exception):
                    raise payload
                encoded = json.dumps(payload).encode("utf-8")
                return JsonFetchResult(
                    status=200,
                    data=payload,
                    final_url=url,
                    raw_bytes_len=len(encoded),
                )
        raise HttpNotFoundError(f"404 for {url}")


class EngineAndScoringTests(unittest.TestCase):
    def test_doi_normalization_and_zero_pii_scrubbing(self) -> None:
        self.assertEqual(
            normalize_doi("https://doi.org/10.1136/ARCHDISCHILD-2016-310459/"),
            "10.1136/archdischild-2016-310459",
        )
        scrubbed = scrub_pii_text("Contact alice@uni.edu or +1-555-123-4567 at 123 Main Street")
        self.assertNotIn("alice@uni.edu", scrubbed)
        self.assertNotIn("555-123-4567", scrubbed)
        self.assertIn("[REDACTED_EMAIL]", scrubbed)
        self.assertIn("[REDACTED_PHONE]", scrubbed)

    def test_merge_openalex_crossref_zero_pii_and_brief(self) -> None:
        fetcher = _StubFetcher(
            {
                "https://api.openalex.org/works": SAMPLE_OPENALEX_WORKS,
                "https://api.crossref.org/works": SAMPLE_CROSSREF_WORKS,
                "https://api.openalex.org/funders": SAMPLE_OPENALEX_FUNDERS,
                "https://api.openalex.org/institutions": SAMPLE_OPENALEX_INSTITUTIONS,
            }
        )
        engine = ScholarlyRadarEngine(fetcher=fetcher, now_fn=_fixed_now)  # type: ignore[arg-type]
        config = RadarConfig.from_input(
            {
                "query": "CRISPR",
                "funderQuery": "National Science Foundation",
                "institutionQuery": "MIT",
                "maxResults": 10,
            }
        )
        result = engine.run(config)
        self.assertEqual(result.total_raw_scanned, 2)
        self.assertEqual(result.total_returned, 2)

        top = result.signals[0]
        self.assertEqual(top.doi, "10.1136/archdischild-2016-310459")
        self.assertEqual(top.citation_count, 612)
        self.assertEqual(top.citations_per_year_velocity, 102.0)  # 612 / (2026-2021+1)
        self.assertEqual(top.fwci, 4.5)
        self.assertEqual(top.citation_percentile, 96.0)
        self.assertTrue(top.is_open_access)
        self.assertIn("ep.bmj.com", top.open_access_pdf_url)
        self.assertEqual(top.primary_topic, "CRISPR and Genetic Engineering")
        self.assertEqual(top.source_feeds, ["openalex", "crossref"])
        self.assertIn("Wellcome Trust", top.funder_names)
        self.assertIn("National Science Foundation", top.funder_names)
        self.assertIn("108785/Z/15/Z", top.award_ids)
        self.assertIn("NSF-2041999", top.award_ids)

        # Zero-PII check across serialized output
        serialized = json.dumps(result.to_summary_dict())
        self.assertNotIn("jane.doe@example.org", serialized)
        self.assertNotIn("admin@york.ac.uk", serialized)
        self.assertNotIn("555-234-5678", serialized)
        self.assertNotIn("555-888-9999", serialized)
        self.assertNotIn("private@lab.org", serialized)

        # Brief & entity enrichment check
        self.assertIn("SCHOLARLY_RESEARCH_BRIEF.md", result.markdown_brief)
        self.assertIn("Wellcome Trust", result.markdown_brief)
        self.assertIn("Massachusetts Institute of Technology", result.markdown_brief)
        self.assertIn("funders", result.entity_context)
        self.assertIn("institutions", result.entity_context)

        # PPE billing: 1 actor-start ($0.005) + 4 queries ($0.024) + 2 emitted ($0.004) = $0.033
        self.assertEqual(result.billing["total_usd"], 0.033)

    def test_crossref_404_graceful_fallback_and_filters(self) -> None:
        fetcher = _StubFetcher(
            {
                "https://api.openalex.org/works": SAMPLE_OPENALEX_WORKS,
                "https://api.crossref.org/works": HttpNotFoundError("404 Not Found"),
            }
        )
        engine = ScholarlyRadarEngine(fetcher=fetcher, now_fn=_fixed_now)  # type: ignore[arg-type]
        config = RadarConfig.from_input(
            {
                "query": "CRISPR",
                "openAccessOnly": True,
                "hasFunderOnly": True,
                "minCitations": 100,
            }
        )
        result = engine.run(config)
        self.assertEqual(result.total_returned, 1)
        self.assertFalse(result.feeds_status["crossref_works"]["available"])
        self.assertEqual(result.feeds_status["crossref_works"]["http_status"], 404)

    def test_entity_directory_modes(self) -> None:
        fetcher = _StubFetcher(
            {
                "https://api.openalex.org/authors": SAMPLE_OPENALEX_AUTHORS,
                "https://api.openalex.org/institutions": SAMPLE_OPENALEX_INSTITUTIONS,
                "https://api.openalex.org/funders": SAMPLE_OPENALEX_FUNDERS,
            }
        )
        engine = ScholarlyRadarEngine(fetcher=fetcher, now_fn=_fixed_now)  # type: ignore[arg-type]

        authors = engine.search_entities("authors", "Yoshua Bengio")
        self.assertEqual(authors["total_returned"], 1)
        self.assertEqual(authors["signals"][0]["h_index"], 241)

        insts = engine.search_entities("institutions", "MIT")
        self.assertEqual(insts["signals"][0]["ror_id"], "https://ror.org/042nb2s44")

        funders = engine.search_entities("funders", "National Science Foundation")
        self.assertEqual(funders["signals"][0]["crossref_funder_id"], "100000001")


if __name__ == "__main__":
    unittest.main()
