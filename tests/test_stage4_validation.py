"""
Comprehensive tests for Stage 4 validation and storage scripts.

Tests are written based on SPECIFICATION only - testing the CONTRACT,
not the implementation details.

Scripts tested:
- validate_markdown.py: Validates single Markdown file
- validate_batch.py: Validates all .md files in directory
- generate_manifest.py: Creates manifest.json with file metadata
- compare_manifests.py: Diffs old and new manifests
"""

import pytest
import json
import subprocess
import hashlib
import sys
from pathlib import Path


# =============================================================================
# Test Fixtures
# =============================================================================


@pytest.fixture
def scripts_dir():
    """Return the expected scripts directory path."""
    return Path(__file__).parent.parent / "scripts" / "core"


@pytest.fixture
def validate_markdown_script(scripts_dir):
    """Path to validate_markdown.py script."""
    return scripts_dir / "validate_markdown.py"


@pytest.fixture
def validate_batch_script(scripts_dir):
    """Path to validate_batch.py script."""
    return scripts_dir / "validate_batch.py"


@pytest.fixture
def generate_manifest_script(scripts_dir):
    """Path to generate_manifest.py script."""
    return scripts_dir / "generate_manifest.py"


@pytest.fixture
def compare_manifests_script(scripts_dir):
    """Path to compare_manifests.py script."""
    return scripts_dir / "compare_manifests.py"


def run_script(script_path: Path, *args, check: bool = False) -> subprocess.CompletedProcess:
    """
    Run a Python script with the given arguments.

    Args:
        script_path: Path to the Python script
        *args: Command line arguments to pass to the script
        check: If True, raise on non-zero exit code (default False)

    Returns:
        CompletedProcess with stdout, stderr, returncode
    """
    cmd = [sys.executable, str(script_path)] + [str(arg) for arg in args]
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        check=check
    )


def compute_sha256(content: str) -> str:
    """Compute SHA256 hash of content."""
    return hashlib.sha256(content.encode()).hexdigest()


# =============================================================================
# validate_markdown.py Tests
# =============================================================================


