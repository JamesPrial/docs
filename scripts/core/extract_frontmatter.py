#!/usr/bin/env python3
"""
Add YAML frontmatter to Markdown files.

CLI tool for extracting metadata from Markdown files and adding YAML
frontmatter. Extracts title from first H1, section hierarchy from headers,
and adds source metadata.

Exit codes:
    0 - Success
    1 - Error
"""

import argparse
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import yaml


def extract_title(content: str) -> tuple[Optional[str], str]:
    """Extract title from the first H1 heading.

    Args:
        content: Markdown content.

    Returns:
        Tuple of (title, content_without_title_duplicate).
        Title is None if no H1 found.
    """
    # Match first H1 heading (either # Title or Title\n===)
    h1_pattern = r"^#\s+(.+?)(?:\s*\{[^}]*\})?\s*$"
    match = re.search(h1_pattern, content, re.MULTILINE)

    if match:
        title = match.group(1).strip()
        return title, content

    # Check for underline-style H1
    underline_pattern = r"^(.+)\n=+\s*$"
    match = re.search(underline_pattern, content, re.MULTILINE)

    if match:
        title = match.group(1).strip()
        return title, content

    return None, content


def extract_sections(content: str) -> list[str]:
    """Extract section hierarchy from headers.

    Args:
        content: Markdown content.

    Returns:
        List of section titles (H2 level headers).
    """
    sections = []

    # Match H2 headers (## Title or Title\n---)
    h2_pattern = r"^##\s+(.+?)(?:\s*\{[^}]*\})?\s*$"
    for match in re.finditer(h2_pattern, content, re.MULTILINE):
        section = match.group(1).strip()
        if section and section not in sections:
            sections.append(section)

    # Also check for underline-style H2
    underline_pattern = r"^(.+)\n-+\s*$"
    for match in re.finditer(underline_pattern, content, re.MULTILINE):
        section = match.group(1).strip()
        if section and section not in sections:
            sections.append(section)

    return sections


def has_frontmatter(content: str) -> bool:
    """Check if content already has YAML frontmatter.

    Args:
        content: Markdown content.

    Returns:
        True if frontmatter exists.
    """
    return content.strip().startswith("---")


def strip_existing_frontmatter(content: str) -> str:
    """Remove existing frontmatter from content.

    Args:
        content: Markdown content with possible frontmatter.

    Returns:
        Content without frontmatter.
    """
    if not has_frontmatter(content):
        return content

    # Find the closing ---
    lines = content.split("\n")
    in_frontmatter = False
    end_index = 0

    for i, line in enumerate(lines):
        if line.strip() == "---":
            if not in_frontmatter:
                in_frontmatter = True
            else:
                end_index = i + 1
                break

    # Return content after frontmatter
    remaining = "\n".join(lines[end_index:])
    return remaining.strip()


def generate_source_url(
    template: Optional[str], filename: str, relative_path: Optional[Path] = None
) -> Optional[str]:
    """Generate source URL from template.

    Args:
        template: URL template with {filename} and {path} placeholders.
        filename: Name of the file (without extension).
        relative_path: Relative path from input directory.

    Returns:
        Generated URL or None if no template.
    """
    if not template:
        return None

    # Replace placeholders
    url = template.replace("{filename}", filename)

    if relative_path:
        path_str = str(relative_path.parent).replace("\\", "/")
        if path_str == ".":
            path_str = ""
        url = url.replace("{path}", path_str)
    else:
        url = url.replace("{path}", "")

    # Clean up double slashes (except in http://)
    url = re.sub(r"(?<!:)//+", "/", url)

    return url


