#!/usr/bin/env python3
"""
Validate single Markdown file.

CLI tool for validating Markdown files. Checks for non-empty content,
valid frontmatter, and optionally broken internal links.

Exit codes:
    0 - Valid
    1 - Invalid
"""

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

import yaml


def parse_frontmatter(content: str) -> tuple[dict[str, Any] | None, str, str | None]:
    """Parse YAML frontmatter from Markdown content.

    Args:
        content: Markdown content with possible frontmatter.

    Returns:
        Tuple of (frontmatter_dict, body_content, error_message).
        frontmatter_dict is None if no frontmatter or invalid.
        error_message is set if YAML parsing failed.
    """
    if not content.strip().startswith("---"):
        return None, content, None

    lines = content.split("\n")
    in_frontmatter = False
    frontmatter_lines = []
    end_index = 0

    for i, line in enumerate(lines):
        if line.strip() == "---":
            if not in_frontmatter:
                in_frontmatter = True
            else:
                end_index = i + 1
                break
        elif in_frontmatter:
            frontmatter_lines.append(line)

    if not frontmatter_lines or end_index == 0:
        return None, content, None

    try:
        frontmatter = yaml.safe_load("\n".join(frontmatter_lines))
        if not isinstance(frontmatter, dict):
            return None, content, "Frontmatter is not a valid YAML mapping"
        body = "\n".join(lines[end_index:])
        return frontmatter, body, None
    except yaml.YAMLError as e:
        return None, content, f"Malformed YAML in frontmatter: {e}"


def extract_internal_links(content: str) -> list[str]:
    """Extract internal (relative) links from Markdown content.

    Args:
        content: Markdown content.

    Returns:
        List of relative link targets (file paths).
    """
    links = []

    # Match markdown links: [text](url)
    link_pattern = r"\[([^\]]*)\]\(([^)]+)\)"
    for match in re.finditer(link_pattern, content):
        url = match.group(2)

        # Skip external URLs, anchors, and special protocols
        if url.startswith(("http://", "https://", "mailto:", "tel:", "#", "data:")):
            continue

        # Handle anchor links within relative URLs
        if "#" in url:
            path = url.split("#")[0]
            if path:
                links.append(path)
        else:
            links.append(url)

    return links


def validate_file(
    file_path: Path,
    check_links: bool = False,
    min_length: int = 0,
    base_dir: Path | None = None,
) -> dict[str, Any]:
    """Validate a single Markdown file.

    Args:
        file_path: Path to the Markdown file.
        check_links: Whether to check internal links.
        min_length: Minimum content length required.
        base_dir: Base directory for resolving relative links.

    Returns:
        Validation result dict with 'valid', 'errors', and 'warnings' keys.
    """
    result: dict[str, Any] = {
        "valid": True,
        "errors": [],
        "warnings": [],
    }

    # Check file exists
    if not file_path.exists():
        result["valid"] = False
        result["errors"].append(f"File not found: {file_path}")
        return result

    # Read file content
    try:
        content = file_path.read_text(encoding="utf-8")
    except Exception as e:
        result["valid"] = False
        result["errors"].append(f"Failed to read file: {e}")
        return result

    # Check non-empty
    if not content.strip():
        result["valid"] = False
        result["errors"].append("File is empty")
        return result

    # Parse frontmatter
    frontmatter, body, yaml_error = parse_frontmatter(content)

    # Check valid frontmatter
    if yaml_error:
        # Malformed YAML is an error
        result["valid"] = False
        result["errors"].append(yaml_error)
    elif frontmatter is None:
        result["warnings"].append("No valid YAML frontmatter found")
    else:
        # Check for recommended frontmatter fields
        # Only warn about title - source_url is optional
        if "title" not in frontmatter:
            result["warnings"].append("Frontmatter missing 'title' field")

    # Check minimum length
    body_text = body.strip()
    if min_length > 0 and len(body_text) < min_length:
        result["valid"] = False
        result["errors"].append(
            f"Content too short: {len(body_text)} chars (minimum: {min_length})"
        )

    # Check internal links
    if check_links:
        if base_dir is None:
            base_dir = file_path.parent

        internal_links = extract_internal_links(content)
        for link in internal_links:
            # Resolve relative to the file's directory
            link_path = file_path.parent / link

            # Normalize the path
            try:
                link_path = link_path.resolve()
            except Exception:
                result["errors"].append(f"Invalid link path: {link}")
                result["valid"] = False
                continue

            # Check if the link target exists
            if not link_path.exists():
                # Also check with .md extension if not present
                if not link.endswith(".md"):
                    link_path_md = file_path.parent / (link + ".md")
                    if link_path_md.exists():
                        continue

                result["errors"].append(f"Broken internal link: {link}")
                result["valid"] = False

    return result


def main() -> int:
    """Main entry point.

    Returns:
        Exit code (0 for valid, 1 for invalid).
    """
    parser = argparse.ArgumentParser(
        description="Validate single Markdown file",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Validation checks:
  - File exists and is readable
  - File is non-empty
  - Valid YAML frontmatter (optional, generates warning)
  - Minimum content length (if --min-length specified)
  - No broken internal links (if --check-links specified)

Output format (JSON to stdout):
{
  "valid": true,
  "errors": [],
  "warnings": ["No valid YAML frontmatter found"]
}
        """,
    )
    parser.add_argument(
        "--input",
        "-i",
        required=True,
        type=Path,
        help="Input Markdown file to validate",
    )
    parser.add_argument(
        "--check-links",
        "-l",
        action="store_true",
        help="Check for broken internal links",
    )
    parser.add_argument(
        "--min-length",
        "-m",
        type=int,
        default=0,
        help="Minimum content length required (default: 0)",
    )

    args = parser.parse_args()

    result = validate_file(
        args.input,
        check_links=args.check_links,
        min_length=args.min_length,
    )

    # Output JSON to stdout
    print(json.dumps(result, indent=2))

    # Return exit code based on validity
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
