#!/usr/bin/env python3
"""
Convert HTML files to Markdown.

CLI tool for converting HTML files to Markdown format using BeautifulSoup
for parsing and html2text for conversion. Supports selector configuration
for extracting specific elements.

Exit codes:
    0 - Success
    1 - Error
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Optional

from bs4 import BeautifulSoup
import html2text


def load_selectors(selectors_path: Optional[Path]) -> dict:
    """Load selector configuration from JSON file.

    Args:
        selectors_path: Path to the selectors JSON file, or None for defaults.

    Returns:
        Dictionary with selector configuration.
    """
    default_selectors = {
        "content": "article, main, .content, body",
        "title": "h1, .title, title",
        "remove": "nav, footer, .sidebar, script, style, noscript, iframe",
    }

    if selectors_path is None:
        return default_selectors

    try:
        with open(selectors_path, "r", encoding="utf-8") as f:
            user_selectors = json.load(f)
        # Merge with defaults, user config takes precedence
        return {**default_selectors, **user_selectors}
    except (json.JSONDecodeError, OSError) as e:
        print(f"Warning: Could not load selectors from {selectors_path}: {e}", file=sys.stderr)
        print("Using default selectors.", file=sys.stderr)
        return default_selectors


def remove_elements(soup: BeautifulSoup, selector: str) -> None:
    """Remove elements matching the selector from the soup.

    Args:
        soup: BeautifulSoup object to modify in place.
        selector: CSS selector string for elements to remove.
    """
    for element in soup.select(selector):
        element.decompose()


def extract_content(soup: BeautifulSoup, selector: str) -> Optional[BeautifulSoup]:
    """Extract content matching the selector.

    Args:
        soup: BeautifulSoup object to search.
        selector: CSS selector string for content to extract.

    Returns:
        BeautifulSoup object containing the matched content, or None if not found.
    """
    # Try each selector in order (comma-separated)
    selectors = [s.strip() for s in selector.split(",")]
    for sel in selectors:
        element = soup.select_one(sel)
        if element:
            return element
    return None


def html_to_markdown(html_content: str, selectors: dict) -> str:
    """Convert HTML content to Markdown.

    Args:
        html_content: Raw HTML string.
        selectors: Dictionary with selector configuration.

    Returns:
        Converted Markdown string.
    """
    soup = BeautifulSoup(html_content, "lxml")

    # Remove unwanted elements first
    if selectors.get("remove"):
        remove_elements(soup, selectors["remove"])

    # Extract main content
    content_element = extract_content(soup, selectors.get("content", "body"))
    if content_element is None:
        content_element = soup.body or soup

    # Configure html2text converter
    converter = html2text.HTML2Text()
    converter.ignore_links = False
    converter.ignore_images = False
    converter.ignore_emphasis = False
    converter.body_width = 0  # No line wrapping
    converter.unicode_snob = True
    converter.skip_internal_links = False
    converter.inline_links = True
    converter.protect_links = True
    converter.wrap_links = False
    converter.wrap_list_items = False
    converter.pad_tables = True

    # Convert to markdown
    markdown = converter.handle(str(content_element))

    return markdown.strip()


def process_file(input_path: Path, output_path: Path, selectors: dict) -> bool:
    """Process a single HTML file.

    Args:
        input_path: Path to input HTML file.
        output_path: Path to output Markdown file.
        selectors: Selector configuration dictionary.

    Returns:
        True if successful, False otherwise.
    """
    try:
        html_content = input_path.read_text(encoding="utf-8")
        markdown = html_to_markdown(html_content, selectors)

        # Ensure output directory exists
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(markdown, encoding="utf-8")

        print(f"Converted: {input_path} -> {output_path}")
        return True
    except Exception as e:
        print(f"Error processing {input_path}: {e}", file=sys.stderr)
        return False


def process_directory(
    input_dir: Path, output_dir: Path, selectors: dict
) -> tuple[int, int]:
    """Process all HTML files in a directory.

    Args:
        input_dir: Input directory containing HTML files.
        output_dir: Output directory for Markdown files.
        selectors: Selector configuration dictionary.

    Returns:
        Tuple of (success_count, error_count).
    """
    success_count = 0
    error_count = 0

    html_files = list(input_dir.rglob("*.html")) + list(input_dir.rglob("*.htm"))

    if not html_files:
        print(f"No HTML files found in {input_dir}", file=sys.stderr)
        return 0, 0

    for html_file in html_files:
        # Preserve directory structure
        relative_path = html_file.relative_to(input_dir)
        output_path = output_dir / relative_path.with_suffix(".md")

        if process_file(html_file, output_path, selectors):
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
        description="Convert HTML files to Markdown",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Selector config format (JSON):
{
    "content": "article, main, .content",
    "title": "h1, .title",
    "remove": "nav, footer, .sidebar, script, style"
}
        """,
    )
    parser.add_argument(
        "--input",
        "-i",
        required=True,
        type=Path,
        help="Input HTML file or directory",
    )
    parser.add_argument(
        "--output",
        "-o",
        required=True,
        type=Path,
        help="Output Markdown file or directory",
    )
    parser.add_argument(
        "--selectors",
        "-s",
        type=Path,
        help="JSON file with CSS selectors for content extraction",
    )

    args = parser.parse_args()

    # Load selectors
    selectors = load_selectors(args.selectors)

    input_path = args.input
    output_path = args.output

    if not input_path.exists():
        print(f"Error: Input path does not exist: {input_path}", file=sys.stderr)
        return 1

    if input_path.is_file():
        # Single file processing
        if output_path.is_dir():
            output_path = output_path / input_path.with_suffix(".md").name

        if process_file(input_path, output_path, selectors):
            return 0
        return 1

    elif input_path.is_dir():
        # Directory processing
        success, errors = process_directory(input_path, output_path, selectors)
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
