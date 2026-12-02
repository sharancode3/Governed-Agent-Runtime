"""Compute a deterministic source tree SHA-256 digest for GAR provenance."""

from __future__ import annotations

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INCLUDE_ROOTS = (
    "app",
    "policies",
    "migrations",
    "tests",
    "web/src",
    "pyproject.toml",
)
EXCLUDE_PARTS = {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", "node_modules", "dist"}


def compute_source_digest(root: Path = ROOT) -> tuple[str, int]:
    """Return (sha256_hex, file_count) over canonical project source files."""
    files: list[Path] = []
    for rel in INCLUDE_ROOTS:
        target = root / rel
        if not target.exists():
            continue
        if target.is_file():
            files.append(target)
        else:
            for p in target.rglob("*"):
                if p.is_file() and not any(part in EXCLUDE_PARTS for part in p.parts) and p.suffix != ".pyc":
                    files.append(p)
    files = sorted(set(files), key=lambda p: p.relative_to(root).as_posix())
    h = hashlib.sha256()
    for p in files:
        rel_posix = p.relative_to(root).as_posix()
        h.update(rel_posix.encode("utf-8"))
        h.update(b"\x00")
        h.update(p.read_bytes())
        h.update(b"\x00")
    return h.hexdigest(), len(files)


if __name__ == "__main__":
    digest, count = compute_source_digest()
    print(f"source_digest_sha256={digest} files={count}")
