import sys
import unittest
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


from app.services.runtime_paths import resolve_runtime_dir


class ResolveRuntimeDirTests(unittest.TestCase):
    def test_source_checkout_resolves_package_directory_not_backend_directory(self):
        anchor = Path("demo-project/package/backend/app/config.py")

        runtime_dir = resolve_runtime_dir(anchor=anchor, frozen=False)

        self.assertEqual(
            runtime_dir.as_posix(),
            anchor.resolve().parents[2].as_posix(),
        )


if __name__ == "__main__":
    unittest.main()
