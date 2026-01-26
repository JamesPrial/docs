#!/usr/bin/env python3
"""
Validate directory of Markdown files.

CLI tool for batch validation of Markdown files in a directory.
Generates a validation report with summary and per-file results.

Exit codes:
    0 - All files valid (warnings are okay)
    1 - Has errors
"""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from validate_markdown import validate_file


def validate_directory(
    input_dir: Path,
    check_links: bool = False,
    min_length: int = 0,
) -> dict[str, Any]:
    """Validate all Markdown files in a directory.

    Args:
        input_dir: Directory containing Markdown files.
        check_links: Whether to check internal links.
        min_length: Minimum content length required.

    Returns:
        Validation report dict with summary and per-file results.
    """
    report: dict[str, Any] = {
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "input_directory": str(input_dir),
        "options": {
            "check_links": check_links,
            "min_length": min_length,
        },
        "summary": {
            "total_files": 0,
            "valid_files": 0,
            "invalid_files": 0,
            "files_with_warnings": 0,
            "total_errors": 0,
            "total_warnings": 0,
        },
        "files": [],
    }

    # Find all Markdown files
    md_files = sorted(input_dir.rglob("*.md"))

    if not md_files:
        return report

    for md_file in md_files:
        # Validate file
        result = validate_file(
            md_file,
            check_links=check_links,
            min_length=min_length,
            base_dir=input_dir,
        )

        # Calculate relative path
        try:
            relative_path = md_file.relative_to(input_dir)
        except ValueError:
            relative_path = md_file

        # Add file result to report
        file_result = {
            "path": str(relative_path),
            "valid": result["valid"],
            "errors": result["errors"],
            "warnings": result["warnings"],
        }
        report["files"].append(file_result)

        # Update summary
        report["summary"]["total_files"] += 1
        report["summary"]["total_errors"] += len(result["errors"])
        report["summary"]["total_warnings"] += len(result["warnings"])

        if result["valid"]:
            report["summary"]["valid_files"] += 1
        else:
            report["summary"]["invalid_files"] += 1

        if result["warnings"]:
            report["summary"]["files_with_warnings"] += 1

    return report


def main() -> int:
    """Main entry point.

    Returns:
        Exit code (0=all valid, 1=has errors, 2=warnings only).
    """
    parser = argparse.ArgumentParser(
        description="Validate directory of Markdown files",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Validation checks (applied to each file):
  - File exists and is readable
  - File is non-empty
  - Valid YAML frontmatter (optional, generates warning)
  - Minimum content length (if --min-length specified)
  - No broken internal links (if --check-links specified)

Output format (validation_report.json):
{
  "timestamp": "2026-01-26T02:00:00Z",
  "input_directory": "/path/to/docs",
  "summary": {
    "total_files": 110,
    "valid_files": 108,
    "invalid_files": 2,
    "files_with_warnings": 15,
    "total_errors": 3,
    "total_warnings": 20
  },
  "files": [
    {
      "path": "getting-started.md",
      "valid": true,
      "errors": [],
      "warnings": []
    }
  ]
}

Exit codes:
  0 - All files are valid (no errors)
  1 - Has validation errors
  2 - Has warnings only (no errors)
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
        help="Output report file (default: validation_report.json in input dir)",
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

    input_dir = args.input
    # Default output to input directory
    output_path = args.output if args.output else input_dir / "validation_report.json"

    # Validate input directory
    if not input_dir.exists():
        print(f"Error: Input directory does not exist: {input_dir}", file=sys.stderr)
        return 1

    if not input_dir.is_dir():
        print(f"Error: Input path is not a directory: {input_dir}", file=sys.stderr)
        return 1

    # Run validation
    report = validate_directory(
        input_dir,
        check_links=args.check_links,
        min_length=args.min_length,
    )

    # Write report to file
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    print(f"Validation report written to: {output_path}")

    # Print summary
    summary = report["summary"]
    print(f"\nSummary:")
    print(f"  Total files: {summary['total_files']}")
    print(f"  Valid files: {summary['valid_files']}")
    print(f"  Invalid files: {summary['invalid_files']}")
    print(f"  Files with warnings: {summary['files_with_warnings']}")
    print(f"  Total errors: {summary['total_errors']}")
    print(f"  Total warnings: {summary['total_warnings']}")

    # Determine exit code
    # 0 = all valid (no errors, no warnings)
    # 1 = has errors
    # 2 = has warnings only
    if summary["invalid_files"] > 0:
        return 1
    elif summary["total_warnings"] > 0:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
