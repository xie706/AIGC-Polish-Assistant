import json
from pathlib import Path
from typing import Any, Dict, Optional

from app.services.runtime_paths import resolve_runtime_dir

DEFAULT_CONFIG_TOML = """model_provider = "OpenAI"
model = "gpt-5.4"
review_model = "gpt-5.4"
model_reasoning_effort = "xhigh"
disable_response_storage = true
network_access = "enabled"
windows_wsl_setup_acknowledged = true
model_context_window = 1000000
model_auto_compact_token_limit = 900000

[model_providers.OpenAI]
name = "OpenAI"
base_url = "https://api.example.com/v1"
wire_api = "responses"
requires_openai_auth = true
"""


DEFAULT_AUTH_JSON = """{
  "OPENAI_API_KEY": "replace-with-your-api-key"
}
"""


def get_codex_cli_base_dir(base_dir: Optional[Path] = None) -> Path:
    if base_dir is not None:
        return Path(base_dir)
    return resolve_runtime_dir(anchor=__file__)


def get_codex_cli_paths(base_dir: Optional[Path] = None) -> Dict[str, Path]:
    runtime_dir = get_codex_cli_base_dir(base_dir)
    return {
        "base_dir": runtime_dir,
        "config_toml": runtime_dir / "config.toml",
        "auth_json": runtime_dir / "auth.json",
        "env": runtime_dir / ".env",
    }


def _parse_toml_scalar(raw_value: str) -> Any:
    value = raw_value.strip()
    if not value:
        return ""
    if value.startswith('"') and value.endswith('"'):
        return value[1:-1]
    lower = value.lower()
    if lower == "true":
        return True
    if lower == "false":
        return False
    if value.lstrip("-").isdigit():
        return int(value)
    return value


def parse_codex_config_toml(text: str) -> Dict[str, Any]:
    result: Dict[str, Any] = {}
    current_section = result

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue

        if line.startswith("[") and line.endswith("]"):
            current_section = result
            section_path = line[1:-1].strip()
            for part in section_path.split("."):
                current_section = current_section.setdefault(part, {})
            continue

        if "=" not in line:
            raise ValueError(f"Invalid TOML line: {raw_line}")

        key, raw_value = line.split("=", 1)
        current_section[key.strip()] = _parse_toml_scalar(raw_value)

    return result


def parse_auth_json(text: str) -> Dict[str, Any]:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid auth.json: {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError("auth.json must be a JSON object")

    api_key = data.get("OPENAI_API_KEY")
    if not isinstance(api_key, str) or not api_key.strip():
        raise ValueError("auth.json must include a non-empty OPENAI_API_KEY")

    return data


def build_env_updates(config_data: Dict[str, Any], auth_data: Dict[str, Any]) -> Dict[str, str]:
    provider_name = str(config_data.get("model_provider", "OpenAI")).strip() or "OpenAI"
    model_name = str(config_data.get("model", "gpt-5.4")).strip() or "gpt-5.4"
    review_model = str(config_data.get("review_model", model_name)).strip() or model_name
    reasoning_effort = str(config_data.get("model_reasoning_effort", "xhigh")).strip() or "xhigh"

    providers = config_data.get("model_providers", {})
    openai_provider = providers.get("OpenAI", {}) if isinstance(providers, dict) else {}
    base_url = str(openai_provider.get("base_url", "")).strip()
    wire_api = str(openai_provider.get("wire_api", "responses")).strip() or "responses"
    api_key = str(auth_data.get("OPENAI_API_KEY", "")).strip()

    updates = {
        "MODEL_PROVIDER": provider_name,
        "OPENAI_API_KEY": api_key,
        "OPENAI_BASE_URL": base_url,
        "OPENAI_WIRE_API": wire_api,
        "REVIEW_MODEL": review_model,
        "DISABLE_RESPONSE_STORAGE": str(bool(config_data.get("disable_response_storage", True))).lower(),
        "NETWORK_ACCESS": str(config_data.get("network_access", "enabled")).strip() or "enabled",
        "WINDOWS_WSL_SETUP_ACKNOWLEDGED": str(bool(config_data.get("windows_wsl_setup_acknowledged", True))).lower(),
        "MODEL_CONTEXT_WINDOW": str(int(config_data.get("model_context_window", 1000000))),
        "MODEL_AUTO_COMPACT_TOKEN_LIMIT": str(int(config_data.get("model_auto_compact_token_limit", 900000))),
        "THINKING_MODE_EFFORT": reasoning_effort,
        "POLISH_MODEL": model_name,
        "ENHANCE_MODEL": model_name,
        "EMOTION_MODEL": model_name,
        "COMPRESSION_MODEL": model_name,
        "POLISH_API_KEY": api_key,
        "ENHANCE_API_KEY": api_key,
        "EMOTION_API_KEY": api_key,
        "COMPRESSION_API_KEY": api_key,
        "POLISH_BASE_URL": base_url,
        "ENHANCE_BASE_URL": base_url,
        "EMOTION_BASE_URL": base_url,
        "COMPRESSION_BASE_URL": base_url,
    }
    return updates


def update_env_file(env_path: Path, updates: Dict[str, str]) -> None:
    lines = []
    if env_path.exists():
        lines = env_path.read_text(encoding="utf-8").splitlines(keepends=True)

    updated_keys = set()
    new_lines = []
    for line in lines:
        stripped = line.rstrip("\n")
        if "=" in stripped and not stripped.strip().startswith("#"):
            key = stripped.split("=", 1)[0].strip()
            if key in updates:
                new_lines.append(f"{key}={updates[key]}\n")
                updated_keys.add(key)
            else:
                new_lines.append(line)
        else:
            new_lines.append(line)

    for key, value in updates.items():
        if key not in updated_keys:
            new_lines.append(f"{key}={value}\n")

    env_path.write_text("".join(new_lines), encoding="utf-8")


def load_codex_cli_config(base_dir: Optional[Path] = None) -> Dict[str, Any]:
    paths = get_codex_cli_paths(base_dir)
    config_toml_text = (
        paths["config_toml"].read_text(encoding="utf-8")
        if paths["config_toml"].exists()
        else DEFAULT_CONFIG_TOML
    )
    auth_json_text = (
        paths["auth_json"].read_text(encoding="utf-8")
        if paths["auth_json"].exists()
        else DEFAULT_AUTH_JSON
    )

    return {
        "config_toml": config_toml_text,
        "auth_json": auth_json_text,
        "paths": {
            "config_toml": str(paths["config_toml"]),
            "auth_json": str(paths["auth_json"]),
        },
    }


def save_codex_cli_config(config_toml_text: str, auth_json_text: str, base_dir: Optional[Path] = None) -> Dict[str, Any]:
    config_data = parse_codex_config_toml(config_toml_text)
    auth_data = parse_auth_json(auth_json_text)
    env_updates = build_env_updates(config_data, auth_data)
    paths = get_codex_cli_paths(base_dir)

    paths["config_toml"].write_text(config_toml_text.rstrip() + "\n", encoding="utf-8")
    paths["auth_json"].write_text(auth_json_text.rstrip() + "\n", encoding="utf-8")
    update_env_file(paths["env"], env_updates)

    return {
        "saved_files": ["config.toml", "auth.json"],
        "updated_env_keys": list(env_updates.keys()),
        "paths": {
            "config_toml": str(paths["config_toml"]),
            "auth_json": str(paths["auth_json"]),
            "env": str(paths["env"]),
        },
    }
