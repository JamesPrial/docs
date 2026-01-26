#!/usr/bin/env python3
"""
Fetch single URL content (Unix filter style).

Usage:
    python fetch_url.py --url URL [--output FILE] [--timeout SECONDS]

Outputs raw content to stdout (or file if --output specified).
Saves ETag and Last-Modified to metadata sidecar file (.meta.json).

Exit codes:
    0 = success
    1 = error
"""

import argparse
import json
import ssl
import sys
from datetime import datetime, timezone
from pathlib import Path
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


def fetch_url(
    url: str,
    timeout: int = 30,
    ssl_context: ssl.SSLContext | None = None
) -> tuple[bytes, dict]:
    """
    Fetch content from a URL, supporting both http(s) and file:// schemes.

    Args:
        url: URL to fetch
        timeout: Request timeout in seconds
        ssl_context: SSL context for HTTPS requests

    Returns:
        Tuple of (content_bytes, metadata_dict)

    Raises:
        HTTPError, URLError, FileNotFoundError, IOError on failure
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

            # Capture caching headers if present
            etag = response.headers.get("ETag")
            if etag:
                metadata["etag"] = etag

            last_modified = response.headers.get("Last-Modified")
            if last_modified:
                metadata["last_modified"] = last_modified

        return content, metadata


def save_metadata(output_path: Path, metadata: dict) -> None:
    """Save metadata to sidecar .meta.json file."""
    meta_path = output_path.with_suffix(output_path.suffix + ".meta.json")
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Fetch single URL content (Unix filter style)"
    )
    parser.add_argument(
        "--url",
        required=True,
        help="URL to fetch"
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Output file (default: stdout)"
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=30,
        help="Request timeout in seconds (default: 30)"
    )

    args = parser.parse_args()

    try:
        ssl_context = create_ssl_context()
        content, metadata = fetch_url(
            args.url,
            timeout=args.timeout,
            ssl_context=ssl_context
        )

        if args.output:
            # Write content to file
            args.output.parent.mkdir(parents=True, exist_ok=True)
            with open(args.output, "wb") as f:
                f.write(content)
            # Save metadata sidecar
            save_metadata(args.output, metadata)
        else:
            # Write to stdout
            sys.stdout.buffer.write(content)
            # Print metadata to stderr for debugging
            print(f"\n--- Metadata ---", file=sys.stderr)
            print(json.dumps(metadata, indent=2), file=sys.stderr)

        return 0

    except HTTPError as e:
        print(f"HTTP Error {e.code}: {e.reason} for URL: {args.url}", file=sys.stderr)
        return 1
    except URLError as e:
        print(f"URL Error: {e.reason} for URL: {args.url}", file=sys.stderr)
        return 1
    except TimeoutError:
        print(f"Timeout fetching URL: {args.url}", file=sys.stderr)
        return 1
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
