import json
from pathlib import Path
from typing import Any, Dict, Optional


DEFAULT_VERSION_METADATA: Dict[str, Any] = {
    "version": "0.0.0-local",
    "display_version": "0.0.0",
    "shortcut_name": "AIGC-Polish-Assistant",
    "shortcut_aliases": ["AIGC-Polish-Assistant"],
    "shortcut_description": "启动 AIGC 论文降 AI 与精准改写助手",
}


def get_version_file_path(base_dir: Optional[Path] = None) -> Path:
    runtime_dir = Path(base_dir) if base_dir is not None else Path(__file__).resolve().parent
    return runtime_dir / "version.json"


def load_version_metadata(version_file: Optional[Path] = None) -> Dict[str, Any]:
    path = Path(version_file) if version_file is not None else get_version_file_path()
    metadata = dict(DEFAULT_VERSION_METADATA)

    if path.exists():
        loaded = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            metadata.update(loaded)

    aliases = metadata.get("shortcut_aliases")
    if not isinstance(aliases, list) or not aliases:
        aliases = [metadata["shortcut_name"]]

    metadata["shortcut_aliases"] = [str(alias).strip() for alias in aliases if str(alias).strip()]
    metadata["shortcut_name"] = str(metadata.get("shortcut_name") or metadata["shortcut_aliases"][0]).strip()
    metadata["shortcut_description"] = str(
        metadata.get("shortcut_description") or DEFAULT_VERSION_METADATA["shortcut_description"]
    ).strip()
    metadata["version"] = str(metadata.get("version") or DEFAULT_VERSION_METADATA["version"]).strip()
    metadata["display_version"] = str(
        metadata.get("display_version") or metadata["version"].replace("-local", "")
    ).strip()
    return metadata


VERSION_METADATA = load_version_metadata()
LOCAL_APP_VERSION = VERSION_METADATA["version"]
