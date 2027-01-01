import unittest

from license_chula_borrow.authentication import (
    is_microsoft_sign_in_page,
    is_portal_page,
)


class AuthenticationUrlTests(unittest.TestCase):
    def test_accepts_exact_microsoft_https_host(self):
        self.assertTrue(
            is_microsoft_sign_in_page(
                "https://login.microsoftonline.com/organizations/oauth2/v2.0/authorize"
            )
        )

    def test_rejects_microsoft_lookalike_hosts(self):
        candidates = (
            "https://login.microsoftonline.com.attacker.example/",
            "https://microsoftonline.com/",
            "https://evil.example/login.microsoftonline.com/",
            "http://login.microsoftonline.com/",
            "https://login.microsoftonline.com:444/",
            "https://user@login.microsoftonline.com/",
        )
        for candidate in candidates:
            with self.subTest(url=candidate):
                self.assertFalse(is_microsoft_sign_in_page(candidate))

    def test_accepts_exact_portal_host(self):
        self.assertTrue(is_portal_page("https://licenseportal.it.chula.ac.th/Home/Borrow"))

    def test_rejects_portal_lookalike(self):
        self.assertFalse(
            is_portal_page("https://licenseportal.it.chula.ac.th.attacker.example/")
        )


if __name__ == "__main__":
    unittest.main()
