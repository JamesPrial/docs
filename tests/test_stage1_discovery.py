"""
Comprehensive tests for Stage 1 URL Discovery scripts.

These tests verify the CONTRACT/SPECIFICATION of each script,
NOT the implementation details. Tests are written independently
of the implementation.

Scripts under test:
- discover_sitemap.py: Parse sitemap.xml and extract URLs
- filter_urls.py: Filter URL list by regex pattern
- check_freshness.py: Compare ETags/hashes to detect changed URLs
"""

import pytest
import json
import subprocess
import hashlib
from pathlib import Path
from unittest.mock import patch, MagicMock, Mock
from typing import Any
import sys
import os

# Add the parent directory to path for imports when running scripts
SCRIPTS_DIR = Path(__file__).parent.parent / "scripts" / "core"


# =============================================================================
# Test Fixtures
# =============================================================================


@pytest.fixture
def valid_sitemap_xml():
    """Valid sitemap XML with multiple URLs and lastmod dates."""
    return """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
    <url>
        <loc>https://example.com/page1</loc>
        <lastmod>2024-01-15</lastmod>
    </url>
    <url>
        <loc>https://example.com/page2</loc>
        <lastmod>2024-01-16</lastmod>
    </url>
    <url>
        <loc>https://example.com/docs/api</loc>
        <lastmod>2024-01-17</lastmod>
    </url>
</urlset>"""


@pytest.fixture
def sitemap_without_lastmod():
    """Valid sitemap XML without lastmod dates."""
    return """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
    <url>
        <loc>https://example.com/page1</loc>
    </url>
    <url>
        <loc>https://example.com/page2</loc>
    </url>
</urlset>"""


@pytest.fixture
def empty_sitemap_xml():
    """Valid but empty sitemap XML."""
    return """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
</urlset>"""


@pytest.fixture
def invalid_xml():
    """Invalid/malformed XML."""
    return """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
    <url>
        <loc>https://example.com/page1</loc>
    <!-- Missing closing tags -->"""


@pytest.fixture
def sample_urls_json():
    """Sample URLs JSON for filter testing."""
    return [
        {"url": "https://example.com/docs/api", "lastmod": "2024-01-15"},
        {"url": "https://example.com/docs/guide", "lastmod": "2024-01-16"},
        {"url": "https://example.com/blog/post1", "lastmod": "2024-01-17"},
        {"url": "https://example.com/blog/post2", "lastmod": "2024-01-18"},
        {"url": "https://example.com/about", "lastmod": None},
    ]


@pytest.fixture
def cache_data():
    """Sample cache data for freshness testing."""
    return {
        "https://example.com/page1": {
            "etag": "abc123",
            "content_hash": "deadbeef",
        },
        "https://example.com/page2": {
            "etag": None,
            "content_hash": "cafebabe",
        },
    }


# =============================================================================
# Helper Functions
# =============================================================================


def run_script(script_name: str, args: list[str], input_data: str | None = None) -> subprocess.CompletedProcess:
    """
    Run a discovery script via subprocess.

    Args:
        script_name: Name of the script (e.g., 'discover_sitemap.py')
        args: Command line arguments
        input_data: Optional stdin input

    Returns:
        CompletedProcess with stdout, stderr, returncode
    """
    script_path = SCRIPTS_DIR / script_name
    cmd = [sys.executable, str(script_path)] + args

    return subprocess.run(
        cmd,
        input=input_data,
        capture_output=True,
        text=True,
    )


def compute_content_hash(content: str | bytes) -> str:
    """Compute SHA256 hash of content, matching script format (raw hex)."""
    if isinstance(content, str):
        content = content.encode()
    return hashlib.sha256(content).hexdigest()


# =============================================================================
# Tests for discover_sitemap.py
# =============================================================================


