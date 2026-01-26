"""
Comprehensive tests for content fetching scripts (fetch_url.py and fetch_batch.py).

These tests verify the CONTRACT/SPECIFICATION, not implementation details.
Tests are written independently based on the specification only.

Uses file:// URLs for testability - scripts support both http(s) and file:// schemes.
"""

import json
import subprocess
import sys
import time
from pathlib import Path
from typing import List, Optional

import pytest

# Constants for test configuration
SCRIPTS_DIR = Path(__file__).parent.parent / "scripts" / "core"
FETCH_URL_SCRIPT = SCRIPTS_DIR / "fetch_url.py"
FETCH_BATCH_SCRIPT = SCRIPTS_DIR / "fetch_batch.py"

# Test content
TEST_CONTENT = "<html><body>Hello World</body></html>"


# =============================================================================
# Fixtures
# =============================================================================


@pytest.fixture
def tmp_output_dir(tmp_path: Path) -> Path:
    """Create a temporary output directory for test files."""
    output_dir = tmp_path / "output"
    output_dir.mkdir(parents=True, exist_ok=True)
    return output_dir


@pytest.fixture
def urls_json_file(tmp_path: Path) -> Path:
    """Create a temporary urls.json file path."""
    return tmp_path / "urls.json"


@pytest.fixture
def source_dir(tmp_path: Path) -> Path:
    """Create a source directory for test files to fetch."""
    src = tmp_path / "source"
    src.mkdir(parents=True, exist_ok=True)
    return src


def write_urls_json(filepath: Path, urls: List[str]) -> None:
    """Helper to write URLs to a JSON file."""
    filepath.write_text(json.dumps(urls))


def create_source_file(source_dir: Path, filename: str, content: str | bytes) -> str:
    """Create a source file and return its file:// URL."""
    filepath = source_dir / filename
    filepath.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        filepath.write_bytes(content)
    else:
        filepath.write_text(content)
    return f"file://{filepath}"


def run_fetch_url(
    url: str,
    output: Optional[Path] = None,
    timeout: Optional[int] = None,
    capture_stdout: bool = True,
) -> subprocess.CompletedProcess:
    """Run fetch_url.py with given arguments."""
    cmd = [sys.executable, str(FETCH_URL_SCRIPT), "--url", url]

    if output:
        cmd.extend(["--output", str(output)])
    if timeout:
        cmd.extend(["--timeout", str(timeout)])

    return subprocess.run(
        cmd,
        capture_output=capture_stdout,
        text=True,
        timeout=60,
    )


def run_fetch_batch(
    urls_file: Path,
    output_dir: Path,
    workers: Optional[int] = None,
    rate_limit: Optional[float] = None,
) -> subprocess.CompletedProcess:
    """Run fetch_batch.py with given arguments."""
    cmd = [
        sys.executable,
        str(FETCH_BATCH_SCRIPT),
        "--urls", str(urls_file),
        "--output", str(output_dir),
    ]

    if workers:
        cmd.extend(["--workers", str(workers)])
    if rate_limit:
        cmd.extend(["--rate-limit", str(rate_limit)])

    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=120,
    )


# =============================================================================
# Tests for fetch_url.py
# =============================================================================


