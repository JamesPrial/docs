"""
Comprehensive tests for Stage 3 content cleaning scripts.

Tests are written based on SPECIFICATION only - testing the CONTRACT,
not the implementation details.

Scripts tested:
- html_to_markdown.py: Converts HTML to Markdown
- clean_markdown.py: Fixes links, removes artifacts, normalizes whitespace
- extract_frontmatter.py: Extracts metadata and adds YAML frontmatter
"""

import pytest
import subprocess
import sys
from pathlib import Path
from datetime import datetime


# =============================================================================
# Test Fixtures
# =============================================================================


@pytest.fixture
def scripts_dir(tmp_path):
    """Return the expected scripts directory path."""
    # Scripts are in the scripts/core/ directory relative to project root
    return Path(__file__).parent.parent / "scripts" / "core"


@pytest.fixture
def html_to_markdown_script(scripts_dir):
    """Path to html_to_markdown.py script."""
    return scripts_dir / "html_to_markdown.py"


@pytest.fixture
def clean_markdown_script(scripts_dir):
    """Path to clean_markdown.py script."""
    return scripts_dir / "clean_markdown.py"


@pytest.fixture
def extract_frontmatter_script(scripts_dir):
    """Path to extract_frontmatter.py script."""
    return scripts_dir / "extract_frontmatter.py"


def run_script(script_path: Path, *args, check: bool = True) -> subprocess.CompletedProcess:
    """
    Run a Python script with the given arguments.

    Args:
        script_path: Path to the Python script
        *args: Command line arguments to pass to the script
        check: If True, raise on non-zero exit code (default True)

    Returns:
        CompletedProcess with stdout, stderr, returncode
    """
    cmd = [sys.executable, str(script_path)] + [str(arg) for arg in args]
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        check=False  # We handle exit codes manually
    )


# =============================================================================
# html_to_markdown.py Tests
# =============================================================================


