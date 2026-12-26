"""Create a clean EduScholar AI deployment archive excluding secrets, virtualenvs, and caches."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
import zipfile

EXCLUDED_DIRS = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "node_modules",
    "dist",
    "dist-ssr",
    "htmlcov",
    "backups",
    ".vscode",
    ".idea",
}

EXCLUDED_FILENAMES = {
    ".coverage",
    ".DS_Store",
    "Thumbs.db",
    "admin_py.py",
}

EXCLUDED_SUFFIXES = (
    ".pyc",
    ".pyo",
    ".pyd",
    ".log",
    ".zip",
    ".tar.gz",
    ".local",
)


def is_excluded(rel_path: Path) -> bool:
    for part in rel_path.parts[:-1]:
        if part in EXCLUDED_DIRS:
            return True

    name = rel_path.name
    if name in EXCLUDED_DIRS or name in EXCLUDED_FILENAMES:
        return True
    if name == ".env":
        return True
    if name.startswith(".env.") and name != ".env.example":
        return True
    if any(name.endswith(suffix) for suffix in EXCLUDED_SUFFIXES):
        return True
    return False


def build_archive(source_root: Path, output_zip: Path) -> tuple[int, list[str]]:
    source_root = source_root.resolve()
    output_zip = output_zip.resolve()
    output_zip.parent.mkdir(parents=True, exist_ok=True)

    included: list[str] = []
    with zipfile.ZipFile(output_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(source_root.rglob("*")):
            if not path.is_file():
                continue
            if path.resolve() == output_zip:
                continue
            rel = path.relative_to(source_root)
            if is_excluded(rel):
                continue
            zf.write(path, arcname=rel.as_posix())
            included.append(rel.as_posix())

    return len(included), included


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source",
        default=str(Path(__file__).resolve().parents[1]),
        help="Project root directory to package.",
    )
    parser.add_argument(
        "--output",
        required=True,
        help="Output ZIP file path.",
    )
    args = parser.parse_args()

    count, included = build_archive(Path(args.source), Path(args.output))
    print(f"Created clean archive: {args.output} ({count} files)")

    # Safety assertion: never allow real env files, virtualenvs, or node_modules into the zip.
    violations = [
        p
        for p in included
        if p.endswith("/.env")
        or p == ".env"
        or "/.venv/" in f"/{p}"
        or "/node_modules/" in f"/{p}"
        or "/__pycache__/" in f"/{p}"
    ]
    if violations:
        print(f"ERROR: Forbidden files detected in archive: {violations}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
