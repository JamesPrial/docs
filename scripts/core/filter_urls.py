#!/usr/bin/env python3
"""
Filter URLs by regex pattern.

CLI: --input (urls.json), --pattern (regex), --output (filtered.json)
Pass-through if no pattern.
Exit codes: 0=success, 1=error
"""

import argparse
import json
import re
import sys


def log(message: str) -> None:
    """Print progress message to stderr."""
    print(message, file=sys.stderr)


def load_urls(input_path: str) -> list[dict]:
    """Load URLs from JSON file or stdin if input_path is '-'."""
    log(f"Loading URLs from: {input_path}")
    try:
        if input_path == "-":
            # Read from stdin
            urls = json.load(sys.stdin)
        else:
            with open(input_path, "r", encoding="utf-8") as f:
                urls = json.load(f)

        if not isinstance(urls, list):
            raise RuntimeError("Input JSON must be an array")

        log(f"Loaded {len(urls)} URLs")
        return urls

    except FileNotFoundError:
        raise RuntimeError(f"Input file not found: {input_path}")
    except json.JSONDecodeError as e:
        raise RuntimeError(f"Invalid JSON: {e}")


def filter_urls(urls: list[dict], pattern: str) -> list[dict]:
    """Filter URLs by regex pattern matching against the 'url' field."""
    log(f"Filtering with pattern: {pattern}")

    try:
        regex = re.compile(pattern)
    except re.error as e:
        raise RuntimeError(f"Invalid regex pattern: {e}")

    filtered = []
    for entry in urls:
        url = entry.get("url", "")
        if regex.search(url):
            filtered.append(entry)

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
        description="Filter URLs by regex pattern"
    )
    parser.add_argument(
        "--input",
        required=True,
        dest="input_path",
        help="Input JSON file with URL entries"
    )
    parser.add_argument(
        "--pattern",
        help="Regex pattern to filter URLs (pass-through if not provided)"
    )
    parser.add_argument(
        "--output",
        help="Output JSON file path (default: stdout)"
    )

    args = parser.parse_args()

    try:
        # Load URLs
        urls = load_urls(args.input_path)

        # Filter if pattern provided, otherwise pass-through
        if args.pattern:
            urls = filter_urls(urls, args.pattern)
        else:
            log("No pattern provided, passing through all URLs")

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