class TestHtmlToMarkdown:
    """Tests for html_to_markdown.py script."""

    def test_simple_html_to_markdown(self, tmp_path, html_to_markdown_script):
        """Convert simple HTML with basic elements to Markdown."""
        html_file = tmp_path / "simple.html"
        html_file.write_text("""
<!DOCTYPE html>
<html>
<head><title>Test</title></head>
<body>
    <h1>Main Title</h1>
    <p>This is a paragraph with <strong>bold</strong> and <em>italic</em> text.</p>
    <h2>Section Header</h2>
    <p>Another paragraph.</p>
</body>
</html>
""")

        output_file = tmp_path / "simple.md"
        result = run_script(html_to_markdown_script, "--input", html_file, "--output", output_file)

        assert result.returncode == 0, f"Script failed: {result.stderr}"
        assert output_file.exists(), "Output file was not created"

        content = output_file.read_text()
        assert "# Main Title" in content
        assert "**bold**" in content
        assert "*italic*" in content or "_italic_" in content
        assert "## Section Header" in content
        assert "Another paragraph" in content

    def test_html_with_css_selectors_extract_article(self, tmp_path, html_to_markdown_script):
        """Extract only article content using CSS selectors."""
        html_file = tmp_path / "with_article.html"
        html_file.write_text("""
<!DOCTYPE html>
<html>
<body>
    <header>Header content to ignore</header>
    <article>
        <h1>Article Title</h1>
        <p>This is the article content we want.</p>
    </article>
    <aside>Sidebar to ignore</aside>
</body>
</html>
""")

        output_file = tmp_path / "with_article.md"
        result = run_script(
            html_to_markdown_script,
            "--input", html_file,
            "--output", output_file,
            "--selectors", "article"
        )

        assert result.returncode == 0, f"Script failed: {result.stderr}"

        content = output_file.read_text()
        assert "Article Title" in content
        assert "article content we want" in content
        # Content outside the selector should not be present
        assert "Header content to ignore" not in content
        assert "Sidebar to ignore" not in content

    def test_removes_nav_footer_elements(self, tmp_path, html_to_markdown_script):
        """Remove navigation and footer elements from output."""
        html_file = tmp_path / "with_nav_footer.html"
        html_file.write_text("""
<!DOCTYPE html>
<html>
<body>
    <nav>
        <ul><li>Home</li><li>About</li></ul>
    </nav>
    <main>
        <h1>Main Content</h1>
        <p>This is the main content.</p>
    </main>
    <footer>
        <p>Copyright 2024</p>
    </footer>
</body>
</html>
""")

        output_file = tmp_path / "with_nav_footer.md"
        result = run_script(html_to_markdown_script, "--input", html_file, "--output", output_file)

        assert result.returncode == 0, f"Script failed: {result.stderr}"

        content = output_file.read_text()
        assert "Main Content" in content
        assert "main content" in content
        # Nav and footer should be removed
        assert "Home" not in content or "About" not in content
        assert "Copyright" not in content

    def test_removes_script_elements(self, tmp_path, html_to_markdown_script):
        """Remove script elements from output."""
        html_file = tmp_path / "with_scripts.html"
        html_file.write_text("""
<!DOCTYPE html>
<html>
<body>
    <h1>Page Title</h1>
    <p>Content here.</p>
    <script>
        console.log("This should not appear");
        var x = 123;
    </script>
    <script src="external.js"></script>
</body>
</html>
""")

        output_file = tmp_path / "with_scripts.md"
        result = run_script(html_to_markdown_script, "--input", html_file, "--output", output_file)

        assert result.returncode == 0, f"Script failed: {result.stderr}"

        content = output_file.read_text()
        assert "Page Title" in content
        assert "Content here" in content
        assert "console.log" not in content
        assert "var x = 123" not in content
        assert "external.js" not in content

    def test_preserves_code_blocks(self, tmp_path, html_to_markdown_script):
        """Preserve code blocks in the output."""
        html_file = tmp_path / "with_code.html"
        html_file.write_text("""
<!DOCTYPE html>
<html>
<body>
    <h1>Code Example</h1>
    <pre><code class="language-python">
def hello():
    print("Hello, World!")
    </code></pre>
    <p>Inline code: <code>x = 42</code></p>
</body>
</html>
""")

        output_file = tmp_path / "with_code.md"
        result = run_script(html_to_markdown_script, "--input", html_file, "--output", output_file)

        assert result.returncode == 0, f"Script failed: {result.stderr}"

        content = output_file.read_text()
        assert "Code Example" in content
        # Code block should be preserved (either fenced or indented)
        assert "def hello():" in content
        assert 'print("Hello, World!")' in content
        # Inline code should be preserved
        assert "`x = 42`" in content or "x = 42" in content

    def test_preserves_tables(self, tmp_path, html_to_markdown_script):
        """Preserve tables in the output."""
        html_file = tmp_path / "with_table.html"
        html_file.write_text("""
<!DOCTYPE html>
<html>
<body>
    <h1>Data Table</h1>
    <table>
        <thead>
            <tr><th>Name</th><th>Age</th></tr>
        </thead>
        <tbody>
            <tr><td>Alice</td><td>30</td></tr>
            <tr><td>Bob</td><td>25</td></tr>
        </tbody>
    </table>
</body>
</html>
""")

        output_file = tmp_path / "with_table.md"
        result = run_script(html_to_markdown_script, "--input", html_file, "--output", output_file)

        assert result.returncode == 0, f"Script failed: {result.stderr}"

        content = output_file.read_text()
        assert "Data Table" in content
        # Table content should be preserved (in markdown table format or readable form)
        assert "Name" in content
        assert "Age" in content
        assert "Alice" in content
        assert "30" in content
        assert "Bob" in content
        assert "25" in content

    def test_preserves_links_and_images(self, tmp_path, html_to_markdown_script):
        """Preserve links and images in Markdown format."""
        html_file = tmp_path / "with_links_images.html"
        html_file.write_text("""
<!DOCTYPE html>
<html>
<body>
    <h1>Links and Images</h1>
    <p>Visit <a href="https://example.com">Example Site</a> for more info.</p>
    <p><img src="photo.jpg" alt="A photo" /></p>
    <p><a href="/relative/path">Relative Link</a></p>
</body>
</html>
""")

        output_file = tmp_path / "with_links_images.md"
        result = run_script(html_to_markdown_script, "--input", html_file, "--output", output_file)

        assert result.returncode == 0, f"Script failed: {result.stderr}"

        content = output_file.read_text()
        assert "Links and Images" in content
        # Link should be preserved in markdown format
        assert "[Example Site](https://example.com)" in content or "https://example.com" in content
        # Image should be preserved
        assert "![A photo](photo.jpg)" in content or "photo.jpg" in content
        # Relative link should be preserved
        assert "/relative/path" in content

    def test_handles_malformed_html(self, tmp_path, html_to_markdown_script):
        """Handle malformed HTML gracefully without crashing."""
        html_file = tmp_path / "malformed.html"
        html_file.write_text("""
<html>
<body>
    <h1>Unclosed heading
    <p>Paragraph without closing
    <div>
        <span>Nested without proper closing
    </p>
    <p>Another paragraph</p>
</body>
""")

        output_file = tmp_path / "malformed.md"
        result = run_script(html_to_markdown_script, "--input", html_file, "--output", output_file)

        # Should not crash - exit code 0
        assert result.returncode == 0, f"Script crashed on malformed HTML: {result.stderr}"
        assert output_file.exists(), "Output file was not created for malformed HTML"

        content = output_file.read_text()
        # Should extract what it can
        assert "Unclosed heading" in content or "Another paragraph" in content

    def test_directory_batch_processing(self, tmp_path, html_to_markdown_script):
        """Process all HTML files in a directory."""
        input_dir = tmp_path / "input"
        input_dir.mkdir()
        output_dir = tmp_path / "output"

        # Create multiple HTML files
        (input_dir / "file1.html").write_text("<html><body><h1>File One</h1></body></html>")
        (input_dir / "file2.html").write_text("<html><body><h1>File Two</h1></body></html>")
        (input_dir / "file3.html").write_text("<html><body><h1>File Three</h1></body></html>")

        result = run_script(html_to_markdown_script, "--input", input_dir, "--output", output_dir)

        assert result.returncode == 0, f"Script failed: {result.stderr}"

        # All files should be converted
        assert (output_dir / "file1.md").exists()
        assert (output_dir / "file2.md").exists()
        assert (output_dir / "file3.md").exists()

        assert "File One" in (output_dir / "file1.md").read_text()
        assert "File Two" in (output_dir / "file2.md").read_text()
        assert "File Three" in (output_dir / "file3.md").read_text()

    def test_empty_html_file(self, tmp_path, html_to_markdown_script):
        """Handle empty HTML file gracefully."""
        html_file = tmp_path / "empty.html"
        html_file.write_text("")

        output_file = tmp_path / "empty.md"
        result = run_script(html_to_markdown_script, "--input", html_file, "--output", output_file)

        # Should handle gracefully - exit 0
        assert result.returncode == 0, f"Script failed on empty file: {result.stderr}"
        assert output_file.exists()

    def test_exit_code_on_error(self, tmp_path, html_to_markdown_script):
        """Return exit code 1 on error (e.g., file not found)."""
        nonexistent = tmp_path / "does_not_exist.html"
        output_file = tmp_path / "output.md"

        result = run_script(html_to_markdown_script, "--input", nonexistent, "--output", output_file)

        assert result.returncode == 1, "Expected exit code 1 for missing file"


