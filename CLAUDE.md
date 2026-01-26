# CLAUDE.md

This file provides guidance to Claude Code when working with code in this repository.

## Repository Overview

Automatically-updated mirror of Anthropic documentation. Uses GitHub Actions to fetch, clean, and store documentation from multiple sources daily.

## Architecture

**Unix Philosophy**: Each script does ONE thing well. Scripts communicate via JSON files and exit codes.

### Pipeline Stages

```
discover_sitemap.py → filter_urls.py → check_freshness.py → fetch_batch.py
                                                                  ↓
                                         html_to_markdown.py (if HTML)
                                                                  ↓
                              clean_markdown.py → extract_frontmatter.py
                                                                  ↓
                              validate_batch.py → generate_manifest.py
```

### Documentation Sources

| Source | URL Pattern | Content Type |
|--------|-------------|--------------|
| api-docs | docs.claude.com/en/api/ | Markdown |
| claude-code | docs.claude.com/en/docs/ | Markdown |
| news | anthropic.com/news/ | HTML |
| research | anthropic.com/research/ | HTML |

## Directory Structure

```
scripts/
├── core/                    # Universal pipeline scripts
│   ├── discover_sitemap.py  # Parse sitemap.xml → urls.json
│   ├── filter_urls.py       # Filter by regex pattern
│   ├── check_freshness.py   # ETag/hash change detection
│   ├── fetch_batch.py       # Parallel URL fetching
│   ├── html_to_markdown.py  # HTML → Markdown conversion
│   ├── clean_markdown.py    # Link fixing, artifact removal
│   ├── extract_frontmatter.py # Add YAML metadata
│   ├── validate_batch.py    # Content validation
│   ├── generate_manifest.py # Create manifest.json
│   ├── compare_manifests.py # Diff manifests for changelog
│   └── requirements.txt
└── sources/                 # Per-source configs
    ├── api-docs/config.json
    ├── claude-code/config.json
    ├── news/config.json
    └── research/config.json

docs/                        # Output + Docsify site
├── api/                     # API documentation
├── claude-code/             # CLI documentation
├── news/                    # Blog posts
├── research/               # Research papers
├── index.html              # Docsify config
└── _sidebar.md             # Navigation

tests/                       # Pytest test suite
├── test_stage1_discovery.py
├── test_stage2_fetch.py
├── test_stage3_cleaning.py
└── test_stage4_validation.py
```

## Common Commands

### Run Tests
```bash
pip install pytest responses
python3 -m pytest tests/ -v
```

### Test Individual Scripts
```bash
# Discover URLs from sitemap
python scripts/core/discover_sitemap.py \
  --url https://docs.claude.com/sitemap.xml \
  --output urls.json

# Filter to specific section
python scripts/core/filter_urls.py \
  --input urls.json \
  --pattern "/en/docs/" \
  --output filtered.json

# Fetch content
python scripts/core/fetch_batch.py \
  --urls filtered.json \
  --output raw/ \
  --rate-limit 0.5
```

### Serve Docs Locally
```bash
npx docsify-cli serve docs
# Access at http://localhost:3000
```

### Trigger Workflow Manually
```bash
# Update all sources
gh workflow run update-anthropic-docs.yml

# Update specific source
gh workflow run update-anthropic-docs.yml -f source=claude-code

# Force full refresh
gh workflow run update-anthropic-docs.yml -f force_refresh=true
```

## Script Exit Codes

| Code | Meaning |
|------|---------|
| 0 | Success |
| 1 | Error |
| 2 | Partial success / No changes |

## Testing Patterns

- **Subprocess testing gotcha**: `unittest.mock.patch` doesn't work with subprocess calls - mocks apply to parent process only
- **Solution**: Use `file://` URLs for testing scripts that fetch HTTP content (see `test_stage2_fetch.py`)
- **Content hashes**: Scripts use raw hex hashes (not `sha256:` prefixed)
- **Exit code 2**: Means "no changes" for freshness checks, "warnings only" for validation

## Source Config Format

```json
{
  "name": "Human-readable name",
  "sitemap_url": "https://...",
  "url_filter": "/en/docs/",
  "content_type": "markdown|html",
  "output_dir": "docs/section",
  "rate_limit_seconds": 0.5,
  "html_selectors": {
    "content": "article, main",
    "remove": "nav, footer"
  }
}
```

## Output Formats

### Markdown with Frontmatter
```yaml
---
title: "Document Title"
source_url: "https://..."
source_name: "api-docs"
last_fetched: "2026-01-26T02:00:00Z"
sections: ["API", "Messages"]
---
```

### manifest.json
```json
{
  "source": "api-docs",
  "last_updated": "2026-01-26T02:00:00Z",
  "total_files": 76,
  "files": [{"path": "...", "title": "...", "content_hash": "abc123def..."}]
}
```
