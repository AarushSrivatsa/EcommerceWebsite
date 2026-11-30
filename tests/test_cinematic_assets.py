"""Focused tests for Wikimedia Commons licence filtering."""
import unittest

from media.cinematic_assets import _is_reusable_license


class CommonsLicenseTests(unittest.TestCase):
    def test_accepts_approved_licence_spellings(self):
        for value in (
            "CC-BY-SA 4.0",
            "CC BY-SA 4.0",
            "CC-BY 4.0",
            "CC BY 4.0",
            "CC0 1.0",
            "Public domain",
            "PD-old",
        ):
            with self.subTest(value=value):
                self.assertTrue(_is_reusable_license(value))

    def test_rejects_noncommercial_and_no_derivatives(self):
        for value in (
            "CC BY-NC 4.0",
            "CC-BY-NC-SA 4.0",
            "CC BY-ND 4.0",
            "CC-BY-ND 4.0",
            "",
            None,
        ):
            with self.subTest(value=value):
                self.assertFalse(_is_reusable_license(value))


if __name__ == "__main__":
    unittest.main()