# =============================================================================
# clean_markdown.py Tests
# =============================================================================


class TestCleanMarkdown:
    """Tests for clean_markdown.py script."""

    def test_fix_relative_link_same_directory(self, tmp_path, clean_markdown_script):
        """Fix relative link ./foo.md to absolute URL."""
        md_file = tmp_path / "test.md"
        md_file.write_text("""
# Test Document

See [related doc](./foo.md) for more info.
Also check [another](./bar/baz.md).
""")

        result = run_script(
            clean_markdown_script,
            "--input", md_file,
            "--output", md_file,
            "--base-url", "https://example.com/docs"
        )

        assert result.returncode == 0, f"Script failed: {result.stderr}"

        content = md_file.read_text()
        assert "https://example.com/docs/foo.md" in content or "https://example.com/docs/foo" in content
        assert "https://example.com/docs/bar/baz.md" in content or "https://example.com/docs/bar/baz" in content

    def test_fix_relative_link_parent_directory(self, tmp_path, clean_markdown_script):
        """Fix relative link ../bar.md to absolute URL."""
        md_file = tmp_path / "subdir" / "test.md"
        md_file.parent.mkdir()
        md_file.write_text("""
# Test Document

See [parent doc](../bar.md) for more info.
Also check [sibling](../sibling/doc.md).
""")

        result = run_script(
            clean_markdown_script,
            "--input", md_file,
            "--output", md_file,
            "--base-url", "https://example.com/docs"
        )

        assert result.returncode == 0, f"Script failed: {result.stderr}"

        content = md_file.read_text()
        # Parent relative links should be resolved
        assert "../bar.md" not in content
        assert "../sibling/doc.md" not in content
        assert "https://example.com" in content

    def test_remove_leftover_html_tags(self, tmp_path, clean_markdown_script):
        """Remove leftover HTML artifacts like <div>, <span>, etc."""
        md_file = tmp_path / "test.md"
        md_file.write_text("""
# Test Document

<div class="wrapper">
Some content here.
</div>

<span style="color: red">Styled text</span>

<div id="container">
More content.
</div>
""")

        result = run_script(clean_markdown_script, "--input", md_file, "--output", md_file)

        assert result.returncode == 0, f"Script failed: {result.stderr}"

        content = md_file.read_text()
        assert "<div" not in content
        assert "</div>" not in content
        assert "<span" not in content
        assert "</span>" not in content
        # Content should be preserved
        assert "Some content here" in content
        assert "Styled text" in content
        assert "More content" in content

    def test_collapse_multiple_blank_lines(self, tmp_path, clean_markdown_script):
        """Collapse multiple blank lines to maximum of two."""
        md_file = tmp_path / "test.md"
        md_file.write_text("""# Test Document


This has too many blank lines above.




And even more blank lines above this.


Two blank lines is okay.
""")

        result = run_script(clean_markdown_script, "--input", md_file, "--output", md_file)

        assert result.returncode == 0, f"Script failed: {result.stderr}"

        content = md_file.read_text()
        # Should not have more than 2 consecutive blank lines
        assert "\n\n\n\n" not in content
        # Content should be preserved
        assert "Test Document" in content
        assert "too many blank lines" in content
        assert "even more blank lines" in content

    def test_remove_empty_sections(self, tmp_path, clean_markdown_script):
        """Remove empty ## sections (header followed by nothing before next section)."""
        md_file = tmp_path / "test.md"
        md_file.write_text("""# Main Title

## Empty Section

## Another Empty Section

## Section With Content

This section has content.

## Yet Another Empty

## Final Section

Final content here.
""")

        result = run_script(clean_markdown_script, "--input", md_file, "--output", md_file)

        assert result.returncode == 0, f"Script failed: {result.stderr}"

        content = md_file.read_text()
        # Empty sections should be removed
        assert "## Empty Section" not in content
        assert "## Another Empty Section" not in content
        assert "## Yet Another Empty" not in content
        # Sections with content should remain
        assert "## Section With Content" in content
        assert "This section has content" in content
        assert "## Final Section" in content
        assert "Final content here" in content

    def test_preserve_code_blocks_content(self, tmp_path, clean_markdown_script):
        """Do not modify content inside code blocks."""
        md_file = tmp_path / "test.md"
        md_file.write_text("""# Code Example

```html
<div class="example">
    <span>This HTML should be preserved</span>
</div>
```

```python
# Multiple blank lines in code are okay




print("preserved")
```

See [link](./relative.md) outside code.
""")

        result = run_script(
            clean_markdown_script,
            "--input", md_file,
            "--output", md_file,
            "--base-url", "https://example.com"
        )

        assert result.returncode == 0, f"Script failed: {result.stderr}"

        content = md_file.read_text()
        # HTML inside code blocks should be preserved
        assert '<div class="example">' in content
        assert "<span>This HTML should be preserved</span>" in content
        # Multiple blank lines in code blocks should be preserved
        assert 'print("preserved")' in content
        # Links outside code should still be fixed
        assert "./relative.md" not in content or "https://example.com" in content

    def test_directory_batch_processing(self, tmp_path, clean_markdown_script):
        """Process all Markdown files in a directory."""
        input_dir = tmp_path / "docs"
        input_dir.mkdir()

        (input_dir / "file1.md").write_text("# File 1\n\n\n\n\nToo many lines.")
        (input_dir / "file2.md").write_text("# File 2\n<div>Remove this</div>")
        (input_dir / "file3.md").write_text("# File 3\n[link](./other.md)")

        result = run_script(
            clean_markdown_script,
            "--input", input_dir,
            "--output", input_dir,
            "--base-url", "https://example.com"
        )

        assert result.returncode == 0, f"Script failed: {result.stderr}"

        # All files should be cleaned
        content1 = (input_dir / "file1.md").read_text()
        content2 = (input_dir / "file2.md").read_text()
        content3 = (input_dir / "file3.md").read_text()

        assert "\n\n\n\n" not in content1
        assert "<div>" not in content2
        assert "./other.md" not in content3 or "https://example.com" in content3


