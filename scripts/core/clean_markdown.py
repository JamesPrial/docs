#!/usr/bin/env python3
"""
Post-process Markdown files.

CLI tool for cleaning and normalizing Markdown files. Fixes relative links,
removes HTML artifacts, normalizes whitespace, and removes empty sections.

Exit codes:
    0 - Success
    1 - Error
"""

import argparse
import re
import sys
from pathlib import Path
from typing import Optional
from urllib.parse import urljoin, urlparse


def fix_relative_links(content: str, base_url: Optional[str]) -> str:
    """Convert relative links to absolute URLs.

    Args:
        content: Markdown content.
        base_url: Base URL for resolving relative links.

    Returns:
        Content with fixed links.
    """
    if not base_url:
        return content

    # Ensure base_url ends with / for proper joining
    if not base_url.endswith("/"):
        base_url = base_url + "/"

    def replace_link(match: re.Match) -> str:
        text = match.group(1)
        url = match.group(2)

        # Skip if already absolute, anchor-only, or data URI
        if (
            url.startswith(("http://", "https://", "mailto:", "tel:", "#", "data:"))
            or not url
        ):
            return match.group(0)

        # Handle anchor links within relative URLs
        if "#" in url:
            path, anchor = url.split("#", 1)
            if path:
                absolute_url = urljoin(base_url, path) + "#" + anchor
            else:
                # Just an anchor, keep as-is
                return match.group(0)
        else:
            absolute_url = urljoin(base_url, url)

        return f"[{text}]({absolute_url})"

    # Match markdown links: [text](url)
    link_pattern = r"\[([^\]]*)\]\(([^)]+)\)"
    content = re.sub(link_pattern, replace_link, content)

    # Also fix image links: ![alt](url)
    def replace_image(match: re.Match) -> str:
        alt = match.group(1)
        url = match.group(2)

        if url.startswith(("http://", "https://", "data:")) or not url:
            return match.group(0)

        absolute_url = urljoin(base_url, url)
        return f"![{alt}]({absolute_url})"

    image_pattern = r"!\[([^\]]*)\]\(([^)]+)\)"
    content = re.sub(image_pattern, replace_image, content)

    return content


def remove_html_artifacts(content: str) -> str:
    """Remove leftover HTML tags and artifacts.

    Preserves HTML inside fenced code blocks.

    Args:
        content: Markdown content.

    Returns:
        Cleaned content.
    """
    # Protect code blocks by replacing them with placeholders
    code_blocks = []
    code_block_pattern = r"(```[\s\S]*?```|`[^`\n]+`)"

    def save_code_block(match: re.Match) -> str:
        code_blocks.append(match.group(0))
        return f"\x00CODE_BLOCK_{len(code_blocks) - 1}\x00"

    content = re.sub(code_block_pattern, save_code_block, content)

    # Fix angle brackets around URLs in markdown links (html2text artifact)
    # Matches [text](<url>) and converts to [text](url)
    content = re.sub(r"\]\(<([^>]+)>\)", r"](\1)", content)

    # Also fix image links with angle brackets
    content = re.sub(r"!\[([^\]]*)\]\(<([^>]+)>\)", r"![\1](\2)", content)

    # Remove HTML comments
    content = re.sub(r"<!--[\s\S]*?-->", "", content)

    # Remove common inline HTML tags that shouldn't be in markdown
    html_tags_to_remove = [
        r"</?span[^>]*>",
        r"</?div[^>]*>",
        r"</?section[^>]*>",
        r"</?article[^>]*>",
        r"</?header[^>]*>",
        r"</?footer[^>]*>",
        r"</?aside[^>]*>",
        r"</?nav[^>]*>",
        r"</?main[^>]*>",
        r"<br\s*/?>",
        r"<hr\s*/?>",
    ]

    for pattern in html_tags_to_remove:
        content = re.sub(pattern, "", content, flags=re.IGNORECASE)

    # Remove empty anchor tags
    content = re.sub(r"<a[^>]*>\s*</a>", "", content, flags=re.IGNORECASE)

    # Remove data attributes and class/id attributes from remaining tags
    content = re.sub(r'\s+(data-[a-z-]+|class|id)="[^"]*"', "", content, flags=re.IGNORECASE)

    # Restore code blocks
    def restore_code_block(match: re.Match) -> str:
        idx = int(match.group(1))
        return code_blocks[idx]

    content = re.sub(r"\x00CODE_BLOCK_(\d+)\x00", restore_code_block, content)

    return content


