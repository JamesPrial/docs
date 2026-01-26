#!/usr/bin/env python3
"""
Parallel batch URL fetcher.

Usage:
    python fetch_batch.py --urls urls.json --output output_dir [--rate-limit 0.5] [--workers 4]

Reads a JSON file containing an array of URLs, fetches them in parallel with
rate limiting, and saves content to output directory preserving URL path structure.

Exit codes:
    0 = all success
    1 = error (failed to start or all failed)
    2 = partial success (some URLs failed)
"""

import argparse
import json
import ssl
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError


USER_AGENT = "Anthropic-Docs-Mirror/1.0"


def create_ssl_context() -> ssl.SSLContext:
    """Create SSL context with reasonable defaults."""
    ctx = ssl.create_default_context()
    # Try to load system certificates
    try:
        import certifi
        ctx.load_verify_locations(certifi.where())
    except ImportError:
        # certifi not available, use system defaults
        pass
    return ctx


class RateLimiter:
    """Thread-safe rate limiter."""

    def __init__(self, min_interval: float):
        self.min_interval = min_interval
        self.last_request_time = 0.0
        self.lock = Lock()

    def wait(self) -> None:
        """Wait if needed to respect rate limit."""
        with self.lock:
            now = time.time()
            elapsed = now - self.last_request_time
            if elapsed < self.min_interval:
                time.sleep(self.min_interval - elapsed)
            self.last_request_time = time.time()


def url_to_filepath(url: str) -> tuple[str, str]:
    """
    Convert URL to relative file path.

    Returns:
        Tuple of (relative_path, extension)
    """
    parsed = urlparse(url)
    path = parsed.path.strip("/")

    # Handle empty path
    if not path:
        path = "index"

    # Determine extension from path or content type hint
    if path.endswith(".md"):
        ext = ".md"
        path = path[:-3]  # Remove extension for clean path
    elif path.endswith(".html"):
        ext = ".html"
        path = path[:-5]
    else:
        # Default to .md for documentation
        ext = ".md"

    return path, ext


def fetch_url(
    url: str,
    timeout: int = 30,
    ssl_context: ssl.SSLContext | None = None
) -> tuple[bytes, dict]:
    """
    Fetch content from a URL, supporting both http(s) and file:// schemes.

    Returns:
        Tuple of (content_bytes, metadata_dict)
    """
    parsed = urlparse(url)

    if parsed.scheme == 'file':
        # Read local file
        file_path = parsed.path
        with open(file_path, 'rb') as f:
            content = f.read()

        metadata = {
            "url": url,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "status_code": 200,
            "content_type": "application/octet-stream",
            "size": len(content),
        }

        return content, metadata
    else:
        # Use urllib for http/https
        request = Request(url, headers={"User-Agent": USER_AGENT})

        with urlopen(request, timeout=timeout, context=ssl_context) as response:
            content = response.read()

            metadata = {
                "url": url,
                "fetched_at": datetime.now(timezone.utc).isoformat(),
                "status_code": response.status,
                "content_type": response.headers.get("Content-Type", ""),
                "size": len(content),
            }

            etag = response.headers.get("ETag")
            if etag:
                metadata["etag"] = etag

            last_modified = response.headers.get("Last-Modified")
            if last_modified:
                metadata["last_modified"] = last_modified

        return content, metadata