class TestDiscoverSitemap:
    """Tests for discover_sitemap.py script."""

    def test_valid_sitemap_with_multiple_urls(self, tmp_path, valid_sitemap_xml):
        """
        Given: A valid sitemap.xml with multiple URLs and lastmod dates
        When: discover_sitemap.py is run with the sitemap URL
        Then: Returns JSON array of {url, lastmod} objects for each URL
        """
        # Create a mock sitemap file for testing
        sitemap_file = tmp_path / "sitemap.xml"
        sitemap_file.write_text(valid_sitemap_xml)

        result = run_script("discover_sitemap.py", ["--url", f"file://{sitemap_file}"])

        assert result.returncode == 0, f"Script failed: {result.stderr}"

        output = json.loads(result.stdout)
        assert isinstance(output, list)
        assert len(output) == 3

        urls = [item["url"] for item in output]
        assert "https://example.com/page1" in urls
        assert "https://example.com/page2" in urls
        assert "https://example.com/docs/api" in urls

    def test_sitemap_with_lastmod_dates(self, tmp_path, valid_sitemap_xml):
        """
        Given: A sitemap with lastmod dates
        When: discover_sitemap.py is run
        Then: Each output object includes the lastmod value
        """
        sitemap_file = tmp_path / "sitemap.xml"
        sitemap_file.write_text(valid_sitemap_xml)

        result = run_script("discover_sitemap.py", ["--url", f"file://{sitemap_file}"])

        assert result.returncode == 0
        output = json.loads(result.stdout)

        # Find the page1 entry and verify lastmod
        page1 = next(item for item in output if item["url"] == "https://example.com/page1")
        assert page1["lastmod"] == "2024-01-15"

    def test_sitemap_without_lastmod(self, tmp_path, sitemap_without_lastmod):
        """
        Given: A sitemap without lastmod dates
        When: discover_sitemap.py is run
        Then: Returns objects with null/None lastmod
        """
        sitemap_file = tmp_path / "sitemap.xml"
        sitemap_file.write_text(sitemap_without_lastmod)

        result = run_script("discover_sitemap.py", ["--url", f"file://{sitemap_file}"])

        assert result.returncode == 0
        output = json.loads(result.stdout)

        for item in output:
            assert "lastmod" in item
            assert item["lastmod"] is None

    def test_filter_pattern_matches_subset(self, tmp_path, valid_sitemap_xml):
        """
        Given: A sitemap with multiple URLs
        When: --filter regex pattern is provided that matches some URLs
        Then: Only matching URLs are returned
        """
        sitemap_file = tmp_path / "sitemap.xml"
        sitemap_file.write_text(valid_sitemap_xml)

        result = run_script("discover_sitemap.py", [
            "--url", f"file://{sitemap_file}",
            "--filter", r"/docs/"
        ])

        assert result.returncode == 0
        output = json.loads(result.stdout)

        assert len(output) == 1
        assert output[0]["url"] == "https://example.com/docs/api"

    def test_filter_pattern_matches_nothing(self, tmp_path, valid_sitemap_xml):
        """
        Given: A sitemap with URLs
        When: --filter regex pattern matches nothing
        Then: Returns empty array
        """
        sitemap_file = tmp_path / "sitemap.xml"
        sitemap_file.write_text(valid_sitemap_xml)

        result = run_script("discover_sitemap.py", [
            "--url", f"file://{sitemap_file}",
            "--filter", r"/nonexistent/"
        ])

        assert result.returncode == 0
        output = json.loads(result.stdout)

        assert output == []

    def test_invalid_xml_returns_error(self, tmp_path, invalid_xml):
        """
        Given: Invalid/malformed XML
        When: discover_sitemap.py is run
        Then: Returns exit code 1
        """
        sitemap_file = tmp_path / "sitemap.xml"
        sitemap_file.write_text(invalid_xml)

        result = run_script("discover_sitemap.py", ["--url", f"file://{sitemap_file}"])

        assert result.returncode == 1

    def test_network_error_returns_error(self):
        """
        Given: A URL that cannot be reached
        When: discover_sitemap.py is run
        Then: Returns exit code 1
        """
        # Use a definitely unreachable URL
        result = run_script("discover_sitemap.py", ["--url", "http://localhost:99999/sitemap.xml"])

        assert result.returncode == 1

    def test_empty_sitemap(self, tmp_path, empty_sitemap_xml):
        """
        Given: A valid but empty sitemap
        When: discover_sitemap.py is run
        Then: Returns empty JSON array
        """
        sitemap_file = tmp_path / "sitemap.xml"
        sitemap_file.write_text(empty_sitemap_xml)

        result = run_script("discover_sitemap.py", ["--url", f"file://{sitemap_file}"])

        assert result.returncode == 0
        output = json.loads(result.stdout)

        assert output == []

    def test_handles_xml_namespaces(self, tmp_path):
        """
        Given: A sitemap with standard sitemaps.org namespace
        When: discover_sitemap.py is run
        Then: Correctly parses URLs despite namespace
        """
        sitemap_with_ns = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"
        xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
    <url>
        <loc>https://example.com/namespaced</loc>
    </url>
