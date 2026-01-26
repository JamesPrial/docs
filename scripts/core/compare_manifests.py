#!/usr/bin/env python3
"""
Compare two manifest files and generate a diff.

CLI tool for diffing two manifest.json files to identify added,
removed, and modified files between versions.

Exit codes:
    0 - Has changes
    1 - Error
    2 - No changes
"""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def load_manifest(file_path: Path) -> dict[str, Any] | None:
    """Load and parse a manifest file.

    Args:
        file_path: Path to the manifest file.

    Returns:
        Manifest dict or None on error.
    """
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"Error loading manifest {file_path}: {e}", file=sys.stderr)
        return None


def build_file_index(manifest: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Build an index of files by path.

    Args:
        manifest: Manifest dict.

    Returns:
        Dict mapping file paths to their metadata.
    """
    index = {}
    for file_entry in manifest.get("files", []):
        path = file_entry.get("path")
        if path:
            index[path] = file_entry
    return index


def compare_file_entries(
    old_entry: dict[str, Any],
    new_entry: dict[str, Any],
) -> dict[str, Any] | None:
    """Compare two file entries and return changes if any.

    Args:
        old_entry: File entry from old manifest.
        new_entry: File entry from new manifest.

    Returns:
        Changes dict or None if no changes.
    """
    changes = {}

    # Compare content hash (support both "content_hash" and "hash" keys)
    old_hash = old_entry.get("content_hash") or old_entry.get("hash")
    new_hash = new_entry.get("content_hash") or new_entry.get("hash")
    if old_hash != new_hash:
        changes["content_hash"] = {"old": old_hash, "new": new_hash}

    # Compare size
    old_size = old_entry.get("size")
    new_size = new_entry.get("size")
    if old_size != new_size:
        changes["size"] = {"old": old_size, "new": new_size}

    # Compare title
    old_title = old_entry.get("title")
    new_title = new_entry.get("title")
    if old_title != new_title:
        changes["title"] = {"old": old_title, "new": new_title}

    # Compare source_url
    old_url = old_entry.get("source_url")
    new_url = new_entry.get("source_url")
    if old_url != new_url:
        changes["source_url"] = {"old": old_url, "new": new_url}

    if changes:
        return changes
    return None


def compare_manifests(
    old_manifest: dict[str, Any],
    new_manifest: dict[str, Any],
) -> dict[str, Any]:
    """Compare two manifests and generate a diff.

    Args:
        old_manifest: Old/previous manifest.
        new_manifest: New/current manifest.

    Returns:
        Diff dict with added, removed, and modified lists.
    """
    diff: dict[str, Any] = {
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "old_manifest": {
            "source": old_manifest.get("source"),
            "last_updated": old_manifest.get("last_updated"),
            "total_files": old_manifest.get("total_files", 0),
        },
        "new_manifest": {
            "source": new_manifest.get("source"),
            "last_updated": new_manifest.get("last_updated"),
            "total_files": new_manifest.get("total_files", 0),
        },
        "summary": {
            "added": 0,
            "removed": 0,
            "modified": 0,
            "unchanged": 0,
        },
        "added": [],
        "removed": [],
        "modified": [],
    }

    # Build indexes
    old_index = build_file_index(old_manifest)
    new_index = build_file_index(new_manifest)

    old_paths = set(old_index.keys())
    new_paths = set(new_index.keys())

    # Find added files (in new but not in old)
    added_paths = new_paths - old_paths
    for path in sorted(added_paths):
        entry = new_index[path]
        diff["added"].append({
            "path": path,
            "title": entry.get("title"),
            "size": entry.get("size"),
        })
    diff["summary"]["added"] = len(added_paths)

    # Find removed files (in old but not in new)
    removed_paths = old_paths - new_paths
    for path in sorted(removed_paths):
        entry = old_index[path]
        diff["removed"].append({
            "path": path,
            "title": entry.get("title"),
            "size": entry.get("size"),
        })
    diff["summary"]["removed"] = len(removed_paths)

    # Find modified files (in both but changed)
    common_paths = old_paths & new_paths
    for path in sorted(common_paths):
        old_entry = old_index[path]
        new_entry = new_index[path]

        changes = compare_file_entries(old_entry, new_entry)
        if changes:
            diff["modified"].append({
                "path": path,
                "changes": changes,
            })
        else:
            diff["summary"]["unchanged"] += 1

    diff["summary"]["modified"] = len(diff["modified"])

    return diff


def main() -> int:
    """Main entry point.

    Returns:
        Exit code (0=has changes, 1=error, 2=no changes).
    """
    parser = argparse.ArgumentParser(
        description="Compare two manifest files and generate a diff",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Output format (diff.json):
{
  "timestamp": "2026-01-26T02:00:00Z",
  "old_manifest": {
    "source": "claude-code",
    "last_updated": "2026-01-25T02:00:00Z",
    "total_files": 100
  },
  "new_manifest": {
    "source": "claude-code",
    "last_updated": "2026-01-26T02:00:00Z",
    "total_files": 110
  },
  "summary": {
    "added": 12,
    "removed": 2,
    "modified": 5,
    "unchanged": 93
  },
  "added": [
    {"path": "new-file.md", "title": "New Feature", "size": 1234}
  ],
  "removed": [
    {"path": "old-file.md", "title": "Deprecated", "size": 567}
  ],
  "modified": [
    {"path": "updated.md", "changes": {"content_hash": {"old": "...", "new": "..."}}}
  ]
}

Exit codes:
  0 - Has changes (added, removed, or modified files)
  1 - Error (file not found, invalid JSON, etc.)
  2 - No changes (manifests are identical)
        """,
    )
    parser.add_argument(
        "--old",
        required=True,
        type=Path,
        help="Old/previous manifest.json file",
    )
    parser.add_argument(
        "--new",
        required=True,
        type=Path,
        help="New/current manifest.json file",
    )
    parser.add_argument(
        "--output",
        "-o",
        type=Path,
        default=None,
        help="Output diff file (default: stdout as JSON)",
    )

    args = parser.parse_args()

    # Load manifests
    old_manifest = load_manifest(args.old)
    if old_manifest is None:
        return 1

    new_manifest = load_manifest(args.new)
    if new_manifest is None:
        return 1

    # Compare manifests
    diff = compare_manifests(old_manifest, new_manifest)

    # Output diff as JSON
    if args.output:
        # Write to file
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(diff, f, indent=2)
        print(f"Diff written to: {args.output}", file=sys.stderr)
    else:
        # Output to stdout
        print(json.dumps(diff, indent=2))

    # Print summary to stderr
    summary = diff["summary"]
    print(f"\nSummary:", file=sys.stderr)
    print(f"  Added: {summary['added']}", file=sys.stderr)
    print(f"  Removed: {summary['removed']}", file=sys.stderr)
    print(f"  Modified: {summary['modified']}", file=sys.stderr)
    print(f"  Unchanged: {summary['unchanged']}", file=sys.stderr)

    # Determine exit code
    has_changes = (
        summary["added"] > 0 or
        summary["removed"] > 0 or
        summary["modified"] > 0
    )

    if has_changes:
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
