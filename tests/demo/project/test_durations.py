import unittest

from durations import format_duration


class FormatDuration(unittest.TestCase):
    def test_leaves_out_zero_parts(self):
        self.assertEqual(format_duration(3700), "1h 1m 40s")
        self.assertEqual(format_duration(7200), "2h")

    def test_zero(self):
        self.assertEqual(format_duration(0), "0s")