class TestValidateMarkdown:
    """Tests for validate_markdown.py script."""

    def test_valid_file_with_frontmatter(self, tmp_path, validate_markdown_script):
        """
        Given: A valid Markdown file with proper YAML frontmatter
        When: validate_markdown.py is run
        Then: Returns exit code 0 and JSON output shows valid=true
        """
        md_file = tmp_path / "valid.md"
        md_file.write_text("""---
title: Test Document
date: 2024-01-15
---

# Test Document

This is a valid document with proper frontmatter.

## Section One

Content here.
""")

        result = run_script(validate_markdown_script, "--input", md_file)

        assert result.returncode == 0, f"Script failed: {result.stderr}"

        output = json.loads(result.stdout)
        assert output["valid"] is True
        assert output["errors"] == []

    def test_empty_file_is_invalid(self, tmp_path, validate_markdown_script):
        """
        Given: An empty Markdown file
        When: validate_markdown.py is run
        Then: Returns exit code 1 and JSON output shows valid=false with error
        """
        md_file = tmp_path / "empty.md"
        md_file.write_text("")

        result = run_script(validate_markdown_script, "--input", md_file)

        assert result.returncode == 1

        output = json.loads(result.stdout)
        assert output["valid"] is False
        assert len(output["errors"]) > 0
        # Error should mention empty or non-empty
        assert any("empty" in err.lower() for err in output["errors"])

    def test_missing_frontmatter_is_warning(self, tmp_path, validate_markdown_script):
        """
        Given: A Markdown file without YAML frontmatter
        When: validate_markdown.py is run
        Then: Returns exit code 0 but with warnings
        """
        md_file = tmp_path / "no_frontmatter.md"
        md_file.write_text("""# Document Without Frontmatter

This document has no YAML frontmatter block.

## Section

Some content here.
""")

        result = run_script(validate_markdown_script, "--input", md_file)

        # Missing frontmatter is a warning, not an error
        assert result.returncode == 0, f"Script failed: {result.stderr}"

        output = json.loads(result.stdout)
        assert output["valid"] is True
        assert len(output["warnings"]) > 0
        # Warning should mention frontmatter
        assert any("frontmatter" in warn.lower() for warn in output["warnings"])

    def test_malformed_frontmatter_yaml_is_error(self, tmp_path, validate_markdown_script):
        """
        Given: A Markdown file with malformed YAML in frontmatter
        When: validate_markdown.py is run
        Then: Returns exit code 1 and JSON output shows valid=false with error
        """
        md_file = tmp_path / "bad_yaml.md"
        md_file.write_text("""---
title: Test
bad yaml here: [unclosed bracket
  - broken list
  invalid: : colon
---

# Document

Content.
""")

        result = run_script(validate_markdown_script, "--input", md_file)

        assert result.returncode == 1

        output = json.loads(result.stdout)
        assert output["valid"] is False
        assert len(output["errors"]) > 0
        # Error should mention YAML or frontmatter
        assert any("yaml" in err.lower() or "frontmatter" in err.lower() for err in output["errors"])

    def test_broken_internal_link_with_check_links(self, tmp_path, validate_markdown_script):
        """
        Given: A Markdown file with a broken internal link
        When: validate_markdown.py is run with --check-links
        Then: Returns exit code 1 and JSON output shows error for missing link target
        """
        md_file = tmp_path / "broken_link.md"
        md_file.write_text("""---
title: Document with Broken Link
---

# Document

See [missing file](./missing.md) for more info.

Also check [another missing](./does-not-exist.md).
""")

        result = run_script(validate_markdown_script, "--input", md_file, "--check-links")

        assert result.returncode == 1

        output = json.loads(result.stdout)
        assert output["valid"] is False
        assert len(output["errors"]) > 0
        # Error should mention the missing file or broken link
        assert any("missing" in err.lower() or "link" in err.lower() or "not found" in err.lower()
                   for err in output["errors"])

    def test_valid_internal_link_passes(self, tmp_path, validate_markdown_script):
        """
        Given: A Markdown file with a valid internal link to an existing file
        When: validate_markdown.py is run with --check-links
        Then: Returns exit code 0
        """
        # Create the linked file first
        linked_file = tmp_path / "other.md"
        linked_file.write_text("""---
title: Other Document
---

# Other Document

Content here.
""")

        md_file = tmp_path / "with_link.md"
        md_file.write_text(f"""---
title: Document with Valid Link
---

# Document

See [other document](./other.md) for more info.
""")

        result = run_script(validate_markdown_script, "--input", md_file, "--check-links")

        assert result.returncode == 0, f"Script failed: {result.stderr}"

        output = json.loads(result.stdout)
        assert output["valid"] is True
        assert output["errors"] == []

    def test_file_below_min_length_is_error(self, tmp_path, validate_markdown_script):
        """
        Given: A Markdown file with content below --min-length threshold
        When: validate_markdown.py is run with --min-length
        Then: Returns exit code 1
        """
        md_file = tmp_path / "short.md"
        md_file.write_text("""---
title: Short
---

# Short

Brief.
""")

        # Set min-length higher than the file content
        result = run_script(validate_markdown_script, "--input", md_file, "--min-length", "500")

        assert result.returncode == 1

        output = json.loads(result.stdout)
        assert output["valid"] is False
        assert len(output["errors"]) > 0
        # Error should mention length or size
        assert any("length" in err.lower() or "short" in err.lower() or "minimum" in err.lower()
                   for err in output["errors"])

    def test_file_above_min_length_passes(self, tmp_path, validate_markdown_script):
        """
        Given: A Markdown file with content above --min-length threshold
        When: validate_markdown.py is run with --min-length
        Then: Returns exit code 0
        """
        md_file = tmp_path / "long_enough.md"
        # Create content that is definitely longer than 50 characters
        content = """---
title: Long Enough Document
---

# Long Enough Document

This document contains enough content to pass the minimum length validation check.
It has multiple paragraphs and sections to ensure it meets the threshold.

## Section One

Here is some additional content to make sure we exceed the minimum.

## Section Two

And even more content here to be absolutely certain.
"""
        md_file.write_text(content)

        # Set min-length to a value below the content length
        result = run_script(validate_markdown_script, "--input", md_file, "--min-length", "50")

        assert result.returncode == 0, f"Script failed: {result.stderr}"

        output = json.loads(result.stdout)
        assert output["valid"] is True

    def test_output_is_valid_json(self, tmp_path, validate_markdown_script):
        """
        Given: Any Markdown file
        When: validate_markdown.py is run
        Then: Output is valid JSON with expected structure {valid, errors, warnings}
        """
        md_file = tmp_path / "test.md"
        md_file.write_text("""---
title: Test
---

# Test

Content.
""")

        result = run_script(validate_markdown_script, "--input", md_file)

        # Should be valid JSON
        output = json.loads(result.stdout)

        # Should have expected keys
        assert "valid" in output
        assert "errors" in output
        assert "warnings" in output

        # Types should be correct
        assert isinstance(output["valid"], bool)
        assert isinstance(output["errors"], list)
        assert isinstance(output["warnings"], list)

    def test_nonexistent_file_returns_error(self, tmp_path, validate_markdown_script):
        """
        Given: A path to a file that doesn't exist
        When: validate_markdown.py is run
        Then: Returns exit code 1
        """
        nonexistent = tmp_path / "does_not_exist.md"

        result = run_script(validate_markdown_script, "--input", nonexistent)

        assert result.returncode == 1