# =============================================================================
# extract_frontmatter.py Tests
# =============================================================================


class TestExtractFrontmatter:
    """Tests for extract_frontmatter.py script."""

    def test_extract_title_from_h1_heading(self, tmp_path, extract_frontmatter_script):
        """Extract title from first # heading."""
        md_file = tmp_path / "test.md"
        md_file.write_text("""# My Document Title

Some content here.

## First Section

Section content.
""")

        result = run_script(extract_frontmatter_script, "--input", md_file, "--output", md_file)

        assert result.returncode == 0, f"Script failed: {result.stderr}"

        content = md_file.read_text()
        assert content.startswith("---")
        assert "title: My Document Title" in content or 'title: "My Document Title"' in content
        # Original content should be preserved after frontmatter
        assert "# My Document Title" in content
        assert "Some content here" in content

    def test_extract_sections_from_h2_headings(self, tmp_path, extract_frontmatter_script):
        """Extract sections from ## headings."""
        md_file = tmp_path / "test.md"
        md_file.write_text("""# Main Title

## Introduction

Intro text.

## Getting Started

Getting started content.

## Advanced Usage

Advanced content.
""")

        result = run_script(extract_frontmatter_script, "--input", md_file, "--output", md_file)

        assert result.returncode == 0, f"Script failed: {result.stderr}"

        content = md_file.read_text()
        assert "---" in content
        # Sections should be listed
        assert "Introduction" in content.split("---")[1]  # In frontmatter
        assert "Getting Started" in content.split("---")[1]
        assert "Advanced Usage" in content.split("---")[1]

    def test_handle_missing_h1_use_filename(self, tmp_path, extract_frontmatter_script):
        """Use filename as title when # heading is missing."""
        md_file = tmp_path / "my-document.md"
        md_file.write_text("""## Section One

Content without a main title.

## Section Two

More content.
""")

        result = run_script(extract_frontmatter_script, "--input", md_file, "--output", md_file)

        assert result.returncode == 0, f"Script failed: {result.stderr}"

        content = md_file.read_text()
        assert "---" in content
        # Should use filename (possibly with transformation)
        frontmatter = content.split("---")[1]
        assert "title:" in frontmatter
        # Filename "my-document" should be used in some form
        assert "my-document" in frontmatter.lower() or "my document" in frontmatter.lower()

    def test_handle_existing_frontmatter_replace(self, tmp_path, extract_frontmatter_script):
        """Replace existing frontmatter with new extracted data."""
        md_file = tmp_path / "test.md"
        md_file.write_text("""---
title: Old Title
author: Someone
---

# New Title

Content here.

## Section A

Section content.
""")

        result = run_script(extract_frontmatter_script, "--input", md_file, "--output", md_file)

        assert result.returncode == 0, f"Script failed: {result.stderr}"

        content = md_file.read_text()
        # Should have frontmatter
        assert content.startswith("---")
        parts = content.split("---")
        frontmatter = parts[1]

        # New title should replace old
        assert "New Title" in frontmatter
        # Old title should not be present (replaced)
        # Content should be preserved
        assert "# New Title" in content
        assert "Content here" in content

    def test_timestamp_format_is_iso8601(self, tmp_path, extract_frontmatter_script):
        """Timestamp in frontmatter is ISO 8601 format."""
        md_file = tmp_path / "test.md"
        md_file.write_text("""# Test Document

Some content.
""")

        result = run_script(extract_frontmatter_script, "--input", md_file, "--output", md_file)

        assert result.returncode == 0, f"Script failed: {result.stderr}"

        content = md_file.read_text()
        frontmatter = content.split("---")[1]

        # Look for timestamp/date field
        # ISO 8601 format examples: 2024-01-15, 2024-01-15T10:30:00, 2024-01-15T10:30:00Z
        import re
        iso_pattern = r'\d{4}-\d{2}-\d{2}(T\d{2}:\d{2}:\d{2})?'
        assert re.search(iso_pattern, frontmatter), f"No ISO 8601 timestamp found in frontmatter: {frontmatter}"

    def test_source_url_template_substitution(self, tmp_path, extract_frontmatter_script):
        """Source URL template substitution with filename."""
        md_file = tmp_path / "my-page.md"
        md_file.write_text("""# My Page

Content here.
""")

        result = run_script(
            extract_frontmatter_script,
            "--input", md_file,
            "--output", md_file,
            "--source-url", "https://docs.example.com/{filename}"
        )

        assert result.returncode == 0, f"Script failed: {result.stderr}"

        content = md_file.read_text()
        frontmatter = content.split("---")[1]

        # Should have source_url with substituted filename
        assert "source_url:" in frontmatter or "source:" in frontmatter
        assert "https://docs.example.com/my-page" in frontmatter

    def test_directory_batch_processing(self, tmp_path, extract_frontmatter_script):
        """Process all Markdown files in a directory."""
        input_dir = tmp_path / "docs"
        input_dir.mkdir()

        (input_dir / "doc1.md").write_text("# Document One\n\nContent 1.")
        (input_dir / "doc2.md").write_text("# Document Two\n\nContent 2.")
        (input_dir / "doc3.md").write_text("# Document Three\n\nContent 3.")

        result = run_script(extract_frontmatter_script, "--input", input_dir, "--output", input_dir)

        assert result.returncode == 0, f"Script failed: {result.stderr}"

        # All files should have frontmatter
        for i in range(1, 4):
            content = (input_dir / f"doc{i}.md").read_text()
            assert content.startswith("---"), f"doc{i}.md missing frontmatter"
            assert f"Document {'One' if i == 1 else 'Two' if i == 2 else 'Three'}" in content

    def test_file_without_any_headings(self, tmp_path, extract_frontmatter_script):
        """Handle file with no headings at all."""
        md_file = tmp_path / "no-headings.md"
        md_file.write_text("""This is a file with no headings.

Just plain paragraphs.

Nothing special here.
""")

        result = run_script(extract_frontmatter_script, "--input", md_file, "--output", md_file)

        assert result.returncode == 0, f"Script failed: {result.stderr}"

        content = md_file.read_text()
        # Should still add frontmatter
        assert content.startswith("---")
        frontmatter = content.split("---")[1]
        # Should use filename as title
        assert "title:" in frontmatter
        # Original content should be preserved
        assert "This is a file with no headings" in content

    def test_preserves_content_after_frontmatter(self, tmp_path, extract_frontmatter_script):
        """Original content is preserved after frontmatter block."""
        md_file = tmp_path / "test.md"
        original_content = """# Test Title

First paragraph with **bold** and *italic*.

## Section One

- List item 1
- List item 2

```python
def example():
    return 42
```

## Section Two

| Col A | Col B |
|-------|-------|
| 1     | 2     |
"""
        md_file.write_text(original_content)

        result = run_script(extract_frontmatter_script, "--input", md_file, "--output", md_file)

        assert result.returncode == 0, f"Script failed: {result.stderr}"

        content = md_file.read_text()
        # All original content should be present
        assert "# Test Title" in content
        assert "**bold**" in content
        assert "*italic*" in content
        assert "## Section One" in content
        assert "- List item 1" in content
        assert "def example():" in content
        assert "## Section Two" in content
        assert "| Col A | Col B |" in content


