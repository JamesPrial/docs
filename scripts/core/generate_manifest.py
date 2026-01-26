#!/usr/bin/env python3
"""
Generate manifest.json for Markdown files.

CLI tool for creating a manifest of all Markdown files in a directory.
Extracts metadata including title, source URL, content hash, and file size.

Exit codes:
    0 - Success
    1 - Error
"""

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml


def parse_frontmatter(content: str) -> dict[str, Any] | None:
    """Parse YAML frontmatter from Markdown content.

    Args:
        content: Markdown content with possible frontmatter.

    Returns:
        Frontmatter dict or None if not found.
    """
    if not content.strip().startswith("---"):
        return None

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
        return None

    try:
        frontmatter = yaml.safe_load("\n".join(frontmatter_lines))
        if isinstance(frontmatter, dict):
            return frontmatter
        return None
    except yaml.YAMLError:
        return None


def compute_content_hash(content: str) -> str:
    """Compute SHA-256 hash of content.

    Args:
        content: File content.

    Returns:
        Hash string in format "sha256:hexdigest".
    """
    hash_obj = hashlib.sha256(content.encode("utf-8"))
    return f"sha256:{hash_obj.hexdigest()}"


def extract_file_metadata(file_path: Path, base_dir: Path) -> dict[str, Any] | None:
    """Extract metadata from a single Markdown file.

    Args:
        file_path: Path to the Markdown file.
        base_dir: Base directory for calculating relative paths.

    Returns:
        File metadata dict or None on error.
    """
    try:
        content = file_path.read_text(encoding="utf-8")
    except Exception:
        return None

    # Calculate relative path
    try:
        relative_path = file_path.relative_to(base_dir)
    except ValueError:
        relative_path = file_path

    # Parse frontmatter
    frontmatter = parse_frontmatter(content)

    # Extract title (fallback to filename if not in frontmatter)
    title = None
    if frontmatter:
        title = frontmatter.get("title")
    if not title:
        # Use filename (without extension) as title fallback
        title = file_path.stem.replace("-", " ").replace("_", " ").title()

    # Extract source_url
    source_url = None
    if frontmatter:
        source_url = frontmatter.get("source_url")

    # Compute content hash
    content_hash = compute_content_hash(content)

    # Get file size
    size = file_path.stat().st_size

    metadata: dict[str, Any] = {
        "path": str(relative_path),
        "title": title,  # Always include title (has filename fallback)
    }

    if source_url:
        metadata["source_url"] = source_url

    metadata["content_hash"] = content_hash
    metadata["size"] = size

    return metadata


def generate_manifest(
    input_dir: Path,
    source_name: str | None = None,
) -> dict[str, Any]:
    """Generate manifest for all Markdown files in a directory.

    Args:
        input_dir: Directory containing Markdown files.
        source_name: Name/identifier for the source.

    Returns:
        Manifest dict.
    """
    manifest: dict[str, Any] = {
        "last_updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "total_files": 0,
        "files": [],
    }

    if source_name:
        manifest["source"] = source_name

    # Find all Markdown files
    md_files = sorted(input_dir.rglob("*.md"))

    for md_file in md_files:
        file_metadata = extract_file_metadata(md_file, input_dir)
        if file_metadata:
            manifest["files"].append(file_metadata)
            manifest["total_files"] += 1

    return manifest


def main() -> int:
    """Main entry point.

    Returns:
        Exit code (0 for success, 1 for error).
    """
    parser = argparse.ArgumentParser(
        description="Generate manifest.json for Markdown files",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Output format (manifest.json):
{
  "source": "claude-code",
  "last_updated": "2026-01-26T02:00:00Z",
  "total_files": 110,
  "files": [
    {
      "path": "getting-started.md",
      "title": "Getting Started",
      "source_url": "https://...",
      "content_hash": "sha256:abc...",
      "size": 12345
    }
  ]
}
        """,
    )
    parser.add_argument(
        "--input",
        "-i",
        required=True,
        type=Path,
        help="Input directory containing Markdown files",
    )
    parser.add_argument(
        "--output",
        "-o",
        type=Path,
        default=None,
        help="Output manifest file (default: manifest.json in input dir)",
    )
    parser.add_argument(
        "--source-name",
        "-n",
        type=str,
        help="Name/identifier for the source",
    )

    args = parser.parse_args()

    input_dir = args.input
    # Default output to input directory
    output_path = args.output if args.output else input_dir / "manifest.json"

    # Validate input directory
    if not input_dir.exists():
        print(f"Error: Input directory does not exist: {input_dir}", file=sys.stderr)
        return 1

    if not input_dir.is_dir():
        print(f"Error: Input path is not a directory: {input_dir}", file=sys.stderr)
        return 1

    # Generate manifest
    manifest = generate_manifest(input_dir, args.source_name)

    # Write manifest to file
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)

    print(f"Manifest written to: {output_path}")
    print(f"Total files: {manifest['total_files']}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
