import sys
import tempfile
import unittest
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


from app.services.codex_config_service import save_codex_cli_config


CONFIG_TOML = """model_provider = "OpenAI"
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


AUTH_JSON = """{
  "OPENAI_API_KEY": "test-api-key"
}
"""


class SaveCodexCliConfigTests(unittest.TestCase):
    def test_save_codex_cli_config_writes_files_and_syncs_env(self):
        with tempfile.TemporaryDirectory() as tmp:
            base_dir = Path(tmp)
            env_path = base_dir / ".env"
            env_path.write_text(
                "MODEL_PROVIDER=OldProvider\n"
                "OPENAI_BASE_URL=https://old.example\n"
                "OPENAI_API_KEY=old-key\n",
                encoding="utf-8",
            )

            result = save_codex_cli_config(CONFIG_TOML, AUTH_JSON, base_dir=base_dir)

            self.assertTrue((base_dir / "config.toml").exists())
            self.assertTrue((base_dir / "auth.json").exists())
            self.assertIn("MODEL_PROVIDER=OpenAI", env_path.read_text(encoding="utf-8"))
            self.assertIn("OPENAI_BASE_URL=https://api.example.com/v1", env_path.read_text(encoding="utf-8"))
            self.assertIn("OPENAI_WIRE_API=responses", env_path.read_text(encoding="utf-8"))
            self.assertIn("OPENAI_API_KEY=test-api-key", env_path.read_text(encoding="utf-8"))
            self.assertIn("THINKING_MODE_EFFORT=xhigh", env_path.read_text(encoding="utf-8"))
            self.assertIn("POLISH_MODEL=gpt-5.4", env_path.read_text(encoding="utf-8"))
            self.assertEqual(result["saved_files"], ["config.toml", "auth.json"])


if __name__ == "__main__":
    unittest.main()
