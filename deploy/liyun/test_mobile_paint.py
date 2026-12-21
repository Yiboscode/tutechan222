import unittest
from io import BytesIO

from PIL import Image

from verify_mobile import MERCHANT_APPLY, MEMBER_REQUIRED, check_paint, check_preview_text, definitions


class PreviewRoutesTest(unittest.TestCase):
    prompt = MEMBER_REQUIRED + "\n岗位工作台\n重新加载"

    def test_existing_screens_and_member_application_are_registered(self):
        pages = definitions()
        self.assertGreaterEqual(len(pages.keys() - {MERCHANT_APPLY}), 37)
        self.assertEqual(pages[MERCHANT_APPLY], "商家入驻")
        check_preview_text(MERCHANT_APPLY, self.prompt)

    def test_only_the_member_application_may_show_the_gate(self):
        for path in definitions().keys() - {MERCHANT_APPLY}:
            with self.subTest(path=path), self.assertRaises(AssertionError):
                check_preview_text(path, self.prompt)

    def test_incomplete_or_functional_merchant_screen_fails_offline(self):
        for text in ("正在读取岗位信息", MEMBER_REQUIRED, "我的入驻申请", self.prompt + "新建申请",
                     self.prompt + "提交补件", self.prompt + "加载失败", self.prompt + "当前账号未开通此岗位"):
            with self.subTest(text=text), self.assertRaises(AssertionError):
                check_preview_text(MERCHANT_APPLY, text)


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
