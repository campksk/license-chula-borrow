import unittest
from datetime import date, timedelta

from license_chula_borrow.renewal import calculate_next_renewal_date


class RenewalDateTests(unittest.TestCase):
    def setUp(self):
        self.today = date(2027, 1, 1)

    def test_renews_on_inclusive_expiry_date(self):
        self.assertEqual(
            calculate_next_renewal_date(self.today, 7, 0),
            self.today + timedelta(days=6),
        )

    def test_applies_renew_before_days(self):
        self.assertEqual(
            calculate_next_renewal_date(self.today, 7, 2),
            self.today + timedelta(days=4),
        )

    def test_one_day_license_does_not_loop_on_same_day(self):
        self.assertEqual(
            calculate_next_renewal_date(self.today, 1, 0),
            self.today + timedelta(days=1),
        )

    def test_large_renew_before_value_still_waits_one_day(self):
        self.assertEqual(
            calculate_next_renewal_date(self.today, 7, 10),
            self.today + timedelta(days=1),
        )

    def test_rejects_zero_duration(self):
        with self.assertRaises(ValueError):
            calculate_next_renewal_date(self.today, 0, 0)


if __name__ == "__main__":
    unittest.main()