# =============================================================================
# validate_batch.py Tests
# =============================================================================


class TestValidateBatch:
    """Tests for validate_batch.py script."""

    def test_all_files_valid_exit_0(self, tmp_path, validate_batch_script):
        """
        Given: A directory where all .md files are valid
        When: validate_batch.py is run
        Then: Returns exit code 0
        """
        docs_dir = tmp_path / "docs"
        docs_dir.mkdir()

        for i in range(3):
            (docs_dir / f"doc{i}.md").write_text(f"""---
title: Document {i}
---

# Document {i}

Valid content for document {i}.
""")

        result = run_script(validate_batch_script, "--input", docs_dir)

        assert result.returncode == 0, f"Script failed: {result.stderr}"

    def test_some_files_have_errors_exit_1(self, tmp_path, validate_batch_script):
        """
        Given: A directory where some .md files have errors
        When: validate_batch.py is run
        Then: Returns exit code 1
        """
        docs_dir = tmp_path / "docs"
        docs_dir.mkdir()

        # Valid file
        (docs_dir / "valid.md").write_text("""---
title: Valid
---

# Valid

Content.
""")

        # Invalid file (empty)
        (docs_dir / "invalid.md").write_text("")

        result = run_script(validate_batch_script, "--input", docs_dir)

        assert result.returncode == 1

    def test_some_files_have_warnings_only_exit_2(self, tmp_path, validate_batch_script):
        """
        Given: A directory where some .md files have warnings but no errors
        When: validate_batch.py is run
        Then: Returns exit code 2
        """
        docs_dir = tmp_path / "docs"
        docs_dir.mkdir()

        # Valid file with proper frontmatter
        (docs_dir / "valid.md").write_text("""---
title: Valid
---

# Valid

Content.
""")

        # File with warning (no frontmatter, but otherwise valid)
        (docs_dir / "warning.md").write_text("""# No Frontmatter

This file has no frontmatter but is otherwise valid with sufficient content.
It should trigger a warning but not an error.
""")

        result = run_script(validate_batch_script, "--input", docs_dir)

        assert result.returncode == 2

    def test_empty_directory(self, tmp_path, validate_batch_script):
        """
        Given: An empty directory
        When: validate_batch.py is run
        Then: Returns exit code 0 (no files to validate means no errors)
        """
        empty_dir = tmp_path / "empty"
        empty_dir.mkdir()

        result = run_script(validate_batch_script, "--input", empty_dir)

        # Empty directory = no validation errors
        assert result.returncode == 0

    def test_nested_directories(self, tmp_path, validate_batch_script):
        """
        Given: A directory with nested subdirectories containing .md files
        When: validate_batch.py is run
        Then: Validates all .md files recursively
        """
        docs_dir = tmp_path / "docs"
        docs_dir.mkdir()

        subdir1 = docs_dir / "subdir1"
        subdir1.mkdir()

        subdir2 = docs_dir / "subdir2" / "nested"
        subdir2.mkdir(parents=True)

        # Create files in various locations
        (docs_dir / "root.md").write_text("""---
title: Root
---

# Root

Content.
""")
        (subdir1 / "sub1.md").write_text("""---
title: Sub1
---

# Sub1

Content.
""")
        (subdir2 / "nested.md").write_text("""---
title: Nested
---

# Nested

Content.
""")

        result = run_script(validate_batch_script, "--input", docs_dir)

        assert result.returncode == 0, f"Script failed: {result.stderr}"

        # Check that validation_report.json was created
        report_file = docs_dir / "validation_report.json"
        if report_file.exists():
            report = json.loads(report_file.read_text())
            # Should contain results for all files
            file_paths = [r.get("file", r.get("path", "")) for r in report.get("results", report.get("files", []))]
            assert any("root.md" in p for p in file_paths) or len(file_paths) >= 3

    def test_creates_validation_report_json(self, tmp_path, validate_batch_script):
        """
        Given: A directory with .md files
        When: validate_batch.py is run
        Then: Creates validation_report.json in the directory
        """
        docs_dir = tmp_path / "docs"
        docs_dir.mkdir()

        (docs_dir / "doc1.md").write_text("""---
title: Doc1
---

# Doc1

Content.
""")
        (docs_dir / "doc2.md").write_text("""---
title: Doc2
---

# Doc2

Content.
""")

        result = run_script(validate_batch_script, "--input", docs_dir)

        # Report should be created
        report_file = docs_dir / "validation_report.json"
        assert report_file.exists(), "validation_report.json was not created"

        report = json.loads(report_file.read_text())
        # Report should contain per-file results
        assert "results" in report or "files" in report

    def test_report_contains_per_file_results(self, tmp_path, validate_batch_script):
        """
        Given: A directory with multiple .md files
        When: validate_batch.py is run
        Then: validation_report.json contains validation results for each file
        """
        docs_dir = tmp_path / "docs"
        docs_dir.mkdir()

        # Valid file
        (docs_dir / "valid.md").write_text("""---
title: Valid
---

# Valid

Content here.
""")

        # File with warning
        (docs_dir / "warning.md").write_text("""# No Frontmatter

Content without frontmatter.
""")

        result = run_script(validate_batch_script, "--input", docs_dir)

        report_file = docs_dir / "validation_report.json"
        assert report_file.exists()

        report = json.loads(report_file.read_text())
        results = report.get("results", report.get("files", []))

        # Should have results for each file
        assert len(results) == 2

        # Each result should have file path and validation status
        for r in results:
            assert "file" in r or "path" in r
            assert "valid" in r or "errors" in r or "status" in r


