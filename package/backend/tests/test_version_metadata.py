import sys
import tempfile
import unittest
from pathlib import Path


PACKAGE_DIR = Path(__file__).resolve().parents[2]
if str(PACKAGE_DIR) not in sys.path:
    sys.path.insert(0, str(PACKAGE_DIR))


from version_metadata import load_version_metadata


class VersionMetadataTests(unittest.TestCase):
    def test_load_version_metadata_uses_json_file_as_single_source_of_truth(self):
        with tempfile.TemporaryDirectory() as tmp:
            version_file = Path(tmp) / "version.json"
            version_file.write_text(
                (
                    '{\n'
                    '  "version": "9.9.9-local",\n'
                    '  "display_version": "9.9.9",\n'
                    '  "shortcut_name": "AIGC-Polish-Assistant",\n'
                    '  "shortcut_aliases": ["AIGC-Polish-Assistant", "PaperPass AIGC Polish Assistant"],\n'
                    '  "shortcut_description": "启动 AIGC 论文降 AI 与精准改写助手"\n'
                    '}\n'
                ),
                encoding="utf-8",
            )

            metadata = load_version_metadata(version_file=version_file)

            self.assertEqual(metadata["version"], "9.9.9-local")
            self.assertEqual(metadata["display_version"], "9.9.9")
            self.assertIn("PaperPass AIGC Polish Assistant", metadata["shortcut_aliases"])


if __name__ == "__main__":
    unittest.main()
