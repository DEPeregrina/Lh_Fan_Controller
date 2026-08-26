import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fan_widget.profile_selection import (
    ProfileActivator,
    ProfileSelectionError,
    discover_profiles,
)
from fan_widget.profile_tools import SystemFingerprint


class ProfileSelectionTests(unittest.TestCase):
    def setUp(self):
        self.fingerprint = SystemFingerprint(
            vendor="HP", model="HP Laptop 15-da0xxx", version="1", kernel="test"
        )

    def test_current_profile_is_first_and_recommendations_are_deduplicated(self):
        with tempfile.TemporaryDirectory() as directory:
            settings = Path(directory) / "nbfc.json"
            settings.write_text(
                json.dumps({"SelectedConfigId": "/profiles/HP Laptop 15-da0xxx.json"}),
                encoding="utf-8",
            )

            def runner(args, timeout):
                return subprocess.CompletedProcess(
                    args, 0, "HP Laptop 15-da0xxx\nHP Laptop 14-dk0xxx\n", ""
                )

            result = discover_profiles(
                "/usr/bin/nbfc",
                fingerprint=self.fingerprint,
                settings_path=settings,
                runner=runner,
            )

        self.assertEqual(len(result.candidates), 2)
        self.assertTrue(result.candidates[0].is_current)
        self.assertEqual(result.candidates[0].name, "HP Laptop 15-da0xxx")
        self.assertEqual(result.candidates[1].name, "HP Laptop 14-dk0xxx")

    def test_exact_model_gets_high_confidence(self):
        def runner(args, timeout):
            return subprocess.CompletedProcess(args, 0, "HP Laptop 15-da0xxx\n", "")

        result = discover_profiles(
            "/usr/bin/nbfc",
            fingerprint=self.fingerprint,
            settings_path="/missing/settings.json",
            runner=runner,
        )
        self.assertEqual(result.candidates[0].confidence, 95)
        self.assertIn("exacta", result.candidates[0].reason)

    def test_no_recommendation_never_invents_generic_profile(self):
        def runner(args, timeout):
            return subprocess.CompletedProcess(args, 0, "", "")

        result = discover_profiles(
            "/usr/bin/nbfc",
            fingerprint=self.fingerprint,
            settings_path="/missing/settings.json",
            runner=runner,
        )
        self.assertEqual(result.candidates, ())
        self.assertIn("genérico", result.warning)

    @patch("fan_widget.profile_selection.os.geteuid", return_value=0)
    @patch("fan_widget.profile_selection.subprocess.run")
    def test_activator_passes_profile_as_argument_without_shell(self, run, geteuid):
        run.return_value = subprocess.CompletedProcess([], 0, "", "")
        activator = ProfileActivator("/usr/bin/nbfc")
        activator.configure_read_only('Model "with spaces"')
        first = run.call_args_list[0]
        self.assertEqual(
            first.args[0],
            ["/usr/bin/nbfc", "config", "--set", 'Model "with spaces"'],
        )
        self.assertNotIn("shell", first.kwargs)

    @patch("fan_widget.profile_selection.os.geteuid", return_value=0)
    @patch("fan_widget.profile_selection.subprocess.run")
    def test_failed_safe_restart_restores_previous_profile(self, run, geteuid):
        run.side_effect = [
            subprocess.CompletedProcess([], 0, "", ""),
            subprocess.CompletedProcess([], 1, "", "restart failed"),
            subprocess.CompletedProcess([], 0, "", ""),
        ]
        with self.assertRaisesRegex(ProfileSelectionError, "restauró"):
            ProfileActivator("/usr/bin/nbfc").configure_read_only("new", "previous")
        self.assertEqual(
            run.call_args_list[2].args[0],
            ["/usr/bin/nbfc", "config", "--set", "previous"],
        )

    @patch("fan_widget.profile_selection.os.geteuid", return_value=0)
    @patch("fan_widget.profile_selection.subprocess.run")
    def test_failed_first_setup_resets_profile_selection(self, run, geteuid):
        run.side_effect = [
            subprocess.CompletedProcess([], 0, "", ""),
            subprocess.CompletedProcess([], 1, "", "restart failed"),
            subprocess.CompletedProcess([], 0, "", ""),
        ]
        with self.assertRaises(ProfileSelectionError):
            ProfileActivator("/usr/bin/nbfc").configure_read_only("new")
        self.assertEqual(
            run.call_args_list[2].args[0],
            ["/usr/bin/nbfc", "config", "--reset"],
        )

    @patch("fan_widget.profile_selection.os.geteuid", return_value=0)
    @patch("fan_widget.profile_selection.subprocess.run")
    def test_activation_error_is_reported(self, run, geteuid):
        run.return_value = subprocess.CompletedProcess([], 1, "", "permission denied")
        with self.assertRaisesRegex(ProfileSelectionError, "permission denied"):
            ProfileActivator("/usr/bin/nbfc").enable_write_mode()


if __name__ == "__main__":
    unittest.main()