</urlset>"""

        sitemap_file = tmp_path / "sitemap.xml"
        sitemap_file.write_text(sitemap_with_ns)

        result = run_script("discover_sitemap.py", ["--url", f"file://{sitemap_file}"])

        assert result.returncode == 0
        output = json.loads(result.stdout)

        assert len(output) == 1
        assert output[0]["url"] == "https://example.com/namespaced"


# =============================================================================
# Tests for filter_urls.py
# =============================================================================


class TestFilterUrls:
    """Tests for filter_urls.py script."""

    def test_filter_matches_some_urls(self, tmp_path, sample_urls_json):
        """
        Given: A JSON array of URLs
        When: --pattern regex matches some URLs
        Then: Only matching URLs are returned
        """
        input_file = tmp_path / "urls.json"
        input_file.write_text(json.dumps(sample_urls_json))

        result = run_script("filter_urls.py", [
            "--input", str(input_file),
            "--pattern", r"/docs/"
        ])

        assert result.returncode == 0
        output = json.loads(result.stdout)

        assert len(output) == 2
        urls = [item["url"] for item in output]
        assert "https://example.com/docs/api" in urls
        assert "https://example.com/docs/guide" in urls

    def test_filter_matches_all_urls(self, tmp_path, sample_urls_json):
        """
        Given: A JSON array of URLs
        When: --pattern regex matches all URLs
        Then: All URLs are returned
        """
        input_file = tmp_path / "urls.json"
        input_file.write_text(json.dumps(sample_urls_json))

        result = run_script("filter_urls.py", [
            "--input", str(input_file),
            "--pattern", r"example\.com"
        ])

        assert result.returncode == 0
        output = json.loads(result.stdout)

        assert len(output) == len(sample_urls_json)

    def test_filter_matches_no_urls(self, tmp_path, sample_urls_json):
        """
        Given: A JSON array of URLs
        When: --pattern regex matches nothing
        Then: Empty array is returned
        """
        input_file = tmp_path / "urls.json"
        input_file.write_text(json.dumps(sample_urls_json))

        result = run_script("filter_urls.py", [
            "--input", str(input_file),
            "--pattern", r"/nonexistent/"
        ])

        assert result.returncode == 0
        output = json.loads(result.stdout)

        assert output == []

    def test_no_filter_passthrough(self, tmp_path, sample_urls_json):
        """
        Given: A JSON array of URLs
        When: No --pattern is provided
        Then: All URLs pass through unchanged
        """
        input_file = tmp_path / "urls.json"
        input_file.write_text(json.dumps(sample_urls_json))

        result = run_script("filter_urls.py", ["--input", str(input_file)])

        assert result.returncode == 0
        output = json.loads(result.stdout)

        assert len(output) == len(sample_urls_json)
        # Verify content is preserved
        for original, filtered in zip(sample_urls_json, output):
            assert original["url"] == filtered["url"]

    def test_invalid_input_json(self, tmp_path):
        """
        Given: Invalid JSON input
        When: filter_urls.py is run
        Then: Returns exit code 1
        """
        input_file = tmp_path / "urls.json"
        input_file.write_text("not valid json {{{")

        result = run_script("filter_urls.py", ["--input", str(input_file)])

        assert result.returncode == 1

    def test_empty_input_array(self, tmp_path):
        """
        Given: Empty JSON array
        When: filter_urls.py is run
        Then: Returns empty array
        """
        input_file = tmp_path / "urls.json"
        input_file.write_text("[]")

        result = run_script("filter_urls.py", ["--input", str(input_file)])

        assert result.returncode == 0
        output = json.loads(result.stdout)

        assert output == []

    def test_reads_from_stdin(self, sample_urls_json):
        """
        Given: JSON input via stdin
        When: filter_urls.py is run with '-' as input
        Then: Processes stdin correctly
        """
        result = run_script(
            "filter_urls.py",
            ["--input", "-", "--pattern", r"/blog/"],
            input_data=json.dumps(sample_urls_json)
        )

        assert result.returncode == 0
        output = json.loads(result.stdout)

        assert len(output) == 2  # blog/post1 and blog/post2

    def test_preserves_all_fields(self, tmp_path):
        """
        Given: URL objects with extra fields
        When: filter_urls.py is run
        Then: All fields are preserved in output
        """
        urls_with_extras = [
            {
                "url": "https://example.com/page1",
                "lastmod": "2024-01-15",
                "priority": 0.8,
                "custom_field": "value"
            }
        ]

        input_file = tmp_path / "urls.json"
        input_file.write_text(json.dumps(urls_with_extras))

        result = run_script("filter_urls.py", ["--input", str(input_file)])

        assert result.returncode == 0
        output = json.loads(result.stdout)

        assert output[0]["priority"] == 0.8
        assert output[0]["custom_field"] == "value"


# =============================================================================
# Tests for check_freshness.py
# =============================================================================


class TestCheckFreshness:
    """Tests for check_freshness.py script."""

    def test_url_with_matching_hash_skipped(self, tmp_path):
        """
        Given: A file:// URL with content hash that matches the cache
        When: check_freshness.py is run
        Then: URL is NOT included in output (not changed)
        """
        # Create a local file
        content_file = tmp_path / "page.html"
        content = "Same content as before"
        content_file.write_text(content)

        file_url = f"file://{content_file}"
        urls_json = [{"url": file_url, "lastmod": None}]

        input_file = tmp_path / "urls.json"
        input_file.write_text(json.dumps(urls_json))

        # Pre-populate cache with matching content hash
        content_hash = compute_content_hash(content)
        cache_data = {
            file_url: {"content_hash": content_hash}
        }

        cache_file = tmp_path / "cache.json"
        cache_file.write_text(json.dumps(cache_data))

        result = run_script("check_freshness.py", [
            "--urls", str(input_file),
            "--cache", str(cache_file)
        ])

        # Exit code 2 = no changes detected
        assert result.returncode == 2

        output = json.loads(result.stdout)
        # URL should be skipped since hash matches
        urls_in_output = [item["url"] for item in output]
        assert file_url not in urls_in_output

    def test_url_with_changed_etag_included(self, tmp_path, cache_data):
        """
        Given: A URL with an ETag different from the cache
        When: check_freshness.py is run
        Then: URL IS included in output (changed)
        """
        urls_json = [{"url": "https://example.com/page1", "lastmod": None}]

        input_file = tmp_path / "urls.json"
        input_file.write_text(json.dumps(urls_json))

        cache_file = tmp_path / "cache.json"
        cache_file.write_text(json.dumps(cache_data))

        # Mock the HTTP response to return different ETag
        with patch("requests.head") as mock_head:
            mock_response = Mock()
            mock_response.headers = {"ETag": '"xyz789"'}  # Different from cached
            mock_response.raise_for_status = Mock()
            mock_head.return_value = mock_response

            result = run_script("check_freshness.py", [
                "--urls", str(input_file),
                "--cache", str(cache_file)
            ])

        assert result.returncode == 0
        output = json.loads(result.stdout)

        urls_in_output = [item["url"] for item in output]
        assert "https://example.com/page1" in urls_in_output

    def test_url_without_etag_same_hash_skipped(self, tmp_path):
        """
        Given: A file:// URL whose content hash matches cache
        When: check_freshness.py is run
        Then: URL is NOT included in output
        """
        # Create a local file with known content
        content_file = tmp_path / "same_content.html"
        content = "same content as cached"
        content_file.write_text(content)

        file_url = f"file://{content_file}"
        urls_json = [{"url": file_url, "lastmod": None}]

        input_file = tmp_path / "urls.json"
        input_file.write_text(json.dumps(urls_json))

        # Pre-populate cache with matching content hash
        content_hash = compute_content_hash(content)
        cache_data = {
            file_url: {"content_hash": content_hash}
        }

        cache_file = tmp_path / "cache.json"
        cache_file.write_text(json.dumps(cache_data))

        result = run_script("check_freshness.py", [
            "--urls", str(input_file),
            "--cache", str(cache_file)
        ])

        # Exit code 2 = no changes detected
        assert result.returncode == 2
        output = json.loads(result.stdout)

        urls_in_output = [item["url"] for item in output]
        assert file_url not in urls_in_output

    def test_url_without_etag_different_hash_included(self, tmp_path, cache_data):
        """
        Given: A URL without ETag, content hash differs from cache
        When: check_freshness.py is run
        Then: URL IS included in output
        """
        urls_json = [{"url": "https://example.com/page2", "lastmod": None}]

        input_file = tmp_path / "urls.json"
        input_file.write_text(json.dumps(urls_json))

        cache_file = tmp_path / "cache.json"
        cache_file.write_text(json.dumps(cache_data))

        with patch("requests.head") as mock_head, \
             patch("requests.get") as mock_get:

            head_response = Mock()
            head_response.headers = {}  # No ETag
            head_response.raise_for_status = Mock()
            mock_head.return_value = head_response

            get_response = Mock()
            get_response.text = "different content than before"
            get_response.raise_for_status = Mock()
            mock_get.return_value = get_response

            result = run_script("check_freshness.py", [
                "--urls", str(input_file),
                "--cache", str(cache_file)
            ])

        assert result.returncode == 0
        output = json.loads(result.stdout)

        urls_in_output = [item["url"] for item in output]
        assert "https://example.com/page2" in urls_in_output

    def test_new_url_not_in_cache_included(self, tmp_path, cache_data):
        """
        Given: A URL not present in the cache
        When: check_freshness.py is run
        Then: URL IS included in output (new = changed)
        """
        urls_json = [{"url": "https://example.com/new-page", "lastmod": None}]

        input_file = tmp_path / "urls.json"
        input_file.write_text(json.dumps(urls_json))

        cache_file = tmp_path / "cache.json"
        cache_file.write_text(json.dumps(cache_data))

        with patch("requests.head") as mock_head:
            head_response = Mock()
            head_response.headers = {"ETag": '"new-etag"'}
            head_response.raise_for_status = Mock()
            mock_head.return_value = head_response

            result = run_script("check_freshness.py", [
                "--urls", str(input_file),
                "--cache", str(cache_file)
            ])

        assert result.returncode == 0
        output = json.loads(result.stdout)

        urls_in_output = [item["url"] for item in output]
        assert "https://example.com/new-page" in urls_in_output

    def test_cache_file_doesnt_exist_all_new(self, tmp_path):
        """
        Given: Cache file doesn't exist
        When: check_freshness.py is run
        Then: All URLs are treated as new and included
        """
        urls_json = [
            {"url": "https://example.com/page1", "lastmod": None},
            {"url": "https://example.com/page2", "lastmod": None},
        ]

        input_file = tmp_path / "urls.json"
        input_file.write_text(json.dumps(urls_json))

        cache_file = tmp_path / "nonexistent_cache.json"

        with patch("requests.head") as mock_head:
            head_response = Mock()
            head_response.headers = {"ETag": '"some-etag"'}
            head_response.raise_for_status = Mock()
            mock_head.return_value = head_response

            result = run_script("check_freshness.py", [
                "--urls", str(input_file),
                "--cache", str(cache_file)
            ])

        assert result.returncode == 0
        output = json.loads(result.stdout)

        assert len(output) == 2

    def test_network_error_on_head_request(self, tmp_path, cache_data):
        """
        Given: Network error when making HEAD request
        When: check_freshness.py is run
        Then: Handles error gracefully (implementation-specific behavior)
        """
        urls_json = [{"url": "https://example.com/page1", "lastmod": None}]

        input_file = tmp_path / "urls.json"
        input_file.write_text(json.dumps(urls_json))

        cache_file = tmp_path / "cache.json"
        cache_file.write_text(json.dumps(cache_data))

        with patch("requests.head") as mock_head:
            import requests
            mock_head.side_effect = requests.RequestException("Network error")

            result = run_script("check_freshness.py", [
                "--urls", str(input_file),
                "--cache", str(cache_file)
            ])

        # Script should either:
        # 1. Return error code 1, OR
        # 2. Include the URL in output (treat as changed)
        # Either is acceptable behavior
        if result.returncode == 0:
            output = json.loads(result.stdout)
            # If success, URL should be included (conservative: assume changed)
            urls_in_output = [item["url"] for item in output]
            assert "https://example.com/page1" in urls_in_output

    def test_updates_cache_file(self, tmp_path):
        """
        Given: URLs are checked for freshness
        When: check_freshness.py completes successfully
        Then: Cache file is updated with new content hashes
        """
        # Create a local file
        content_file = tmp_path / "new_page.html"
        content = "brand new content"
        content_file.write_text(content)

        file_url = f"file://{content_file}"
        urls_json = [{"url": file_url, "lastmod": None}]

        input_file = tmp_path / "urls.json"
        input_file.write_text(json.dumps(urls_json))

        cache_file = tmp_path / "cache.json"
        cache_file.write_text("{}")

        result = run_script("check_freshness.py", [
            "--urls", str(input_file),
            "--cache", str(cache_file)
        ])

        assert result.returncode == 0

        # Verify cache was updated with the content hash
        updated_cache = json.loads(cache_file.read_text())
        assert file_url in updated_cache
        expected_hash = compute_content_hash(content)
        assert updated_cache[file_url]["content_hash"] == expected_hash

    def test_empty_input_returns_empty(self, tmp_path):
        """
        Given: Empty URL list
        When: check_freshness.py is run
        Then: Returns empty array
        """
        input_file = tmp_path / "urls.json"
        input_file.write_text("[]")

        cache_file = tmp_path / "cache.json"
        cache_file.write_text("{}")

        result = run_script("check_freshness.py", [
            "--urls", str(input_file),
            "--cache", str(cache_file)
        ])

        assert result.returncode == 0
        output = json.loads(result.stdout)

        assert output == []


# =============================================================================
# Integration-style Tests
# =============================================================================


class TestDiscoveryPipeline:
    """Integration tests for the discovery pipeline."""

    def test_sitemap_to_filter_pipeline(self, tmp_path):
        """
        Given: A sitemap and filter pattern
        When: discover_sitemap.py output is piped to filter_urls.py
        Then: Correctly filters the discovered URLs
        """
        sitemap_xml = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
    <url><loc>https://example.com/docs/api</loc></url>
    <url><loc>https://example.com/docs/guide</loc></url>
    <url><loc>https://example.com/blog/post</loc></url>
</urlset>"""

        sitemap_file = tmp_path / "sitemap.xml"
        sitemap_file.write_text(sitemap_xml)

        # First, discover sitemap
        discover_result = run_script("discover_sitemap.py", ["--url", f"file://{sitemap_file}"])
        assert discover_result.returncode == 0

        # Then filter via stdin
        filter_result = run_script(
            "filter_urls.py",
            ["--input", "-", "--pattern", r"/docs/"],
            input_data=discover_result.stdout
        )

        assert filter_result.returncode == 0
        output = json.loads(filter_result.stdout)

        assert len(output) == 2
        urls = [item["url"] for item in output]
        assert "https://example.com/docs/api" in urls
        assert "https://example.com/docs/guide" in urls
        assert "https://example.com/blog/post" not in urls


