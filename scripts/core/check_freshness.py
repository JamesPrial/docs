#!/usr/bin/env python3
"""
Detect changed URLs via ETags and content hashes.

CLI: --urls (json), --cache (dir), --output (changed.json)
Load cache/etags.json and cache/hashes.json.
Use HEAD requests for ETag comparison.
Output only changed URLs.
Update cache files.
Exit codes: 0=success (has changes), 1=error, 2=no changes
"""

import argparse
import hashlib
import json
import os
import sys
from urllib.parse import urlparse

import requests


def log(message: str) -> None:
    """Print progress message to stderr."""
    print(message, file=sys.stderr)


def load_urls(urls_path: str) -> list[dict]:
    """Load URLs from JSON file."""
    log(f"Loading URLs from: {urls_path}")
    try:
        with open(urls_path, "r", encoding="utf-8") as f:
            urls = json.load(f)

        if not isinstance(urls, list):
            raise RuntimeError("Input JSON must be an array")

        log(f"Loaded {len(urls)} URLs")
        return urls

    except FileNotFoundError:
        raise RuntimeError(f"Input file not found: {urls_path}")
    except json.JSONDecodeError as e:
        raise RuntimeError(f"Invalid JSON: {e}")


def load_cache(cache_path: str) -> dict:
    """Load cache file, returning empty dict if not found."""
    if os.path.exists(cache_path):
        try:
            with open(cache_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError):
            log(f"Warning: Could not load cache from {cache_path}, starting fresh")
    return {}


def save_cache(cache_path: str, data: dict) -> None:
    """Save cache data to file."""
    parent_dir = os.path.dirname(cache_path)
    if parent_dir:
        os.makedirs(parent_dir, exist_ok=True)
    with open(cache_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def get_etag(url: str) -> str | None:
    """Fetch ETag for URL using HEAD request."""
    headers = {"User-Agent": "AnthropicDocsFetcher/1.0"}
    try:
        response = requests.head(url, headers=headers, timeout=15, allow_redirects=True)
        etag = response.headers.get("ETag")
        return etag.strip('"\'') if etag else None
    except requests.exceptions.RequestException:
        return None


def get_content_hash(url: str) -> str | None:
    """Fetch content and compute SHA256 hash, supporting both http(s) and file:// schemes."""
    parsed = urlparse(url)

    if parsed.scheme == 'file':
        # Read local file
        file_path = parsed.path
        try:
            with open(file_path, 'rb') as f:
                content = f.read()
            return hashlib.sha256(content).hexdigest()
        except (FileNotFoundError, IOError):
            return None
    else:
        # Use requests for http/https
        headers = {"User-Agent": "AnthropicDocsFetcher/1.0"}
        try:
            response = requests.get(url, headers=headers, timeout=30)
            response.raise_for_status()
            return hashlib.sha256(response.content).hexdigest()
        except requests.exceptions.RequestException:
            return None


def check_url_freshness(
    url: str,
    etags_cache: dict,
    hashes_cache: dict
) -> tuple[bool, str | None, str | None]:
    """
    Check if URL has changed.
    Returns: (is_changed, new_etag, new_hash)

    For file:// URLs, ETags are not available so we always use content hash comparison.
    """
    parsed = urlparse(url)
    cached_etag = etags_cache.get(url)
    cached_hash = hashes_cache.get(url)

    # For file:// URLs, skip ETag check (not available for local files)
    if parsed.scheme == 'file':
        new_hash = get_content_hash(url)
        if new_hash:
            if cached_hash and new_hash == cached_hash:
                # Hash unchanged
                return False, None, new_hash
            else:
                # Hash changed or new file
                return True, None, new_hash
        # Could not check - treat as changed to be safe
        return True, None, None

    # For HTTP(S) URLs, first try ETag (faster, uses HEAD request)
    new_etag = get_etag(url)

    if new_etag:
        if cached_etag and new_etag == cached_etag:
            # ETag unchanged
            return False, new_etag, cached_hash
        elif cached_etag and new_etag != cached_etag:
            # ETag changed
            return True, new_etag, None
        else:
            # No cached ETag, need to check hash
            pass

    # Fall back to content hash
    new_hash = get_content_hash(url)

    if new_hash:
        if cached_hash and new_hash == cached_hash:
            # Hash unchanged
            return False, new_etag, new_hash
        else:
            # Hash changed or new URL
            return True, new_etag, new_hash

    # Could not check - treat as changed to be safe
    return True, new_etag, new_hash


def output_results(urls: list[dict], output_path: str | None) -> None:
    """Output URLs as JSON to file or stdout."""
    json_output = json.dumps(urls, indent=2)

    if output_path:
        log(f"Writing {len(urls)} changed URLs to: {output_path}")
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(json_output)
    else:
        print(json_output)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Detect changed URLs via ETags and content hashes"
    )
    parser.add_argument(
        "--urls",
        required=True,
        help="Input JSON file with URL entries"
    )
    parser.add_argument(
        "--cache",
        required=True,
        help="Cache JSON file for ETags and content hashes"
    )
    parser.add_argument(
        "--output",
        help="Output JSON file path (default: stdout)"
    )

    args = parser.parse_args()

    try:
        # Load URLs
        urls = load_urls(args.urls)

        # Load cache (single file with combined etag/hash data)
        cache = load_cache(args.cache)

        # Build separate lookups for ETags and hashes
        etags_cache = {}
        hashes_cache = {}
        for url, data in cache.items():
            if isinstance(data, dict):
                if data.get("etag"):
                    # Strip quotes for consistent comparison
                    etags_cache[url] = data["etag"].strip('"\'')
                if data.get("content_hash"):
                    hashes_cache[url] = data["content_hash"]

        log(f"Loaded {len(etags_cache)} cached ETags, {len(hashes_cache)} cached hashes")

        # Check each URL
        changed_urls = []
        new_cache = dict(cache)

        total = len(urls)
        for i, entry in enumerate(urls, 1):
            url = entry.get("url", "")
            if not url:
                continue

            log(f"[{i}/{total}] Checking: {url}")

            is_changed, etag, content_hash = check_url_freshness(
                url, etags_cache, hashes_cache
            )

            # Update cache entry
            if url not in new_cache:
                new_cache[url] = {}
            if etag:
                new_cache[url]["etag"] = etag
            if content_hash:
                new_cache[url]["content_hash"] = content_hash

            if is_changed:
                log(f"  -> Changed")
                changed_urls.append(entry)
            else:
                log(f"  -> Unchanged")

        # Save updated cache
        log("Saving updated caches...")
        save_cache(args.cache, new_cache)

        # Output results
        output_results(changed_urls, args.output)

        # Return appropriate exit code
        # 0 = success (including empty input or has changes)
        # 2 = no changes detected (when there were URLs to check)
        if not urls:
            log("Done: No URLs to check")
            return 0
        elif changed_urls:
            log(f"Done: {len(changed_urls)} URLs changed")
            return 0
        else:
            log("Done: No changes detected")
            return 2

    except RuntimeError as e:
        log(f"Error: {e}")
        return 1
    except Exception as e:
        log(f"Unexpected error: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