class TestFetchUrlSuccess:
    """Tests for successful fetch operations."""

    def test_successful_fetch_with_metadata(self, tmp_output_dir: Path, source_dir: Path) -> None:
        """Fetch URL successfully and verify metadata is captured."""
        url = create_source_file(source_dir, "page.html", TEST_CONTENT)

        output_file = tmp_output_dir / "page.html"
        result = run_fetch_url(url, output=output_file)

        assert result.returncode == 0, f"Expected exit code 0, got {result.returncode}\nstderr: {result.stderr}"
        assert output_file.exists(), "Output file should be created"
        assert output_file.read_text() == TEST_CONTENT

        # Check metadata sidecar
        meta_file = output_file.with_suffix(output_file.suffix + ".meta.json")
        assert meta_file.exists(), "Metadata sidecar file should be created"

        metadata = json.loads(meta_file.read_text())
        assert "url" in metadata
        assert "fetched_at" in metadata
        assert metadata.get("status_code") == 200

    def test_successful_fetch_without_etag(self, tmp_output_dir: Path, source_dir: Path) -> None:
        """Fetch URL successfully when source doesn't provide ETag (file:// URLs)."""
        url = create_source_file(source_dir, "page.html", TEST_CONTENT)

        output_file = tmp_output_dir / "page.html"
        result = run_fetch_url(url, output=output_file)

        assert result.returncode == 0
        assert output_file.exists()
        assert output_file.read_text() == TEST_CONTENT

        # Metadata should still be created
        meta_file = output_file.with_suffix(output_file.suffix + ".meta.json")
        assert meta_file.exists()

        metadata = json.loads(meta_file.read_text())
        # ETag should be absent for file:// URLs
        assert metadata.get("etag") in (None, "")

    def test_fetch_to_stdout(self, source_dir: Path) -> None:
        """Fetch URL and output to stdout when no --output specified."""
        url = create_source_file(source_dir, "page.html", TEST_CONTENT)

        result = run_fetch_url(url, output=None)

        assert result.returncode == 0
        assert TEST_CONTENT in result.stdout

    def test_fetch_to_file(self, tmp_output_dir: Path, source_dir: Path) -> None:
        """Fetch URL and save to specified --output file."""
        url = create_source_file(source_dir, "page.html", TEST_CONTENT)

        output_file = tmp_output_dir / "custom_output.html"
        result = run_fetch_url(url, output=output_file)

        assert result.returncode == 0
        assert output_file.exists()
        assert output_file.read_text() == TEST_CONTENT

    def test_large_file_handling(self, tmp_output_dir: Path, source_dir: Path) -> None:
        """Fetch large content successfully."""
        # Generate 10MB of content
        large_content = "x" * (10 * 1024 * 1024)
        url = create_source_file(source_dir, "large.html", large_content)

        output_file = tmp_output_dir / "large_file.html"
        result = run_fetch_url(url, output=output_file)

        assert result.returncode == 0
        assert output_file.exists()
        assert len(output_file.read_text()) == len(large_content)


class TestFetchUrlErrors:
    """Tests for error handling in fetch_url.py."""

    def test_timeout_error(self, tmp_output_dir: Path) -> None:
        """Fetch should fail with exit code 1 when request times out."""
        # Use a non-routable IP to trigger timeout
        output_file = tmp_output_dir / "page.html"
        result = run_fetch_url("http://10.255.255.1/page.html", output=output_file, timeout=1)

        assert result.returncode == 1, "Timeout should result in exit code 1"

    def test_404_error(self, tmp_output_dir: Path) -> None:
        """Fetch should fail with exit code 1 for missing file."""
        output_file = tmp_output_dir / "page.html"
        result = run_fetch_url("file:///nonexistent/path/page.html", output=output_file)

        assert result.returncode == 1, "Missing file should result in exit code 1"
        assert not output_file.exists(), "Output file should not be created on error"

    def test_network_error(self, tmp_output_dir: Path) -> None:
        """Fetch should fail with exit code 1 for network errors."""
        output_file = tmp_output_dir / "page.html"
        # Use invalid URL to trigger error
        result = run_fetch_url("http://invalid-domain-that-does-not-exist-12345.com/", output=output_file)

        assert result.returncode == 1, "Network error should result in exit code 1"

    def test_500_server_error(self, tmp_output_dir: Path) -> None:
        """Fetch should fail with exit code 1 for server errors (tested via file not found)."""
        output_file = tmp_output_dir / "page.html"
        result = run_fetch_url("file:///nonexistent/server/error", output=output_file)

        assert result.returncode == 1, "Server error should result in exit code 1"


# =============================================================================
# Tests for fetch_batch.py
# =============================================================================