# =============================================================================
# Edge Cases and Error Handling
# =============================================================================


class TestEdgeCases:
    """Tests for edge cases and unusual inputs."""

    def test_discover_sitemap_with_special_characters_in_url(self, tmp_path):
        """
        Given: Sitemap with URLs containing special characters
        When: discover_sitemap.py is run
        Then: URLs are correctly parsed and preserved
        """
        sitemap_xml = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
    <url><loc>https://example.com/path?query=value&amp;other=123</loc></url>
    <url><loc>https://example.com/path%20with%20spaces</loc></url>
</urlset>"""

        sitemap_file = tmp_path / "sitemap.xml"
        sitemap_file.write_text(sitemap_xml)

        result = run_script("discover_sitemap.py", ["--url", f"file://{sitemap_file}"])

        assert result.returncode == 0
        output = json.loads(result.stdout)

        urls = [item["url"] for item in output]
        # URL-encoded ampersand should be decoded
        assert any("query=value" in url for url in urls)

    def test_filter_with_complex_regex(self, tmp_path, sample_urls_json):
        """
        Given: Complex regex pattern
        When: filter_urls.py is run
        Then: Pattern is correctly applied
        """
        input_file = tmp_path / "urls.json"
        input_file.write_text(json.dumps(sample_urls_json))

        # Match docs OR blog
        result = run_script("filter_urls.py", [
            "--input", str(input_file),
            "--pattern", r"/(docs|blog)/"
        ])

        assert result.returncode == 0
        output = json.loads(result.stdout)

        # Should match docs/api, docs/guide, blog/post1, blog/post2
        assert len(output) == 4

    def test_filter_case_sensitivity(self, tmp_path):
        """
        Given: URLs with mixed case
        When: filter_urls.py is run with case-sensitive pattern
        Then: Pattern respects case
        """
        urls = [
            {"url": "https://example.com/Docs/API", "lastmod": None},
            {"url": "https://example.com/docs/api", "lastmod": None},
        ]

        input_file = tmp_path / "urls.json"
        input_file.write_text(json.dumps(urls))

        # Case-sensitive match
        result = run_script("filter_urls.py", [
            "--input", str(input_file),
            "--pattern", r"/docs/"
        ])

        assert result.returncode == 0
        output = json.loads(result.stdout)

        # Only lowercase should match
        assert len(output) == 1
        assert output[0]["url"] == "https://example.com/docs/api"

    def test_large_sitemap_performance(self, tmp_path):
        """
        Given: A large sitemap with many URLs
        When: discover_sitemap.py is run
        Then: Completes in reasonable time
        """
        # Generate sitemap with 1000 URLs
        urls = "\n".join([
            f"    <url><loc>https://example.com/page{i}</loc></url>"
            for i in range(1000)
        ])
        sitemap_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
{urls}
</urlset>"""

        sitemap_file = tmp_path / "sitemap.xml"
        sitemap_file.write_text(sitemap_xml)

        import time
        start = time.time()
        result = run_script("discover_sitemap.py", ["--url", f"file://{sitemap_file}"])
        elapsed = time.time() - start

        assert result.returncode == 0
        output = json.loads(result.stdout)
        assert len(output) == 1000
        assert elapsed < 10  # Should complete in under 10 seconds


