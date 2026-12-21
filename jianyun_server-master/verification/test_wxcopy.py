"""A linked AppID may be used only on an isolated simulator copy."""
import json
import tempfile
import unittest
from pathlib import Path

from wxcopy import prepare_copy


class SimulatorCopyTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.release = self.root / "release"
        self.folder = self.root / "target/walk-01234567/mp-weixin"
        self.folder.mkdir(parents=True)
        self.release.mkdir()
        self.origin = "https://127.0.0.1:55555"
        self.test_id = "wx" + "e" * 16
        self.set_meta(self.release, self.test_id, True)
        self.set_meta(self.folder, "touristappid", False)
        self.set_origin(self.origin)
        self.js = self.folder / "app.js"
        self.js.write_text('uni.getStorageSync("liyun:shop-orders");uni.setStorageSync(key,1);'
                           'uni.removeStorageSync(key); const a="https://liyunzp.ltd/mall-api"', encoding="utf8")

    @staticmethod
    def set_meta(directory, appid, check):
        data = {"appid": appid, "setting": {"urlCheck": check}}
        (directory / "project.config.json").write_text(json.dumps(data), encoding="utf8")

    def set_origin(self, origin):
        (self.folder.parent / "mp-media.json").write_text(json.dumps({"origin": origin}), encoding="utf8")

    def test_default_keeps_tourist_and_local_endpoint(self):
        prefix = prepare_copy(self.root, self.release, self.folder, False)
        self.assertEqual(json.loads((self.folder / "project.config.json").read_text())["appid"], "touristappid")
        self.assertEqual(self.js.read_text().count(prefix), 3)
        self.assertIn(self.origin + "/mall-api", self.js.read_text())
        self.assertNotIn("liyunzp.ltd", self.js.read_text())

    def test_payment_keys_get_the_same_test_prefix(self):
        module = self.folder / "pages/liyun-work/payments.js"
        module.parent.mkdir(parents=True)
        module.write_text("uni.setStorageSync(o(n.user_id,n.id),v);uni.removeStorageSync(o(t,n))")
        prefix = prepare_copy(self.root, self.release, self.folder, False)
        self.assertEqual(module.read_text(), f'uni.setStorageSync("{prefix}"+o(n.user_id,n.id),v);'
                                            f'uni.removeStorageSync("{prefix}"+o(t,n))')

    def test_unknown_key_expression_still_stops_the_simulator(self):
        self.js.write_text("uni.setStorageSync(pick(a,b),data)")
        with self.assertRaises(ValueError):
            prepare_copy(self.root, self.release, self.folder, False)

    def test_release_never_changes(self):
        release = self.release / "project.config.json"
        original = release.read_bytes()
        prefix = prepare_copy(self.root, self.release, self.folder, True)
        self.assertEqual(release.read_bytes(), original)
        self.assertTrue(prefix.startswith("qa:walk-"))
        self.assertEqual(json.loads((self.folder / "project.config.json").read_text())["appid"], self.test_id)
        with self.assertRaises(ValueError):
            prepare_copy(self.root, self.release, self.release, True)
        self.assertEqual(release.read_bytes(), original)

    def test_refuse_external_endpoints_unbound_release_and_original_directory(self):
        for origin in ("https://example.org", "https://127.0.0.1:8888/path", "http://127.0.0.1:8080"):
            self.set_origin(origin)
            with self.assertRaises(ValueError):
                prepare_copy(self.root, self.release, self.folder, True)
        self.set_origin(self.origin)
        self.set_meta(self.release, "touristappid", True)
        with self.assertRaises(ValueError):
            prepare_copy(self.root, self.release, self.folder, True)
        self.set_meta(self.release, self.test_id, True)
        self.set_meta(self.folder, self.test_id, True)
        with self.assertRaises(ValueError):
            prepare_copy(self.root, self.release, self.folder, True)
        self.assertNotIn("qa:walk-", self.js.read_text())


if __name__ == "__main__":
    unittest.main()
