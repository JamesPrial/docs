#!/usr/bin/env python3
"""
Parse sitemap.xml and extract URLs.

CLI: --url (sitemap URL), --filter (optional regex), --output (json file)
Output: urls.json with array of {url, lastmod} objects
Exit codes: 0=success, 1=error
"""

import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from urllib.parse import urlparse

import requests


def log(message: str) -> None:
    """Print progress message to stderr."""
    print(message, file=sys.stderr)


def fetch_sitemap(url: str) -> str:
    """Fetch sitemap XML content from URL, supporting both http(s) and file:// schemes."""
    log(f"Fetching sitemap from: {url}")
    parsed = urlparse(url)

    if parsed.scheme == 'file':
        # Read local file
        file_path = parsed.path
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            log(f"Read {len(content)} bytes from local file")
            return content
        except FileNotFoundError:
            raise RuntimeError(f"File not found: {file_path}")
        except IOError as e:
            raise RuntimeError(f"File read error: {e}")
    else:
        # Use requests for http/https
        headers = {"User-Agent": "AnthropicDocsFetcher/1.0"}
        try:
            response = requests.get(url, headers=headers, timeout=30)
            response.raise_for_status()
            content = response.text
            log(f"Fetched {len(content)} bytes")
            return content
        except requests.exceptions.HTTPError as e:
            raise RuntimeError(f"HTTP error: {e}")
        except requests.exceptions.RequestException as e:
            raise RuntimeError(f"Request error: {e}")


def parse_sitemap(xml_content: str) -> list[dict]:
    """
    Parse sitemap XML and extract URLs with lastmod dates.
    Handles XML namespaces properly.
    """
    urls = []

    try:
        root = ET.fromstring(xml_content)
    except ET.ParseError as e:
        raise RuntimeError(f"XML parse error: {e}")

    # Handle XML namespaces - sitemap namespace is typically the default
    # Common namespaces: http://www.sitemaps.org/schemas/sitemap/0.9
    namespace = ""
    if root.tag.startswith("{"):
        namespace = root.tag.split("}")[0] + "}"

    log(f"Detected namespace: {namespace or '(none)'}")

    # Find all <url> elements
    url_elements = root.findall(f".//{namespace}url")
    log(f"Found {len(url_elements)} URL elements")

    for url_elem in url_elements:
        loc_elem = url_elem.find(f"{namespace}loc")
        lastmod_elem = url_elem.find(f"{namespace}lastmod")

        if loc_elem is not None and loc_elem.text:
            url_entry = {
                "url": loc_elem.text.strip(),
                "lastmod": lastmod_elem.text.strip() if lastmod_elem is not None and lastmod_elem.text else None
            }
            urls.append(url_entry)

    return urls


def filter_urls(urls: list[dict], pattern: str) -> list[dict]:
    """Filter URLs by regex pattern."""
    log(f"Filtering URLs with pattern: {pattern}")
    try:
        regex = re.compile(pattern)
    except re.error as e:
        raise RuntimeError(f"Invalid regex pattern: {e}")

    filtered = [u for u in urls if regex.search(u["url"])]
    log(f"Filtered from {len(urls)} to {len(filtered)} URLs")
    return filtered


def output_results(urls: list[dict], output_path: str | None) -> None:
    """Output URLs as JSON to file or stdout."""
    json_output = json.dumps(urls, indent=2)

    if output_path:
        log(f"Writing {len(urls)} URLs to: {output_path}")
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(json_output)
    else:
        print(json_output)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Parse sitemap.xml and extract URLs"
    )
    parser.add_argument(
        "--url",
        required=True,
        help="Sitemap URL to fetch and parse"
    )
    parser.add_argument(
        "--filter",
        dest="filter_pattern",
        help="Optional regex pattern to filter URLs"
    )
    parser.add_argument(
        "--output",
        help="Output JSON file path (default: stdout)"
    )

    args = parser.parse_args()

    try:
        # Fetch sitemap
        xml_content = fetch_sitemap(args.url)

        # Parse URLs
        urls = parse_sitemap(xml_content)
        log(f"Parsed {len(urls)} URLs from sitemap")

        # Filter if pattern provided
        if args.filter_pattern:
            urls = filter_urls(urls, args.filter_pattern)

        # Output results
        output_results(urls, args.output)

        log("Done")
        return 0

    except RuntimeError as e:
        log(f"Error: {e}")
        return 1
    except Exception as e:
        log(f"Unexpected error: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