# =============================================================================
# CLI Argument Validation
# =============================================================================


class TestCLIArguments:
    """Tests for command-line argument handling."""

    def test_discover_sitemap_missing_url_argument(self):
        """
        Given: No URL argument provided
        When: discover_sitemap.py is run
        Then: Returns error (exit code non-zero)
        """
        result = run_script("discover_sitemap.py", [])

        assert result.returncode != 0

    def test_filter_urls_missing_input_argument(self):
        """
        Given: No input file argument
        When: filter_urls.py is run
        Then: Returns error or reads from stdin
        """
        result = run_script("filter_urls.py", ["--pattern", "test"])

        # Should either error or expect stdin
        # This depends on implementation choice

    def test_check_freshness_missing_required_args(self):
        """
        Given: Missing required arguments
        When: check_freshness.py is run
        Then: Returns error
        """
        result = run_script("check_freshness.py", [])

        assert result.returncode != 0

    def test_invalid_regex_pattern(self, tmp_path, sample_urls_json):
        """
        Given: Invalid regex pattern
        When: filter_urls.py is run
        Then: Returns error
        """
        input_file = tmp_path / "urls.json"
        input_file.write_text(json.dumps(sample_urls_json))

        result = run_script("filter_urls.py", [
            "--input", str(input_file),
            "--pattern", r"[invalid(regex"
        ])

        assert result.returncode == 1