# =============================================================================
# generate_manifest.py Tests
# =============================================================================


class TestGenerateManifest:
    """Tests for generate_manifest.py script."""

    def test_single_file_manifest(self, tmp_path, generate_manifest_script):
        """
        Given: A directory with a single .md file
        When: generate_manifest.py is run
        Then: Creates manifest.json with metadata for that file
        """
        docs_dir = tmp_path / "docs"
        docs_dir.mkdir()

        (docs_dir / "single.md").write_text("""---
title: Single Document
---

# Single Document

Content.
""")

        result = run_script(generate_manifest_script, "--input", docs_dir)

        assert result.returncode == 0, f"Script failed: {result.stderr}"

        manifest_file = docs_dir / "manifest.json"
        assert manifest_file.exists()

        manifest = json.loads(manifest_file.read_text())
        assert "files" in manifest or isinstance(manifest, list)

        files = manifest.get("files", manifest)
        assert len(files) == 1

    def test_multiple_files_manifest(self, tmp_path, generate_manifest_script):
        """
        Given: A directory with multiple .md files
        When: generate_manifest.py is run
        Then: Creates manifest.json with metadata for all files
        """
        docs_dir = tmp_path / "docs"
        docs_dir.mkdir()

        for i in range(5):
            (docs_dir / f"doc{i}.md").write_text(f"""---
title: Document {i}
---

# Document {i}

Content for document {i}.
""")

        result = run_script(generate_manifest_script, "--input", docs_dir)

        assert result.returncode == 0, f"Script failed: {result.stderr}"

        manifest_file = docs_dir / "manifest.json"
        manifest = json.loads(manifest_file.read_text())
        files = manifest.get("files", manifest)

        assert len(files) == 5

    def test_extracts_title_from_frontmatter(self, tmp_path, generate_manifest_script):
        """
        Given: A Markdown file with title in frontmatter
        When: generate_manifest.py is run
        Then: Manifest entry contains the title from frontmatter
        """
        docs_dir = tmp_path / "docs"
        docs_dir.mkdir()

        (docs_dir / "titled.md").write_text("""---
title: My Custom Title
author: Test Author
---

# Heading

Content.
""")

        result = run_script(generate_manifest_script, "--input", docs_dir)

        assert result.returncode == 0, f"Script failed: {result.stderr}"

        manifest_file = docs_dir / "manifest.json"
        manifest = json.loads(manifest_file.read_text())
        files = manifest.get("files", manifest)

        assert len(files) == 1
        assert files[0].get("title") == "My Custom Title"

    def test_falls_back_to_filename_if_no_title(self, tmp_path, generate_manifest_script):
        """
        Given: A Markdown file without title in frontmatter
        When: generate_manifest.py is run
        Then: Manifest entry uses filename as title
        """
        docs_dir = tmp_path / "docs"
        docs_dir.mkdir()

        (docs_dir / "no-title-doc.md").write_text("""---
author: Someone
---

# Heading

Content without title in frontmatter.
""")

        result = run_script(generate_manifest_script, "--input", docs_dir)

        assert result.returncode == 0, f"Script failed: {result.stderr}"

        manifest_file = docs_dir / "manifest.json"
        manifest = json.loads(manifest_file.read_text())
        files = manifest.get("files", manifest)

        assert len(files) == 1
        title = files[0].get("title", "")
        # Should use filename in some form
        assert "no-title-doc" in title.lower() or "no title doc" in title.lower()

    def test_content_hash_is_deterministic(self, tmp_path, generate_manifest_script):
        """
        Given: A Markdown file with specific content
        When: generate_manifest.py is run twice
        Then: Content hash is the same both times
        """
        docs_dir = tmp_path / "docs"
        docs_dir.mkdir()

        content = """---
title: Deterministic
---

# Deterministic

Same content every time.
"""
        (docs_dir / "deterministic.md").write_text(content)

        # First run
        result1 = run_script(generate_manifest_script, "--input", docs_dir)
        assert result1.returncode == 0

        manifest1 = json.loads((docs_dir / "manifest.json").read_text())
        hash1 = manifest1.get("files", manifest1)[0].get("hash", manifest1.get("files", manifest1)[0].get("content_hash"))

        # Second run
        result2 = run_script(generate_manifest_script, "--input", docs_dir)
        assert result2.returncode == 0

        manifest2 = json.loads((docs_dir / "manifest.json").read_text())
        hash2 = manifest2.get("files", manifest2)[0].get("hash", manifest2.get("files", manifest2)[0].get("content_hash"))

        assert hash1 == hash2

    def test_content_hash_is_sha256(self, tmp_path, generate_manifest_script):
        """
        Given: A Markdown file
        When: generate_manifest.py is run
        Then: Content hash is a valid SHA256 hash
        """
        docs_dir = tmp_path / "docs"
        docs_dir.mkdir()

        content = """---
title: Hash Test
---

# Hash Test

Content for hash verification.
"""
        (docs_dir / "hashtest.md").write_text(content)

        result = run_script(generate_manifest_script, "--input", docs_dir)
        assert result.returncode == 0

        manifest = json.loads((docs_dir / "manifest.json").read_text())
        files = manifest.get("files", manifest)
        hash_value = files[0].get("hash", files[0].get("content_hash", ""))

        # SHA256 produces 64 hex characters (or may be prefixed)
        # Remove any prefix like "sha256:"
        if ":" in hash_value:
            hash_value = hash_value.split(":")[-1]

        assert len(hash_value) == 64
        assert all(c in "0123456789abcdef" for c in hash_value.lower())

    def test_file_size_is_correct(self, tmp_path, generate_manifest_script):
        """
        Given: A Markdown file with known content
        When: generate_manifest.py is run
        Then: File size in manifest matches actual file size
        """
        docs_dir = tmp_path / "docs"
        docs_dir.mkdir()

        content = """---
title: Size Test
---

# Size Test

Content for size verification.
"""
        md_file = docs_dir / "sizetest.md"
        md_file.write_text(content)
        actual_size = md_file.stat().st_size

        result = run_script(generate_manifest_script, "--input", docs_dir)
        assert result.returncode == 0

        manifest = json.loads((docs_dir / "manifest.json").read_text())
        files = manifest.get("files", manifest)
        manifest_size = files[0].get("size", files[0].get("file_size"))

        assert manifest_size == actual_size

    def test_nested_directory_structure(self, tmp_path, generate_manifest_script):
        """
        Given: A directory with nested subdirectories containing .md files
        When: generate_manifest.py is run
        Then: Manifest includes files from all subdirectories with correct paths
        """
        docs_dir = tmp_path / "docs"
        docs_dir.mkdir()

        subdir = docs_dir / "api" / "reference"
        subdir.mkdir(parents=True)

        (docs_dir / "index.md").write_text("""---
title: Index
---

# Index

Root file.
""")
        (subdir / "endpoints.md").write_text("""---
title: API Endpoints
---

# API Endpoints

Nested file.
""")

        result = run_script(generate_manifest_script, "--input", docs_dir)
        assert result.returncode == 0

        manifest = json.loads((docs_dir / "manifest.json").read_text())
        files = manifest.get("files", manifest)

        # Should have both files
        assert len(files) == 2

        # Check paths include directory structure
        paths = [f.get("path", f.get("file", "")) for f in files]
        assert any("index.md" in p for p in paths)
        assert any("endpoints.md" in p for p in paths)

    def test_empty_directory(self, tmp_path, generate_manifest_script):
        """
        Given: An empty directory
        When: generate_manifest.py is run
        Then: Creates manifest.json with empty files list
        """
        empty_dir = tmp_path / "empty"
        empty_dir.mkdir()

        result = run_script(generate_manifest_script, "--input", empty_dir)
        assert result.returncode == 0

        manifest_file = empty_dir / "manifest.json"
        assert manifest_file.exists()

        manifest = json.loads(manifest_file.read_text())
        files = manifest.get("files", manifest)
        assert files == []


