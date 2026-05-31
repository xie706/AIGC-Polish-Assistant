import os
from typing import Optional

from pydantic_settings import BaseSettings

from app.services.runtime_paths import get_runtime_database_path, get_runtime_env_path, resolve_runtime_dir


def get_exe_dir():
    """Return the runtime directory that owns the active .env and database files."""
    return str(resolve_runtime_dir(anchor=__file__))


def get_env_file_path():
    """Return the active .env path for both source and packaged runs."""
    return str(get_runtime_env_path(anchor=__file__))


def get_default_database_url():
    """Return the default SQLite database URL in the runtime directory."""
    return f"sqlite:///{get_runtime_database_path(anchor=__file__)}"


class Settings(BaseSettings):
    SERVER_HOST: str = "0.0.0.0"
    SERVER_PORT: int = 9800

    DATABASE_URL: str = get_default_database_url()
    REDIS_URL: str = "redis://IP:6379/0"

    MODEL_PROVIDER: str = "OpenAI"
    OPENAI_API_KEY: str = "replace-with-your-api-key"
    OPENAI_BASE_URL: str = "https://api.example.com/v1"
    OPENAI_WIRE_API: str = "responses"
    REVIEW_MODEL: Optional[str] = None
    DISABLE_RESPONSE_STORAGE: bool = True
    NETWORK_ACCESS: str = "enabled"
    WINDOWS_WSL_SETUP_ACKNOWLEDGED: bool = True
    MODEL_CONTEXT_WINDOW: int = 1000000
    MODEL_AUTO_COMPACT_TOKEN_LIMIT: int = 900000

    POLISH_MODEL: str = "gpt-5"
    POLISH_API_KEY: Optional[str] = None
    POLISH_BASE_URL: Optional[str] = None

    ENHANCE_MODEL: str = "gpt-5"
    ENHANCE_API_KEY: Optional[str] = None
    ENHANCE_BASE_URL: Optional[str] = None

    MAX_CONCURRENT_USERS: int = 5
    DEFAULT_USAGE_LIMIT: int = 1
    SEGMENT_SKIP_THRESHOLD: int = 15
    MAX_UPLOAD_FILE_SIZE_MB: int = 0

    HISTORY_COMPRESSION_THRESHOLD: int = 5000
    COMPRESSION_MODEL: str = "gpt-5"
    COMPRESSION_API_KEY: Optional[str] = None
    COMPRESSION_BASE_URL: Optional[str] = None

    EMOTION_MODEL: Optional[str] = None
    EMOTION_API_KEY: Optional[str] = None
    EMOTION_BASE_URL: Optional[str] = None

    USE_STREAMING: bool = False
    API_REQUEST_INTERVAL: int = 6

    THINKING_MODE_ENABLED: bool = True
    THINKING_MODE_EFFORT: str = "xhigh"

    SECRET_KEY: str = "replace-with-a-random-secret"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    ADMIN_USERNAME: str = "admin"
    ADMIN_PASSWORD: str = "replace-with-a-strong-password"

    DISABLE_AUTH: bool = False
    LOCAL_BYPASS_CARD_KEY: str = "LOCAL-ACCESS"

    class Config:
        env_file = get_env_file_path()
        case_sensitive = True


_env_path = get_env_file_path()
if os.path.exists(_env_path):
    from dotenv import load_dotenv

    load_dotenv(_env_path)

settings = Settings()


def reload_settings():
    """Reload .env and update the live settings object in place."""
    global settings

    env_path = get_env_file_path()
    if os.path.exists(env_path):
        with open(env_path, "r", encoding="utf-8") as handle:
            for raw_line in handle:
                line = raw_line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, value = line.split("=", 1)
                    key = key.strip()
                    value = value.strip()
                    os.environ[key] = value

                    if hasattr(settings, key):
                        field_type = type(getattr(settings, key))
                        try:
                            if field_type == int:
                                setattr(settings, key, int(value))
                            elif field_type == bool:
                                setattr(settings, key, value.lower() in ("true", "1", "yes"))
                            else:
                                setattr(settings, key, value)
                        except (ValueError, TypeError):
                            setattr(settings, key, value)

    return settings
