import tempfile
import unittest
from pathlib import Path

from fan_widget.autostart import AutostartManager


class AutostartTests(unittest.TestCase):
    def test_enable_and_disable_are_reversible(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            executable = root / "LH Fan Controller"
            executable.write_text("launcher", encoding="utf-8")
            manager = AutostartManager(executable, root / "config")

            manager.set_enabled(True)
            content = manager.path.read_text(encoding="utf-8")
            self.assertTrue(manager.is_enabled)
            self.assertIn(f'Exec="{executable}"', content)
            self.assertIn("Name=LH Fan Controller", content)

            manager.set_enabled(False)
            self.assertFalse(manager.is_enabled)

    def test_exec_path_escapes_desktop_entry_metacharacters(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            executable = root / 'fan $controller "test"'
            executable.write_text("launcher", encoding="utf-8")
            manager = AutostartManager(executable, root / "config")
            manager.set_enabled(True)
            content = manager.path.read_text(encoding="utf-8")
            self.assertIn(r"\$controller", content)
            self.assertIn(r'\"test\"', content)


if __name__ == "__main__":
    unittest.main()