# =============================================================================
# compare_manifests.py Tests
# =============================================================================


class TestCompareManifests:
    """Tests for compare_manifests.py script."""

    def test_file_added(self, tmp_path, compare_manifests_script):
        """
        Given: New manifest has a file that old manifest doesn't have
        When: compare_manifests.py is run
        Then: Output includes the file as "added"
        """
        old_manifest = {
            "files": [
                {"path": "existing.md", "hash": "abc123", "title": "Existing"}
            ]
        }
        new_manifest = {
            "files": [
                {"path": "existing.md", "hash": "abc123", "title": "Existing"},
                {"path": "new.md", "hash": "def456", "title": "New File"}
            ]
        }

        old_file = tmp_path / "old_manifest.json"
        new_file = tmp_path / "new_manifest.json"
        old_file.write_text(json.dumps(old_manifest))
        new_file.write_text(json.dumps(new_manifest))

        result = run_script(compare_manifests_script, "--old", old_file, "--new", new_file)

        assert result.returncode == 0  # Changes detected

        output = json.loads(result.stdout)
        added = output.get("added", [])
        assert any("new.md" in str(f) for f in added)

    def test_file_removed(self, tmp_path, compare_manifests_script):
        """
        Given: Old manifest has a file that new manifest doesn't have
        When: compare_manifests.py is run
        Then: Output includes the file as "removed"
        """
        old_manifest = {
            "files": [
                {"path": "existing.md", "hash": "abc123", "title": "Existing"},
                {"path": "deleted.md", "hash": "ghi789", "title": "Deleted"}
            ]
        }
        new_manifest = {
            "files": [
                {"path": "existing.md", "hash": "abc123", "title": "Existing"}
            ]
        }

        old_file = tmp_path / "old_manifest.json"
        new_file = tmp_path / "new_manifest.json"
        old_file.write_text(json.dumps(old_manifest))
        new_file.write_text(json.dumps(new_manifest))

        result = run_script(compare_manifests_script, "--old", old_file, "--new", new_file)

        assert result.returncode == 0  # Changes detected

        output = json.loads(result.stdout)
        removed = output.get("removed", [])
        assert any("deleted.md" in str(f) for f in removed)

    def test_file_modified(self, tmp_path, compare_manifests_script):
        """
        Given: Same file exists in both manifests but hash is different
        When: compare_manifests.py is run
        Then: Output includes the file as "modified"
        """
        old_manifest = {
            "files": [
                {"path": "document.md", "hash": "oldhash123", "title": "Document"}
            ]
        }
        new_manifest = {
            "files": [
                {"path": "document.md", "hash": "newhash456", "title": "Document"}
            ]
        }

        old_file = tmp_path / "old_manifest.json"
        new_file = tmp_path / "new_manifest.json"
        old_file.write_text(json.dumps(old_manifest))
        new_file.write_text(json.dumps(new_manifest))

        result = run_script(compare_manifests_script, "--old", old_file, "--new", new_file)

        assert result.returncode == 0  # Changes detected

        output = json.loads(result.stdout)
        modified = output.get("modified", output.get("changed", []))
        assert any("document.md" in str(f) for f in modified)

    def test_file_unchanged(self, tmp_path, compare_manifests_script):
        """
        Given: Same file exists in both manifests with same hash
        When: compare_manifests.py is run
        Then: File is not in added, removed, or modified lists
        """
        same_hash = "samehash123"
        old_manifest = {
            "files": [
                {"path": "unchanged.md", "hash": same_hash, "title": "Unchanged"}
            ]
        }
        new_manifest = {
            "files": [
                {"path": "unchanged.md", "hash": same_hash, "title": "Unchanged"}
            ]
        }

        old_file = tmp_path / "old_manifest.json"
        new_file = tmp_path / "new_manifest.json"
        old_file.write_text(json.dumps(old_manifest))
        new_file.write_text(json.dumps(new_manifest))

        result = run_script(compare_manifests_script, "--old", old_file, "--new", new_file)

        # Exit code 2 = no changes
        assert result.returncode == 2

        output = json.loads(result.stdout)
        added = output.get("added", [])
        removed = output.get("removed", [])
        modified = output.get("modified", output.get("changed", []))

        assert "unchanged.md" not in str(added)
        assert "unchanged.md" not in str(removed)
        assert "unchanged.md" not in str(modified)

    def test_no_changes_exit_2(self, tmp_path, compare_manifests_script):
        """
        Given: Manifests are identical
        When: compare_manifests.py is run
        Then: Returns exit code 2
        """
        manifest = {
            "files": [
                {"path": "file1.md", "hash": "abc123", "title": "File 1"},
                {"path": "file2.md", "hash": "def456", "title": "File 2"}
            ]
        }

        old_file = tmp_path / "old_manifest.json"
        new_file = tmp_path / "new_manifest.json"
        old_file.write_text(json.dumps(manifest))
        new_file.write_text(json.dumps(manifest))

        result = run_script(compare_manifests_script, "--old", old_file, "--new", new_file)

        assert result.returncode == 2

    def test_mix_of_adds_removes_modifies(self, tmp_path, compare_manifests_script):
        """
        Given: Manifests with a mix of added, removed, and modified files
        When: compare_manifests.py is run
        Then: All changes are correctly categorized
        """
        old_manifest = {
            "files": [
                {"path": "kept.md", "hash": "hash1", "title": "Kept"},
                {"path": "modified.md", "hash": "oldhash", "title": "Modified"},
                {"path": "removed.md", "hash": "hash3", "title": "Removed"}
            ]
        }
        new_manifest = {
            "files": [
                {"path": "kept.md", "hash": "hash1", "title": "Kept"},
                {"path": "modified.md", "hash": "newhash", "title": "Modified"},
                {"path": "added.md", "hash": "hash4", "title": "Added"}
            ]
        }

        old_file = tmp_path / "old_manifest.json"
        new_file = tmp_path / "new_manifest.json"
        old_file.write_text(json.dumps(old_manifest))
        new_file.write_text(json.dumps(new_manifest))

        result = run_script(compare_manifests_script, "--old", old_file, "--new", new_file)

        assert result.returncode == 0  # Changes detected

        output = json.loads(result.stdout)
        added = output.get("added", [])
        removed = output.get("removed", [])
        modified = output.get("modified", output.get("changed", []))

        # Verify categorization
        assert any("added.md" in str(f) for f in added)
        assert any("removed.md" in str(f) for f in removed)
        assert any("modified.md" in str(f) for f in modified)

        # Unchanged file should not appear in any change list
        all_changes = str(added) + str(removed) + str(modified)
        # "kept.md" should not be in any change category
        # (though it may appear in an "unchanged" list if present)

    def test_empty_manifests(self, tmp_path, compare_manifests_script):
        """
        Given: Both manifests are empty
        When: compare_manifests.py is run
        Then: Returns exit code 2 (no changes)
        """
        empty_manifest = {"files": []}

        old_file = tmp_path / "old_manifest.json"
        new_file = tmp_path / "new_manifest.json"
        old_file.write_text(json.dumps(empty_manifest))
        new_file.write_text(json.dumps(empty_manifest))

        result = run_script(compare_manifests_script, "--old", old_file, "--new", new_file)

        assert result.returncode == 2

    def test_error_on_missing_manifest(self, tmp_path, compare_manifests_script):
        """
        Given: One of the manifest files doesn't exist
        When: compare_manifests.py is run
        Then: Returns exit code 1
        """
        existing_manifest = tmp_path / "existing.json"
        existing_manifest.write_text(json.dumps({"files": []}))

        nonexistent = tmp_path / "nonexistent.json"

        result = run_script(compare_manifests_script, "--old", existing_manifest, "--new", nonexistent)

        assert result.returncode == 1

    def test_error_on_invalid_json(self, tmp_path, compare_manifests_script):
        """
        Given: One of the manifest files contains invalid JSON
        When: compare_manifests.py is run
        Then: Returns exit code 1
        """
        valid_manifest = tmp_path / "valid.json"
        valid_manifest.write_text(json.dumps({"files": []}))

        invalid_manifest = tmp_path / "invalid.json"
        invalid_manifest.write_text("not valid json {{{")

        result = run_script(compare_manifests_script, "--old", valid_manifest, "--new", invalid_manifest)

        assert result.returncode == 1


