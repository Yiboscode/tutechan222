import unittest
from io import BytesIO

from PIL import Image

from verify_mobile import check_paint


class MediaTest(unittest.TestCase):
    def test_other_content_cannot_hide_a_blank_product_photo(self):
        # A colored banner, a blank white tile and a placeholder tile in one viewport.
        # The test only depends on the region where the browser painted the product.
        def png(loaded):
            values = (bytes(range(128)) * 160 +
                      (bytes(range(128)) if loaded else bytes([255]) * 128) * 96 +
                      bytes([42]) * 128 * 64)
            with Image.frombytes("L", (128, 320), values) as img, BytesIO() as out:
                img.save(out, "PNG")
                return out.getvalue()

        tile = [{"name":"product", "box":[0,160,128,256]}]
        self.assertEqual(check_paint(png(True), tile), 1)
        with self.assertRaisesRegex(AssertionError, "product"):
            check_paint(png(False), tile)
        with self.assertRaisesRegex(AssertionError, "water"):
            check_paint(png(True), [{"name":"water", "box":[0,256,128,320]}])


if __name__ == "__main__":
    unittest.main()