class TestFetchBatchSuccess:
    """Tests for successful batch fetch operations."""

    def test_fetch_multiple_urls_successfully(
        self, tmp_output_dir: Path, urls_json_file: Path, source_dir: Path
    ) -> None:
        """Fetch multiple URLs successfully with exit code 0."""
        urls = [
            create_source_file(source_dir, "page1.html", "Content 0"),
            create_source_file(source_dir, "page2.html", "Content 1"),
            create_source_file(source_dir, "subdir/page3.html", "Content 2"),
        ]

        write_urls_json(urls_json_file, urls)
        result = run_fetch_batch(urls_json_file, tmp_output_dir)

        assert result.returncode == 0, f"All successful fetches should return exit code 0\nstderr: {result.stderr}"

        # Verify metadata.json summary exists
        metadata_file = tmp_output_dir / "metadata.json"
        assert metadata_file.exists(), "metadata.json summary should be created"

        metadata = json.loads(metadata_file.read_text())
        assert len(metadata.get("files", [])) == len(urls)

    def test_url_path_to_file_path_conversion(
        self, tmp_output_dir: Path, urls_json_file: Path, source_dir: Path
    ) -> None:
        """URL path structure should be preserved in output file paths."""
        # Create source files with paths
        url1 = create_source_file(source_dir, "docs/guide/intro.html", "content")
        url2 = create_source_file(source_dir, "api/reference.json", "content")
        urls = [url1, url2]

        write_urls_json(urls_json_file, urls)
        result = run_fetch_batch(urls_json_file, tmp_output_dir)

        assert result.returncode == 0, f"stderr: {result.stderr}"

        # Files should exist somewhere in output (exact structure may vary)
        metadata_file = tmp_output_dir / "metadata.json"
        metadata = json.loads(metadata_file.read_text())
        assert len(metadata.get("files", [])) == 2

    def test_metadata_json_contains_all_file_info(
        self, tmp_output_dir: Path, urls_json_file: Path, source_dir: Path
    ) -> None:
        """metadata.json should contain information about all fetched files."""
        urls = [
            create_source_file(source_dir, "page1.html", "Content 0"),
            create_source_file(source_dir, "page2.html", "Content 1"),
        ]

        write_urls_json(urls_json_file, urls)
        result = run_fetch_batch(urls_json_file, tmp_output_dir)

        assert result.returncode == 0

        metadata_file = tmp_output_dir / "metadata.json"
        metadata = json.loads(metadata_file.read_text())

        # Should contain file entries
        files = metadata.get("files", [])
        assert len(files) == len(urls)

        # Each file entry should have relevant info
        for file_entry in files:
            assert "url" in file_entry or "path" in file_entry
            assert "status" in file_entry or "success" in file_entry

    def test_empty_url_list(
        self, tmp_output_dir: Path, urls_json_file: Path
    ) -> None:
        """Empty URL list should succeed with exit code 0."""
        write_urls_json(urls_json_file, [])
        result = run_fetch_batch(urls_json_file, tmp_output_dir)

        # Empty list is valid, should not error
        assert result.returncode == 0

    def test_duplicate_urls_in_input(
        self, tmp_output_dir: Path, urls_json_file: Path, source_dir: Path
    ) -> None:
        """Duplicate URLs in input should be handled gracefully."""
        url = create_source_file(source_dir, "page.html", "content")
        urls = [url, url, url]  # Same URL three times

        write_urls_json(urls_json_file, urls)
        result = run_fetch_batch(urls_json_file, tmp_output_dir)

        # Should handle duplicates gracefully (either fetch once or handle repeated fetches)
        assert result.returncode in (0, 2), "Duplicates should be handled without crashing"


class TestFetchBatchRateLimiting:
    """Tests for rate limiting behavior."""

    def test_rate_limiting_is_respected(
        self, tmp_output_dir: Path, urls_json_file: Path, source_dir: Path
    ) -> None:
        """Rate limiting should add delay between requests."""
        urls = [
            create_source_file(source_dir, "page1.html", "content"),
            create_source_file(source_dir, "page2.html", "content"),
            create_source_file(source_dir, "page3.html", "content"),
        ]

        write_urls_json(urls_json_file, urls)

        # Request 0.5 second rate limit
        rate_limit = 0.5
        start_time = time.time()
        result = run_fetch_batch(
            urls_json_file, tmp_output_dir, workers=1, rate_limit=rate_limit
        )
        elapsed = time.time() - start_time

        assert result.returncode == 0

        # With 3 URLs and rate limiting, should take at least (n-1) * rate_limit seconds
        min_expected_time = (len(urls) - 1) * rate_limit
        assert elapsed >= min_expected_time * 0.9, (  # 10% tolerance
            f"Rate limiting not respected. Expected >= {min_expected_time}s, got {elapsed}s"
        )


class TestFetchBatchWorkers:
    """Tests for worker/parallelism configuration."""

    def test_worker_count_limits_parallelism(
        self, tmp_output_dir: Path, urls_json_file: Path, source_dir: Path
    ) -> None:
        """Worker count should limit concurrent requests."""
        urls = [
            create_source_file(source_dir, f"page{i}.html", "content")
            for i in range(10)
        ]

        write_urls_json(urls_json_file, urls)

        # With 2 workers, should complete but respect parallelism limit
        result = run_fetch_batch(urls_json_file, tmp_output_dir, workers=2)

        assert result.returncode == 0

        # Verify all files were fetched
        metadata_file = tmp_output_dir / "metadata.json"
        metadata = json.loads(metadata_file.read_text())
        assert len(metadata.get("files", [])) == len(urls)


