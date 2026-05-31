from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional


def resolve_runtime_dir(
    anchor: Optional[Path] = None,
    *,
    frozen: Optional[bool] = None,
    executable: Optional[Path] = None,
) -> Path:
    if frozen is None:
        frozen = getattr(sys, "frozen", False)

    if frozen:
        return Path(executable or sys.executable).resolve().parent

    anchor_path = Path(anchor or __file__).resolve()
    search_dir = anchor_path.parent if anchor_path.is_file() else anchor_path

    for candidate in [search_dir, *search_dir.parents]:
        if (candidate / "main.py").exists() and (candidate / "backend").exists():
            return candidate
        if candidate.name == "package" and candidate.parent.name:
            return candidate

    return search_dir


def get_runtime_env_path(anchor: Optional[Path] = None) -> Path:
    return resolve_runtime_dir(anchor=anchor) / ".env"


def get_runtime_database_path(anchor: Optional[Path] = None) -> Path:
    return resolve_runtime_dir(anchor=anchor) / "ai_polish.db"
