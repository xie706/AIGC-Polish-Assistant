import sys
import unittest
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


from app.services.admin_config_service import expand_shared_openai_updates


class ExpandSharedOpenAIUpdatesTests(unittest.TestCase):
    def test_shared_openai_key_and_base_url_sync_to_all_stage_env_keys(self):
        updates = expand_shared_openai_updates(
            {
                "OPENAI_API_KEY": "shared-key",
                "OPENAI_BASE_URL": "https://shared.example/v1",
            }
        )

        self.assertEqual(updates["POLISH_API_KEY"], "shared-key")
        self.assertEqual(updates["ENHANCE_API_KEY"], "shared-key")
        self.assertEqual(updates["EMOTION_API_KEY"], "shared-key")
        self.assertEqual(updates["COMPRESSION_API_KEY"], "shared-key")
        self.assertEqual(updates["POLISH_BASE_URL"], "https://shared.example/v1")
        self.assertEqual(updates["ENHANCE_BASE_URL"], "https://shared.example/v1")
        self.assertEqual(updates["EMOTION_BASE_URL"], "https://shared.example/v1")
        self.assertEqual(updates["COMPRESSION_BASE_URL"], "https://shared.example/v1")

    def test_explicit_stage_specific_updates_are_not_overwritten(self):
        updates = expand_shared_openai_updates(
            {
                "OPENAI_API_KEY": "shared-key",
                "POLISH_API_KEY": "polish-key",
            }
        )

        self.assertEqual(updates["POLISH_API_KEY"], "polish-key")
        self.assertEqual(updates["ENHANCE_API_KEY"], "shared-key")


if __name__ == "__main__":
    unittest.main()
