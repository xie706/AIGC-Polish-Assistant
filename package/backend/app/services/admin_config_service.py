from __future__ import annotations

from typing import Dict


STAGE_PREFIXES = ("POLISH", "ENHANCE", "EMOTION", "COMPRESSION")


def normalize_thinking_effort(value: str) -> str:
    normalized = str(value or "").strip().lower()
    if normalized in {"none", "minimal", "low", "medium", "high", "xhigh"}:
        return normalized
    return "xhigh"


def normalize_wire_api(value: str) -> str:
    normalized = str(value or "").strip().lower()
    aliases = {
        "responses": "responses",
        "response": "responses",
        "chat.completions": "chat.completions",
        "chat_completions": "chat.completions",
        "chat-completions": "chat.completions",
        "chat": "chat.completions",
    }
    return aliases.get(normalized, "responses")


def expand_shared_openai_updates(updates: Dict[str, str]) -> Dict[str, str]:
    normalized = dict(updates)

    if "THINKING_MODE_EFFORT" in normalized:
        normalized["THINKING_MODE_EFFORT"] = normalize_thinking_effort(normalized["THINKING_MODE_EFFORT"])

    if "OPENAI_WIRE_API" in normalized:
        normalized["OPENAI_WIRE_API"] = normalize_wire_api(normalized["OPENAI_WIRE_API"])

    shared_key = normalized.get("OPENAI_API_KEY")
    if shared_key is not None:
        for prefix in STAGE_PREFIXES:
            normalized.setdefault(f"{prefix}_API_KEY", shared_key)

    shared_base_url = normalized.get("OPENAI_BASE_URL")
    if shared_base_url is not None:
        for prefix in STAGE_PREFIXES:
            normalized.setdefault(f"{prefix}_BASE_URL", shared_base_url)

    return normalized
