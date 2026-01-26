"""
Core content cleaning scripts for the Anthropic docs fetcher.

This module provides tools for converting HTML to Markdown, cleaning
Markdown files, and adding YAML frontmatter with metadata.

Modules:
    html_to_markdown: Convert HTML files to Markdown format.
    clean_markdown: Post-process and clean Markdown files.
    extract_frontmatter: Add YAML frontmatter to Markdown files.
"""

from .html_to_markdown import html_to_markdown, load_selectors
from .clean_markdown import clean_markdown, fix_relative_links
from .extract_frontmatter import add_frontmatter, extract_title, extract_sections

__all__ = [
    "html_to_markdown",
    "load_selectors",
    "clean_markdown",
    "fix_relative_links",
    "add_frontmatter",
    "extract_title",
    "extract_sections",
]
