import unittest
from types import SimpleNamespace
from unittest.mock import patch

from license_chula_borrow.browser import _headless_mode


class HeadlessModeTests(unittest.TestCase):
    def test_auto_uses_headless_when_display_variable_is_stale(self):
        settings = SimpleNamespace(chrome_headless="auto")
        with patch(
            "license_chula_borrow.browser._linux_display_backend",
            return_value=None,
        ):
            self.assertTrue(_headless_mode(settings, "Linux"))

    def test_auto_uses_visible_mode_when_x11_is_reachable(self):
        settings = SimpleNamespace(chrome_headless="auto")
        with patch(
            "license_chula_borrow.browser._linux_display_backend",
            return_value="x11",
        ):
            self.assertFalse(_headless_mode(settings, "Linux"))

    def test_auto_uses_visible_mode_when_wayland_is_reachable(self):
        settings = SimpleNamespace(chrome_headless="auto")
        with patch(
            "license_chula_borrow.browser._linux_display_backend",
            return_value="wayland",
        ):
            self.assertFalse(_headless_mode(settings, "Linux"))

    def test_yes_forces_headless(self):
        settings = SimpleNamespace(chrome_headless="yes")
        with patch(
            "license_chula_borrow.browser._linux_display_backend",
            side_effect=AssertionError("display detection should not be needed"),
        ):
            self.assertTrue(_headless_mode(settings, "Linux"))

    def test_no_forces_visible(self):
        settings = SimpleNamespace(chrome_headless="no")
        with patch(
            "license_chula_borrow.browser._linux_display_backend",
            side_effect=AssertionError("display detection should not be needed"),
        ):
            self.assertFalse(_headless_mode(settings, "Linux"))

    def test_windows_auto_remains_visible(self):
        settings = SimpleNamespace(chrome_headless="auto")
        self.assertFalse(_headless_mode(settings, "Windows"))


if __name__ == "__main__":
    unittest.main()
