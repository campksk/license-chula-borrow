import unittest

from license_chula_borrow.borrowing import is_borrow_success_url


class BorrowSuccessUrlTests(unittest.TestCase):
    def test_accepts_portal_success_url(self):
        self.assertTrue(
            is_borrow_success_url(
                "https://licenseportal.it.chula.ac.th/Home/Index?code=Success&msg=done"
            )
        )

    def test_rejects_invalid_success_urls(self):
        candidates = (
            "http://licenseportal.it.chula.ac.th/Home/Index?code=Success",
            "https://licenseportal.it.chula.ac.th.attacker.example/Home/Index?code=Success",
            "https://licenseportal.it.chula.ac.th/Home/Index?code=Failure",
            "https://licenseportal.it.chula.ac.th/Other/Index?code=Success",
            "https://licenseportal.it.chula.ac.th:444/Home/Index?code=Success",
        )
        for candidate in candidates:
            with self.subTest(url=candidate):
                self.assertFalse(is_borrow_success_url(candidate))


if __name__ == "__main__":
    unittest.main()
