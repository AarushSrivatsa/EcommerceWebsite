"""Focused tests for Commons image eligibility and licence filtering."""
import unittest

from media.cinematic_assets import (
    _candidate_score,
    _downloadable_image,
    _is_reusable_license,
)


class CommonsImageTests(unittest.TestCase):
    def test_approved_licences(self):
        for value in ("CC-BY-SA 4.0", "CC BY-SA 4.0", "CC-BY 4.0",
                      "CC BY 4.0", "CC0 1.0", "Public domain", "PD-old"):
            with self.subTest(value=value):
                self.assertTrue(_is_reusable_license(value))

    def test_rejects_nc_nd_and_missing_licences(self):
        for value in ("CC BY-NC 4.0", "CC-BY-NC-SA 4.0",
                      "CC BY-ND 4.0", "CC-BY-ND 4.0", "", None):
            with self.subTest(value=value):
                self.assertFalse(_is_reusable_license(value))

    def test_svg_original_uses_raster_thumbnail(self):
        item = {
            "mime": "image/svg+xml",
            "url": "https://commons.wikimedia.org/file.svg",
            "thumb": "https://commons.wikimedia.org/thumb/file.svg/1600px-file.svg.png",
        }
        self.assertEqual(_downloadable_image(item), (item["thumb"], ".png"))

    def test_portrait_dimensions_are_allowed(self):
        item = {"title": "portrait", "w": 600, "h": 1200, "_search_rank": 1}
        self.assertGreater(_candidate_score(item, "portrait"), -1000)

    def test_tiny_images_are_rejected(self):
        item = {"title": "tiny", "w": 180, "h": 250}
        self.assertEqual(_candidate_score(item, "tiny"), -1000)

    def test_raster_original_fallback(self):
        item = {"mime": "image/jpeg", "url": "https://commons.wikimedia.org/file.jpg"}
        self.assertEqual(_downloadable_image(item), (item["url"], ".jpg"))

    def test_unsupported_original_without_thumbnail_is_rejected(self):
        item = {"mime": "image/svg+xml", "url": "https://commons.wikimedia.org/file.svg"}
        self.assertIsNone(_downloadable_image(item))


if __name__ == "__main__":
    unittest.main()
