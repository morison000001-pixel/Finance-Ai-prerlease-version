#!/usr/bin/env python3
"""Assemble a sanitized tree that is safe to share publicly."""

from __future__ import annotations

import argparse
import fnmatch
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

INCLUDE_ITEMS = [
    "README.md",
    "LICENSE",
    "CODE_OF_CONDUCT.md",
    "CONTRIBUTING.md",
    "docs",
    "analytics",
    "market_data",
    "trading-copilot-ui",
]

EXCLUDE_GLOB_PATTERNS = [
    "**/__pycache__",
    "**/.pytest_cache",
    "**/.DS_Store",
    "**/node_modules",
    "**/.vite",
    "**/.idea",
    "**/.vscode",
    "**/dist",
    "**/coverage",
    "**/playwright-report",
    "**/test-results",
]

SENSITIVE_ROOTS = {
    ROOT / "orchestrator",
    ROOT / "ml",
    ROOT / "market-data",
    ROOT / "data",
    ROOT / "ta4j-core",
    ROOT / "ta4j-examples",
    ROOT / "ta4j-service",
}


def should_skip(path: Path) -> bool:
    """Return True if the path should be excluded based on the glob filters."""
    relative = path.relative_to(ROOT)
    for pattern in EXCLUDE_GLOB_PATTERNS:
        if fnmatch.fnmatch(str(relative), pattern):
            return True
    return False


def copy_item(source: Path, destination_root: Path) -> None:
    """Copy file or directory into the destination tree."""
    target = destination_root / source.name
    if source.is_dir():
        shutil.copytree(
            source,
            target,
            ignore=shutil.ignore_patterns(*[pattern.split("**/")[-1] for pattern in EXCLUDE_GLOB_PATTERNS if pattern.startswith("**/")]),
            dirs_exist_ok=False,
        )
    else:
        shutil.copy2(source, target)


def remove_excluded(destination_root: Path) -> None:
    """Clean up any files that match exclusion globs inside destination tree."""
    for path in destination_root.rglob("*"):
        if should_skip(ROOT / path.relative_to(destination_root)) and path.exists():
            if path.is_dir():
                shutil.rmtree(path, ignore_errors=True)
            else:
                path.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate a sanitized public snapshot of the repository.")
    parser.add_argument(
        "--output",
        required=True,
        help="Destination directory for the public snapshot. It must not already exist unless --force is provided.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Allow overwriting an existing destination directory.",
    )
    args = parser.parse_args()

    destination = Path(args.output).resolve()

    if destination.exists():
        if not args.force:
            print(f"Destination {destination} already exists. Use --force to overwrite.")
            return 1
        shutil.rmtree(destination)

    # Sanity check to prevent accidental leakage.
    missing_sensitive = [path for path in SENSITIVE_ROOTS if not path.exists()]
    if missing_sensitive:
        print("Warning: expected sensitive directories were not found:")
        for path in missing_sensitive:
            print(f"  - {path.relative_to(ROOT)}")
        print("Continue only if you have intentionally moved or renamed these paths.")

    destination.mkdir(parents=True, exist_ok=True)

    for item in INCLUDE_ITEMS:
        source = ROOT / item
        if not source.exists():
            print(f"Skipping {item}: not found.")
            continue
        print(f"Copying {item} -> {destination}")
        copy_item(source, destination)

    remove_excluded(destination)

    print("\nPublic snapshot created at:", destination)
    print("Review the contents before pushing to a public repository.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