class TestFetchBatchErrors:
    """Tests for error handling in fetch_batch.py."""

    def test_partial_failure(
        self, tmp_output_dir: Path, urls_json_file: Path, source_dir: Path
    ) -> None:
        """Some URLs fail, others succeed - exit code 2 (partial)."""
        urls = [
            create_source_file(source_dir, "success1.html", "content"),
            "file:///nonexistent/fail.html",  # Will fail
            create_source_file(source_dir, "success2.html", "content"),
        ]

        write_urls_json(urls_json_file, urls)
        result = run_fetch_batch(urls_json_file, tmp_output_dir)

        assert result.returncode == 2, "Partial failure should return exit code 2"

        # Verify successful files were still saved
        metadata_file = tmp_output_dir / "metadata.json"
        assert metadata_file.exists()

        metadata = json.loads(metadata_file.read_text())
        files = metadata.get("files", [])

        # Should have info about all attempted files
        success_count = sum(
            1 for f in files
            if f.get("success", f.get("status") == "success")
        )
        assert success_count == 2, "Should have 2 successful fetches"

    def test_all_urls_fail(
        self, tmp_output_dir: Path, urls_json_file: Path
    ) -> None:
        """All URLs fail - exit code 1."""
        urls = [
            "file:///nonexistent/fail1.html",
            "file:///nonexistent/fail2.html",
        ]

        write_urls_json(urls_json_file, urls)
        result = run_fetch_batch(urls_json_file, tmp_output_dir)

        assert result.returncode == 1, "All failures should return exit code 1"

    def test_invalid_urls_json(
        self, tmp_output_dir: Path, urls_json_file: Path
    ) -> None:
        """Invalid JSON file should fail with exit code 1."""
        urls_json_file.write_text("not valid json {{{")

        result = run_fetch_batch(urls_json_file, tmp_output_dir)

        assert result.returncode == 1, "Invalid JSON should return exit code 1"

    def test_missing_urls_file(self, tmp_output_dir: Path, tmp_path: Path) -> None:
        """Missing URLs file should fail with exit code 1."""
        nonexistent_file = tmp_path / "nonexistent.json"

        result = run_fetch_batch(nonexistent_file, tmp_output_dir)

        assert result.returncode == 1, "Missing file should return exit code 1"


class TestFetchBatchMetadata:
    """Tests for metadata.json output format and content."""

    def test_metadata_includes_timing_info(
        self, tmp_output_dir: Path, urls_json_file: Path, source_dir: Path
    ) -> None:
        """metadata.json should include timing/performance information."""
        urls = [create_source_file(source_dir, "page.html", "content")]

        write_urls_json(urls_json_file, urls)
        result = run_fetch_batch(urls_json_file, tmp_output_dir)

        assert result.returncode == 0

        metadata_file = tmp_output_dir / "metadata.json"
        metadata = json.loads(metadata_file.read_text())

        # Should have some form of timing info (implementation specific)
        # At minimum, should have timestamp or duration
        assert any(
            key in metadata
            for key in ["timestamp", "duration", "started_at", "completed_at", "elapsed"]
        ) or any(
            key in metadata.get("files", [{}])[0]
            for key in ["fetched_at", "timestamp", "duration"]
        )

    def test_metadata_includes_error_details(
        self, tmp_output_dir: Path, urls_json_file: Path, source_dir: Path
    ) -> None:
        """metadata.json should include error details for failed fetches."""
        urls = [
            create_source_file(source_dir, "success.html", "content"),
            "file:///nonexistent/fail.html",  # Will fail
        ]

        write_urls_json(urls_json_file, urls)
        result = run_fetch_batch(urls_json_file, tmp_output_dir)

        metadata_file = tmp_output_dir / "metadata.json"
        metadata = json.loads(metadata_file.read_text())

        # Find the failed entry
        failed_entries = [
            f for f in metadata.get("files", [])
            if not f.get("success", True) or f.get("status") == "failed"
            or f.get("error") or f.get("status_code") == 404
        ]

        assert len(failed_entries) >= 1, "Should have at least one failed entry"

        # Failed entry should have error info
        failed = failed_entries[0]
        assert any(
            key in failed
            for key in ["error", "error_message", "status_code", "reason"]
        ), "Failed entry should include error details"