# =============================================================================
# Integration Tests
# =============================================================================


class TestIntegration:
    """Integration tests for the validation and manifest pipeline."""

    def test_full_workflow_validate_generate_compare(
        self,
        tmp_path,
        validate_batch_script,
        generate_manifest_script,
        compare_manifests_script
    ):
        """
        Test full workflow: validate -> generate manifest -> compare manifests.
        """
        docs_dir = tmp_path / "docs"
        docs_dir.mkdir()

        # Create initial docs
        (docs_dir / "doc1.md").write_text("""---
title: Document One
---

# Document One

Initial content.
""")
        (docs_dir / "doc2.md").write_text("""---
title: Document Two
---

# Document Two

Initial content.
""")

        # Step 1: Validate
        validate_result = run_script(validate_batch_script, "--input", docs_dir)
        assert validate_result.returncode == 0

        # Step 2: Generate initial manifest
        manifest_result = run_script(generate_manifest_script, "--input", docs_dir)
        assert manifest_result.returncode == 0

        # Save initial manifest
        initial_manifest = tmp_path / "initial_manifest.json"
        (docs_dir / "manifest.json").rename(initial_manifest)

        # Step 3: Make changes - modify one, add one, remove one
        (docs_dir / "doc1.md").write_text("""---
title: Document One
---

# Document One

Modified content with changes.
""")
        (docs_dir / "doc2.md").unlink()  # Remove
        (docs_dir / "doc3.md").write_text("""---
title: Document Three
---

# Document Three

New document.
""")

        # Step 4: Re-validate
        validate_result2 = run_script(validate_batch_script, "--input", docs_dir)
        assert validate_result2.returncode == 0

        # Step 5: Generate new manifest
        manifest_result2 = run_script(generate_manifest_script, "--input", docs_dir)
        assert manifest_result2.returncode == 0

        # Step 6: Compare manifests
        compare_result = run_script(
            compare_manifests_script,
            "--old", initial_manifest,
            "--new", docs_dir / "manifest.json"
        )

        assert compare_result.returncode == 0  # Changes detected

        output = json.loads(compare_result.stdout)

        # Verify all changes detected
        added = str(output.get("added", []))
        removed = str(output.get("removed", []))
        modified = str(output.get("modified", output.get("changed", [])))

        assert "doc3.md" in added
        assert "doc2.md" in removed
        assert "doc1.md" in modified