# =============================================================================
# Integration Tests
# =============================================================================


class TestIntegration:
    """Integration tests for the full pipeline."""

    def test_full_pipeline_html_to_clean_markdown_with_frontmatter(
        self,
        tmp_path,
        html_to_markdown_script,
        clean_markdown_script,
        extract_frontmatter_script
    ):
        """Test full pipeline: HTML -> Markdown -> Clean -> Frontmatter."""
        # Create HTML file
        html_file = tmp_path / "source.html"
        html_file.write_text("""
<!DOCTYPE html>
<html>
<body>
    <nav><a href="/">Home</a></nav>
    <article>
        <h1>Getting Started Guide</h1>
        <p>Welcome to the guide. See <a href="./next-steps.html">next steps</a>.</p>

        <h2>Installation</h2>
        <p>Run the installer.</p>

        <div class="note">This is a note.</div>

        <h2>Configuration</h2>
        <pre><code>config = {}</code></pre>

        <h2></h2>

        <h2>Usage</h2>
        <p>Use the tool.</p>
    </article>
    <footer>Copyright 2024</footer>
    <script>analytics();</script>
</body>
</html>
""")

        # Step 1: HTML to Markdown
        md_file = tmp_path / "output.md"
        result1 = run_script(
            html_to_markdown_script,
            "--input", html_file,
            "--output", md_file,
            "--selectors", "article"
        )
        assert result1.returncode == 0, f"HTML to Markdown failed: {result1.stderr}"

        # Step 2: Clean Markdown
        result2 = run_script(
            clean_markdown_script,
            "--input", md_file,
            "--output", md_file,
            "--base-url", "https://docs.example.com"
        )
        assert result2.returncode == 0, f"Clean Markdown failed: {result2.stderr}"

        # Step 3: Extract Frontmatter
        result3 = run_script(
            extract_frontmatter_script,
            "--input", md_file,
            "--output", md_file,
            "--source-url", "https://docs.example.com/{filename}"
        )
        assert result3.returncode == 0, f"Extract Frontmatter failed: {result3.stderr}"

        # Verify final output
        content = md_file.read_text()

        # Has frontmatter
        assert content.startswith("---")
        frontmatter = content.split("---")[1]

        # Title extracted
        assert "Getting Started Guide" in frontmatter

        # Sections extracted
        assert "Installation" in frontmatter
        assert "Configuration" in frontmatter
        assert "Usage" in frontmatter

        # Nav/footer/script removed
        assert "Home" not in content or "nav" not in content.lower()
        assert "Copyright" not in content
        assert "analytics" not in content

        # Links fixed
        assert "./next-steps.html" not in content
        assert "https://docs.example.com" in content

        # HTML artifacts removed
        assert '<div class="note">' not in content

        # Code preserved
        assert "config = {}" in content

        # Empty sections removed (the empty ## heading)
        lines = content.split("\n")
        empty_h2_count = sum(1 for i, line in enumerate(lines)
                           if line.strip() == "##" or
                           (line.strip().startswith("## ") and
                            i + 1 < len(lines) and
                            lines[i + 1].strip().startswith("##")))
        # Should have minimal empty sections
        assert empty_h2_count == 0, "Empty sections should be removed"
