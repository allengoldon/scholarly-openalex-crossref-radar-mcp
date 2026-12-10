"""Unit tests for DNS-pinned SSRF allowlist, 32 MiB ceiling, and rate-limit backoff."""

from __future__ import annotations

import gzip
import io
import json
import unittest
import urllib.error
from email.message import Message
from typing import Any, List

from src.fetcher import (
    EndpointBlockedError,
    FetchError,
    HttpNotFoundError,
    MAX_RESPONSE_BYTES,
    RateLimitError,
    SSRFBlockedError,
    SafeScholarlyFetcher,
    _decode_bounded_response,
    validate_and_resolve_scholarly_url,
)


def _public_dns(_host: str, _port: int) -> List[str]:
    return ["104.18.25.120"]


class _FakeResponse:
    def __init__(
        self,
        body: bytes,
        url: str,
        status: int = 200,
        headers: dict[str, str] | None = None,
    ) -> None:
        self._stream = io.BytesIO(body)
        self._url = url
        self.status = status
        msg = Message()
        for k, v in (headers or {}).items():
            msg[k] = v
        self.headers = msg

    def read(self, n: int = -1) -> bytes:
        return self._stream.read(n)

    def geturl(self) -> str:
        return self._url

    def __enter__(self) -> "_FakeResponse":
        return self

    def __exit__(self, *_args: Any) -> None:
        return None


class FetcherSecurityTests(unittest.TestCase):
    def test_allows_official_openalex_and_crossref_urls(self) -> None:
        for url in (
            "https://api.openalex.org/works?search=crispr",
            "https://api.openalex.org/works/doi:10.1136/archdischild-2016-310459",
            "https://api.openalex.org/authors?search=Bengio",
            "https://api.openalex.org/institutions?search=MIT",
            "https://api.openalex.org/funders?search=NSF",
            "https://api.crossref.org/works?query=crispr",
            "https://api.crossref.org/works/10.1136%2Farchdischild-2016-310459",
        ):
            cleaned, host, ips = validate_and_resolve_scholarly_url(
                url, dns_resolver=_public_dns
            )
            self.assertEqual(cleaned, url)
            self.assertIn(host, ("api.openalex.org", "api.crossref.org"))
            self.assertEqual(ips, ["104.18.25.120"])

    def test_blocks_ssrf_hosts_paths_ports_and_private_ips(self) -> None:
        blocked_urls = [
            "http://api.openalex.org/works",
            "https://api.openalex.org:8443/works",
            "https://user:pass@api.openalex.org/works",
            "https://api.openalex.org/works#frag",
            "https://api.openalex.org/api-keys",
            "https://api.crossref.org/members",
            "https://api.openalex.org/works/../api-keys",
            "https://evil.example.com/works",
            "https://localhost/works",
            "https://127.0.0.1/works",
            "https://169.254.169.254/latest/meta-data/",
            "https://0x7f000001/works",
            "https://2130706433/works",
        ]
        for bad in blocked_urls:
            with self.assertRaises(SSRFBlockedError, msg=f"Expected block for {bad}"):
                validate_and_resolve_scholarly_url(bad, dns_resolver=_public_dns)

        for private_ip in (
            "127.0.0.1",
            "10.0.0.5",
            "172.16.0.10",
            "192.168.1.1",
            "100.64.0.1",
            "169.254.169.254",
            "198.18.0.1",
            "::1",
            "fd00:ec2::254",
        ):
            with self.assertRaises(SSRFBlockedError):
                validate_and_resolve_scholarly_url(
                    "https://api.openalex.org/works",
                    dns_resolver=lambda _h, _p, ip=private_ip: [ip],
                )

    def test_bounded_32mib_decompression_and_read(self) -> None:
        self.assertEqual(MAX_RESPONSE_BYTES, 32 * 1024 * 1024)
        payload = gzip.compress(b"A" * 2048)
        with self.assertRaises(FetchError):
            _decode_bounded_response(payload, "gzip", max_bytes=1024)

        oversized_raw = b"{" + (b" " * 2048) + b"}"
        class _Opener:
            def open(self, _req: Any, timeout: float = 20.0) -> _FakeResponse:
                return _FakeResponse(oversized_raw, "https://api.openalex.org/works")

        fetcher = SafeScholarlyFetcher(
            max_response_bytes=1024,
            dns_resolver=_public_dns,
            opener_factory=lambda: _Opener(),  # type: ignore[return-value]
        )
        with self.assertRaises(FetchError):
            fetcher.get_json_with_meta("https://api.openalex.org/works")

    def test_graceful_429_backoff_and_non_bypass_403_404(self) -> None:
        sleeps: List[float] = []
        calls = {"count": 0}

        class _RetryOpener:
            def open(self, _req: Any, timeout: float = 20.0) -> _FakeResponse:
                calls["count"] += 1
                if calls["count"] == 1:
                    hdrs = Message()
                    hdrs["Retry-After"] = "0.2"
                    raise urllib.error.HTTPError(
                        "https://api.openalex.org/works", 429, "Too Many Requests", hdrs, None
                    )
                return _FakeResponse(
                    json.dumps({"results": []}).encode("utf-8"),
                    "https://api.openalex.org/works",
                )

        fetcher = SafeScholarlyFetcher(
            max_retries=1,
            dns_resolver=_public_dns,
            sleep_fn=lambda s: sleeps.append(s),
            opener_factory=lambda: _RetryOpener(),  # type: ignore[return-value]
        )
        res = fetcher.get_json_with_meta("https://api.openalex.org/works")
        self.assertEqual(res.data, {"results": []})
        self.assertIn(0.2, sleeps)

        class _ErrorOpener:
            def __init__(self, code: int) -> None:
                self.code = code

            def open(self, _req: Any, timeout: float = 20.0) -> _FakeResponse:
                raise urllib.error.HTTPError(
                    "https://api.crossref.org/works", self.code, "Err", Message(), None
                )

        f403 = SafeScholarlyFetcher(
            max_retries=0,
            dns_resolver=_public_dns,
            opener_factory=lambda: _ErrorOpener(403),  # type: ignore[return-value]
        )
        with self.assertRaises(EndpointBlockedError):
            f403.get_json_with_meta("https://api.crossref.org/works")

        f404 = SafeScholarlyFetcher(
            max_retries=0,
            dns_resolver=_public_dns,
            opener_factory=lambda: _ErrorOpener(404),  # type: ignore[return-value]
        )
        with self.assertRaises(HttpNotFoundError):
            f404.get_json_with_meta("https://api.crossref.org/works")

        f429 = SafeScholarlyFetcher(
            max_retries=0,
            dns_resolver=_public_dns,
            opener_factory=lambda: _ErrorOpener(429),  # type: ignore[return-value]
        )
        with self.assertRaises(RateLimitError):
            f429.get_json_with_meta("https://api.crossref.org/works")


if __name__ == "__main__":
    unittest.main()