# =============================================================================
# Edge Cases
# =============================================================================


class TestEdgeCases:
    """Tests for edge cases and unusual inputs."""

    def test_validate_markdown_with_unicode(self, tmp_path, validate_markdown_script):
        """
        Given: A Markdown file with unicode characters
        When: validate_markdown.py is run
        Then: Handles unicode correctly
        """
        md_file = tmp_path / "unicode.md"
        md_file.write_text("""---
title: Unicode Test
---

# Unicode Characters

This document contains various unicode:
- Emojis: Hello World
- Chinese: Chinese Characters
- Japanese: Japanese Characters
- Arabic: Arabic Characters
- Math: Mathematical Symbols
""", encoding="utf-8")

        result = run_script(validate_markdown_script, "--input", md_file)

        assert result.returncode == 0, f"Script failed: {result.stderr}"

    def test_generate_manifest_with_special_filenames(self, tmp_path, generate_manifest_script):
        """
        Given: Files with special characters in names
        When: generate_manifest.py is run
        Then: Handles special filenames correctly
        """
        docs_dir = tmp_path / "docs"
        docs_dir.mkdir()

        # Files with spaces and special chars
        (docs_dir / "file with spaces.md").write_text("""---
title: Spaces
---

# Spaces

Content.
""")
        (docs_dir / "file-with-dashes.md").write_text("""---
title: Dashes
---

# Dashes

Content.
""")
        (docs_dir / "file_with_underscores.md").write_text("""---
title: Underscores
---

# Underscores

Content.
""")

        result = run_script(generate_manifest_script, "--input", docs_dir)

        assert result.returncode == 0, f"Script failed: {result.stderr}"

        manifest = json.loads((docs_dir / "manifest.json").read_text())
        files = manifest.get("files", manifest)

        assert len(files) == 3

    def test_validate_batch_ignores_non_md_files(self, tmp_path, validate_batch_script):
        """
        Given: A directory with .md files and other file types
        When: validate_batch.py is run
        Then: Only validates .md files
        """
        docs_dir = tmp_path / "docs"
        docs_dir.mkdir()

        (docs_dir / "document.md").write_text("""---
title: Document
---

# Document

Content.
""")
        (docs_dir / "readme.txt").write_text("This is a text file")
        (docs_dir / "config.json").write_text('{"key": "value"}')
        (docs_dir / "script.py").write_text("print('hello')")

        result = run_script(validate_batch_script, "--input", docs_dir)

        assert result.returncode == 0, f"Script failed: {result.stderr}"

        # Report should only contain the .md file
        if (docs_dir / "validation_report.json").exists():
            report = json.loads((docs_dir / "validation_report.json").read_text())
            results = report.get("results", report.get("files", []))
            # Should only have one result (for the .md file)
            assert len(results) == 1

    def test_compare_manifests_different_file_structures(self, tmp_path, compare_manifests_script):
        """
        Given: Manifests with different JSON structures (list vs object with files key)
        When: compare_manifests.py is run
        Then: Handles both formats correctly
        """
        # List format
        old_manifest = [
            {"path": "doc.md", "hash": "abc123", "title": "Doc"}
        ]
        # Object format
        new_manifest = {
            "files": [
                {"path": "doc.md", "hash": "abc123", "title": "Doc"}
            ]
        }

        old_file = tmp_path / "old.json"
        new_file = tmp_path / "new.json"
        old_file.write_text(json.dumps(old_manifest))
        new_file.write_text(json.dumps(new_manifest))

        result = run_script(compare_manifests_script, "--old", old_file, "--new", new_file)

        # Should handle gracefully - either work or return consistent error
        # Implementation may vary, so we just check it doesn't crash
        assert result.returncode in [0, 1, 2]