def normalize_whitespace(content: str) -> str:
    """Normalize whitespace in markdown content.

    Args:
        content: Markdown content.

    Returns:
        Content with normalized whitespace.
    """
    # Replace tabs with spaces
    content = content.replace("\t", "    ")

    # Remove trailing whitespace from each line
    lines = content.split("\n")
    lines = [line.rstrip() for line in lines]
    content = "\n".join(lines)

    # Normalize multiple blank lines to max 2 (one empty line between paragraphs)
    content = re.sub(r"\n{3,}", "\n\n", content)

    # Remove leading/trailing whitespace from the whole document
    content = content.strip()

    # Ensure file ends with a single newline
    content = content + "\n"

    return content


def remove_empty_sections(content: str) -> str:
    """Remove empty sections (headers with no content before the next header).

    Also removes headers with no title text (e.g., just "##").

    Args:
        content: Markdown content.

    Returns:
        Content with empty sections removed.
    """
    lines = content.split("\n")
    result_lines = []
    i = 0

    while i < len(lines):
        line = lines[i]

        # Check if this is a header (with or without title text)
        header_match = re.match(r"^(#{1,6})(\s+(.*))?$", line)

        if header_match:
            header_level = len(header_match.group(1))
            header_text = (header_match.group(3) or "").strip()

            # Skip headers with no title text
            if not header_text:
                i += 1
                continue

            # Look ahead to see if there's content before the next header of same or higher level
            has_content = False
            j = i + 1

            while j < len(lines):
                next_line = lines[j].strip()

                # Skip empty lines
                if not next_line:
                    j += 1
                    continue

                # Check if it's another header
                next_header_match = re.match(r"^(#{1,6})(\s|$)", lines[j])
                if next_header_match:
                    next_level = len(next_header_match.group(1))
                    # If same level or higher (fewer #), this section is empty
                    if next_level <= header_level:
                        break
                    # Lower level header means there's a subsection, which counts as content
                    has_content = True
                    break
                else:
                    # Non-empty, non-header line means content exists
                    has_content = True
                    break

            if has_content:
                result_lines.append(line)
        else:
            result_lines.append(line)

        i += 1

    return "\n".join(result_lines)


def clean_markdown(content: str, base_url: Optional[str] = None) -> str:
    """Apply all cleaning transformations to markdown content.

    Args:
        content: Raw markdown content.
        base_url: Optional base URL for fixing relative links.

    Returns:
        Cleaned markdown content.
    """
    # Remove HTML artifacts first (including angle brackets around URLs)
    content = remove_html_artifacts(content)
    # Then fix relative links (now with clean URLs)
    content = fix_relative_links(content, base_url)
    content = remove_empty_sections(content)
    content = normalize_whitespace(content)
    return content


def process_file(
    input_path: Path, output_path: Path, base_url: Optional[str]
) -> bool:
    """Process a single Markdown file.

    Args:
        input_path: Path to input Markdown file.
        output_path: Path to output Markdown file.
        base_url: Optional base URL for link fixing.

    Returns:
        True if successful, False otherwise.
    """
    try:
        content = input_path.read_text(encoding="utf-8")
        cleaned = clean_markdown(content, base_url)

        # Ensure output directory exists
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(cleaned, encoding="utf-8")

        print(f"Cleaned: {input_path} -> {output_path}")
        return True
    except Exception as e:
        print(f"Error processing {input_path}: {e}", file=sys.stderr)
        return False


def process_directory(
    input_dir: Path, output_dir: Path, base_url: Optional[str]
) -> tuple[int, int]:
    """Process all Markdown files in a directory.

    Args:
        input_dir: Input directory containing Markdown files.
        output_dir: Output directory for cleaned files.
        base_url: Optional base URL for link fixing.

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

        if process_file(md_file, output_path, base_url):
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
        description="Post-process and clean Markdown files",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Cleaning operations:
  - Fix relative links (convert to absolute using --base-url)
  - Remove HTML artifacts (comments, stray tags)
  - Normalize whitespace (trailing spaces, multiple blank lines)
  - Remove empty sections (headers with no content)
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
        "--base-url",
        "-b",
        type=str,
        help="Base URL for converting relative links to absolute",
    )

    args = parser.parse_args()

    input_path = args.input
    output_path = args.output
    base_url = args.base_url

    if not input_path.exists():
        print(f"Error: Input path does not exist: {input_path}", file=sys.stderr)
        return 1

    if input_path.is_file():
        # Single file processing
        if output_path.is_dir():
            output_path = output_path / input_path.name

        if process_file(input_path, output_path, base_url):
            return 0
        return 1

    elif input_path.is_dir():
        # Directory processing
        success, errors = process_directory(input_path, output_path, base_url)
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
