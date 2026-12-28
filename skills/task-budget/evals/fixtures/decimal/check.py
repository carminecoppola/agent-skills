from decimal import Decimal
import unittest

from policy import percent
from summary import number


class Percentages(unittest.TestCase):
    def test_round_trip(self):
        for value in ("0", "5.50", "100", "0.00000000000000000000000000012345678901234567890123456789"):
            with self.subTest(value=value):
                original = Decimal(value)
                self.assertEqual(percent(number(original) + "%"), original)

    def test_formats(self):
        self.assertEqual(percent(" 5,5% "), Decimal("5.5"))
        self.assertEqual(percent("5.50"), Decimal("5.50"))
        self.assertEqual(percent(5), 5)
        self.assertEqual(number(Decimal("10.00")), "10")
        self.assertEqual(number(Decimal("0.00100")), "0,001")
        self.assertEqual(number(Decimal("-0.00")), "0")

    def test_invalid(self):
        for value in ("1,2.3", "5%%", "%", "NaN", "101%", "-1,1"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                percent(value)


if __name__ == "__main__":
    unittest.main()