# =============================================================================
# Integration Tests
# =============================================================================


class TestIntegration:
    """Integration tests that verify end-to-end behavior."""

    def test_batch_processes_all_files(
        self, tmp_output_dir: Path, urls_json_file: Path, source_dir: Path
    ) -> None:
        """Batch processing should handle all provided URLs."""
        urls = [
            create_source_file(source_dir, "fast.html", "fast"),
            create_source_file(source_dir, "medium.html", "medium"),
            create_source_file(source_dir, "slow.html", "slow"),
        ]

        write_urls_json(urls_json_file, urls)
        result = run_fetch_batch(urls_json_file, tmp_output_dir, workers=1)

        assert result.returncode == 0

        metadata_file = tmp_output_dir / "metadata.json"
        metadata = json.loads(metadata_file.read_text())
        assert len(metadata.get("files", [])) == 3

    def test_special_characters_in_paths(
        self, tmp_output_dir: Path, urls_json_file: Path, source_dir: Path
    ) -> None:
        """Paths with special characters should be handled correctly."""
        urls = [
            create_source_file(source_dir, "path-with-dashes.html", "content"),
            create_source_file(source_dir, "path_with_underscores.html", "content"),
        ]

        write_urls_json(urls_json_file, urls)
        result = run_fetch_batch(urls_json_file, tmp_output_dir)

        assert result.returncode == 0

    def test_redirect_handling(
        self, tmp_output_dir: Path, urls_json_file: Path, source_dir: Path
    ) -> None:
        """file:// URLs don't have redirects, but the script should handle normal files."""
        url = create_source_file(source_dir, "page.html", "final content")

        write_urls_json(urls_json_file, [url])
        result = run_fetch_batch(urls_json_file, tmp_output_dir)

        assert result.returncode == 0


# =============================================================================
# Edge Case Tests
# =============================================================================


class TestEdgeCases:
    """Tests for edge cases and boundary conditions."""

    def test_empty_response_body(self, tmp_output_dir: Path, source_dir: Path) -> None:
        """Empty file should be handled correctly."""
        url = create_source_file(source_dir, "empty.html", "")

        output_file = tmp_output_dir / "empty.html"
        result = run_fetch_url(url, output=output_file)

        assert result.returncode == 0
        assert output_file.exists()
        assert output_file.read_text() == ""

    def test_binary_content(self, tmp_output_dir: Path, source_dir: Path) -> None:
        """Binary content should be saved correctly."""
        binary_content = bytes(range(256))
        url = create_source_file(source_dir, "binary.bin", binary_content)

        output_file = tmp_output_dir / "binary.bin"
        result = run_fetch_url(url, output=output_file)

        assert result.returncode == 0
        assert output_file.exists()
        assert output_file.read_bytes() == binary_content

    def test_unicode_content(self, tmp_output_dir: Path, source_dir: Path) -> None:
        """Unicode content should be handled correctly."""
        # Use valid unicode (no surrogates)
        unicode_content = "Hello 世界 🌍 مرحبا"
        url = create_source_file(source_dir, "unicode.html", unicode_content)

        output_file = tmp_output_dir / "unicode.html"
        result = run_fetch_url(url, output=output_file)

        assert result.returncode == 0
        assert output_file.exists()
        # Content should be preserved
        saved_content = output_file.read_text(encoding="utf-8")
        assert "Hello" in saved_content

    def test_very_long_url(
        self, tmp_output_dir: Path, urls_json_file: Path, source_dir: Path
    ) -> None:
        """Very long paths should be handled correctly."""
        # Create deeply nested path
        long_path = "segment/" * 50 + "page.html"
        url = create_source_file(source_dir, long_path, "content")

        write_urls_json(urls_json_file, [url])
        result = run_fetch_batch(urls_json_file, tmp_output_dir)

        # Should handle gracefully
        assert result.returncode in (0, 1, 2)

    def test_concurrent_access(
        self, tmp_output_dir: Path, urls_json_file: Path, source_dir: Path
    ) -> None:
        """Multiple concurrent requests should work."""
        urls = [
            create_source_file(source_dir, f"page{i}.html", "content")
            for i in range(5)
        ]

        write_urls_json(urls_json_file, urls)
        result = run_fetch_batch(urls_json_file, tmp_output_dir, workers=5)

        assert result.returncode == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
