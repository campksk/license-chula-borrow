import unittest

from license_chula_borrow.config import ConfigurationError, parse_software_items


class SoftwareItemConfigTests(unittest.TestCase):
    def test_parses_explicit_and_default_durations(self):
        self.assertEqual(
            parse_software_items("101:7, 102:14, 103", 30),
            (("101", 7), ("102", 14), ("103", 30)),
        )

    def test_requires_duration_for_bare_id(self):
        with self.assertRaises(ConfigurationError):
            parse_software_items("101", None)

    def test_rejects_zero_or_invalid_duration(self):
        for value in ("101:0", "101:abc", "101:7:8"):
            with self.subTest(value=value):
                with self.assertRaises(ConfigurationError):
                    parse_software_items(value, 7)

    def test_rejects_duplicate_ids(self):
        with self.assertRaises(ConfigurationError):
            parse_software_items("101:7,101:14", 7)


if __name__ == "__main__":
    unittest.main()