def create_frontmatter(
    title: Optional[str],
    source_url: Optional[str],
    source_name: Optional[str],
    sections: list[str],
) -> str:
    """Create YAML frontmatter block.

    Args:
        title: Document title.
        source_url: URL of the source document.
        source_name: Name/identifier of the source.
        sections: List of section titles.

    Returns:
        YAML frontmatter string including delimiters.
    """
    metadata = {}

    if title:
        metadata["title"] = title

    if source_url:
        metadata["source_url"] = source_url

    if source_name:
        metadata["source_name"] = source_name

    metadata["last_fetched"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    if sections:
        metadata["sections"] = sections

    # Generate YAML with proper formatting
    yaml_content = yaml.dump(
        metadata,
        default_flow_style=False,
        allow_unicode=True,
        sort_keys=False,
        width=1000,  # Prevent line wrapping
    )

    return f"---\n{yaml_content}---\n\n"


def add_frontmatter(
    content: str,
    source_url: Optional[str] = None,
    source_name: Optional[str] = None,
    filename: Optional[str] = None,
) -> str:
    """Add YAML frontmatter to markdown content.

    Args:
        content: Markdown content.
        source_url: Optional source URL.
        source_name: Optional source name.
        filename: Optional filename to use as title fallback.

    Returns:
        Content with frontmatter added.
    """
    # Remove existing frontmatter if present
    content = strip_existing_frontmatter(content)

    # Extract metadata
    title, content = extract_title(content)

    # Use filename as title fallback if no H1 found
    if title is None and filename:
        # Convert filename to title case (replace dashes/underscores with spaces)
        title = filename.replace("-", " ").replace("_", " ").title()

    sections = extract_sections(content)

    # Create frontmatter
    frontmatter = create_frontmatter(title, source_url, source_name, sections)

    return frontmatter + content


def process_file(
    input_path: Path,
    output_path: Path,
    source_url_template: Optional[str],
    source_name: Optional[str],
    relative_path: Optional[Path] = None,
) -> bool:
    """Process a single Markdown file.

    Args:
        input_path: Path to input Markdown file.
        output_path: Path to output Markdown file.
        source_url_template: URL template for generating source_url.
        source_name: Name of the source.
        relative_path: Relative path from input directory (for URL generation).

    Returns:
        True if successful, False otherwise.
    """
    try:
        content = input_path.read_text(encoding="utf-8")

        # Generate source URL
        filename = input_path.stem
        source_url = generate_source_url(source_url_template, filename, relative_path)

        # Add frontmatter (pass filename for title fallback)
        result = add_frontmatter(content, source_url, source_name, filename)

        # Ensure output directory exists
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(result, encoding="utf-8")

        print(f"Added frontmatter: {input_path} -> {output_path}")
        return True
    except Exception as e:
        print(f"Error processing {input_path}: {e}", file=sys.stderr)
        return False


def process_directory(
    input_dir: Path,
    output_dir: Path,
    source_url_template: Optional[str],
    source_name: Optional[str],
) -> tuple[int, int]:
    """Process all Markdown files in a directory.

    Args:
        input_dir: Input directory containing Markdown files.
        output_dir: Output directory for processed files.
        source_url_template: URL template for generating source_url.
        source_name: Name of the source.

    Returns:
        Tuple of (success_count, error_count).
    """
    success_count = 0
    error_count = 0

    md_files = list(input_dir.rglob("*.md"))

    if not md_files:
        print(f"No Markdown files found in {input_dir}", file=sys.stderr)
        return 0, 0

    for md_file in md_files:
        # Preserve directory structure
        relative_path = md_file.relative_to(input_dir)
        output_path = output_dir / relative_path

        if process_file(
            md_file, output_path, source_url_template, source_name, relative_path
        ):
            success_count += 1
        else:
            error_count += 1

    return success_count, error_count


def main() -> int:
    """Main entry point.

    Returns:
        Exit code (0 for success, 1 for error).
    """
    parser = argparse.ArgumentParser(
        description="Add YAML frontmatter to Markdown files",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Output format:
---
title: "Document Title"
source_url: "https://..."
source_name: "api-docs"
last_fetched: "2026-01-26T02:00:00Z"
sections: ["API Reference", "Messages"]
---

URL template placeholders:
  {filename} - File name without extension
  {path}     - Relative directory path

Example:
  --source-url "https://docs.example.com/{path}/{filename}"
        """,
    )
    parser.add_argument(
        "--input",
        "-i",
        required=True,
        type=Path,
        help="Input Markdown file or directory",
    )
    parser.add_argument(
        "--output",
        "-o",
        required=True,
        type=Path,
        help="Output Markdown file or directory",
    )
    parser.add_argument(
        "--source-url",
        "-u",
        type=str,
        help="URL template for source_url (use {filename} and {path} placeholders)",
    )
    parser.add_argument(
        "--source-name",
        "-n",
        type=str,
        help="Name/identifier for the source",
    )

    args = parser.parse_args()

    input_path = args.input
    output_path = args.output

    if not input_path.exists():
        print(f"Error: Input path does not exist: {input_path}", file=sys.stderr)
        return 1

    if input_path.is_file():
        # Single file processing
        if output_path.is_dir():
            output_path = output_path / input_path.name

        if process_file(
            input_path, output_path, args.source_url, args.source_name
        ):
            return 0
        return 1

    elif input_path.is_dir():
        # Directory processing
        success, errors = process_directory(
            input_path, output_path, args.source_url, args.source_name
        )
        print(f"\nProcessed {success + errors} files: {success} successful, {errors} errors")

        if errors > 0:
            return 1
        if success == 0:
            print("No files were processed.", file=sys.stderr)
            return 1
        return 0

    else:
        print(f"Error: Invalid input path: {input_path}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
