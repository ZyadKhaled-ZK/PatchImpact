"""Unity `.meta` GUID mapping (FR-9)."""

from __future__ import annotations

import re
from pathlib import Path

_GUID_RE = re.compile(r"^guid:\s*([0-9a-fA-F]{32})\s*$", re.MULTILINE)


def read_guid(meta_path: Path) -> str | None:
    try:
        text = meta_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    match = _GUID_RE.search(text)
    return match.group(1).lower() if match else None


def scan_meta(repo_root: Path, paths: list[str] | None = None) -> dict[str, str]:
    """Map asset path (posix, relative) -> GUID for every `.meta` in the tree."""
    mapping: dict[str, str] = {}
    root = Path(repo_root)
    candidates = [Path(p) for p in paths] if paths is not None else root.rglob("*.meta")
    for meta in candidates:
        if not meta.is_absolute():
            meta = root / meta
        if meta.suffix != ".meta" or not meta.exists():
            continue
        guid = read_guid(meta)
        if not guid:
            continue
        asset = meta.relative_to(root).as_posix()[: -len(".meta")]
        mapping[asset] = guid
    return mapping