def fetch_and_save(
    url: str,
    output_dir: Path,
    rate_limiter: RateLimiter,
    ssl_context: ssl.SSLContext,
    timeout: int = 30
) -> tuple[str, dict | None, str | None]:
    """
    Fetch a URL and save to output directory.

    Returns:
        Tuple of (relative_path, metadata, error_message)
        If successful, error_message is None.
        If failed, metadata is None.
    """
    rate_limiter.wait()

    try:
        content, metadata = fetch_url(url, timeout=timeout, ssl_context=ssl_context)

        # Determine output path
        rel_path, ext = url_to_filepath(url)
        full_path = rel_path + ext

        # Create output file
        output_path = output_dir / full_path
        output_path.parent.mkdir(parents=True, exist_ok=True)

        with open(output_path, "wb") as f:
            f.write(content)

        return full_path, metadata, None

    except HTTPError as e:
        return "", None, f"HTTP Error {e.code}: {e.reason}"
    except URLError as e:
        return "", None, f"URL Error: {e.reason}"
    except TimeoutError:
        return "", None, "Timeout"
    except Exception as e:
        return "", None, str(e)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Parallel batch URL fetcher"
    )
    parser.add_argument(
        "--urls",
        type=Path,
        required=True,
        help="JSON file containing array of URLs"
    )
    parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help="Output directory"
    )
    parser.add_argument(
        "--rate-limit",
        type=float,
        default=0.5,
        help="Minimum seconds between requests (default: 0.5)"
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=4,
        help="Number of parallel workers (default: 4)"
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=30,
        help="Request timeout in seconds (default: 30)"
    )

    args = parser.parse_args()

    # Load URLs
    try:
        with open(args.urls, "r", encoding="utf-8") as f:
            urls = json.load(f)
        if not isinstance(urls, list):
            print("Error: URLs file must contain a JSON array", file=sys.stderr)
            return 1
    except FileNotFoundError:
        print(f"Error: URLs file not found: {args.urls}", file=sys.stderr)
        return 1
    except json.JSONDecodeError as e:
        print(f"Error: Invalid JSON in URLs file: {e}", file=sys.stderr)
        return 1

    if not urls:
        print("Warning: No URLs to fetch", file=sys.stderr)
        return 0

    # Create output directory
    args.output.mkdir(parents=True, exist_ok=True)

    # Initialize rate limiter and SSL context
    rate_limiter = RateLimiter(args.rate_limit)
    ssl_context = create_ssl_context()

    # Track results
    successful = {}
    failed = {}
    total = len(urls)

    print(f"Fetching {total} URLs with {args.workers} workers...", file=sys.stderr)

    # Fetch in parallel
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {
            executor.submit(
                fetch_and_save,
                url,
                args.output,
                rate_limiter,
                ssl_context,
                args.timeout
            ): url
            for url in urls
        }

        for i, future in enumerate(as_completed(futures), 1):
            url = futures[future]
            try:
                rel_path, metadata, error = future.result()

                if error:
                    failed[url] = error
                    print(f"[{i}/{total}] FAILED: {url} - {error}", file=sys.stderr)
                else:
                    successful[rel_path] = metadata
                    print(f"[{i}/{total}] OK: {rel_path}", file=sys.stderr)

            except Exception as e:
                failed[url] = str(e)
                print(f"[{i}/{total}] ERROR: {url} - {e}", file=sys.stderr)

    # Build files list with per-file info
    files_list = []

    # Add successful files
    for rel_path, metadata in successful.items():
        files_list.append({
            "path": rel_path,
            "url": metadata.get("url", ""),
            "success": True,
            "status": "success",
            "fetched_at": metadata.get("fetched_at", ""),
            "size": metadata.get("size", 0),
            "content_type": metadata.get("content_type", ""),
        })

    # Add failed files
    for url, error in failed.items():
        files_list.append({
            "path": "",
            "url": url,
            "success": False,
            "status": "failed",
            "error": error,
        })

    # Write metadata.json
    metadata_output = {
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "total": total,
        "successful": len(successful),
        "failed": len(failed),
        "files": files_list,
    }

    if failed:
        metadata_output["errors"] = failed

    metadata_path = args.output / "metadata.json"
    with open(metadata_path, "w", encoding="utf-8") as f:
        json.dump(metadata_output, f, indent=2)

    # Print summary
    print(f"\nCompleted: {len(successful)}/{total} successful", file=sys.stderr)
    if failed:
        print(f"Failed: {len(failed)} URLs", file=sys.stderr)

    # Determine exit code
    if len(successful) == 0 and len(failed) > 0:
        return 1  # All failed
    elif len(failed) > 0:
        return 2  # Partial success
    else:
        return 0  # All success


if __name__ == "__main__":
    sys.exit(main())
