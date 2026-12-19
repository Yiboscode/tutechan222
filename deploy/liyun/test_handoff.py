"""Offline regression checks. No Docker, service, configuration or release is required."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import yaml
from runtime_bundle import compose_for_upgrade
from preview_assets import HEROES
import verify_release


class HandoffTests(unittest.TestCase):
    def test_paired_preview_upgrade_preserves_other_volumes(self):
        raw = Path(__file__).with_name("app.compose.yaml").read_text(encoding="utf8")
        for web in ("ly-web-1219", "ly-web-1220-r8"):
            doc = yaml.safe_load(compose_for_upgrade(raw, "ly-run-1220-r8", web))
            self.assertEqual(doc["services"]["web"]["volumes"], [
                "/www/liyun-1215/ly-run-1220-r8/nginx.conf:/etc/nginx/nginx.conf:ro",
                f"/www/liyun-1215/{web}/public:/srv:ro"])
            self.assertIn("media:/var/lib/liyun", doc["services"]["api"]["volumes"])
            self.assertEqual(doc["volumes"]["media"], {"external": True, "name": "liyun-media-1215"})
        for invalid in ("", "ly-web-1220-r8/extra", "../public", "ly-web-1220-r0"):
            with self.assertRaises(ValueError):
                compose_for_upgrade(raw, "ly-run-1220-r8", invalid)

    def test_runtime_line_endings(self):
        compose = '''services:
  prepare:
    volumes:
      - media:/var/lib/liyun
    command:
      - |
        mkdir -p /var/lib/liyun/media
        echo "Preview media directory ready"
  api:
    volumes:
      - media:/var/lib/liyun
volumes:
  media: {name: liyun-media-1215}
'''
        prepared = [compose_for_upgrade(compose.replace("\n", ending), "ly-run-1219-r7")
                    for ending in ("\n", "\r\n")]
        self.assertEqual(*prepared)
        data = yaml.safe_load(prepared[0])
        services = data["services"]
        self.assertEqual(services["prepare"]["volumes"], ["media:/var/lib/liyun:ro"])
        self.assertIn("test -d /var/lib/liyun/media", services["prepare"]["command"][0])
        self.assertEqual(services["api"]["volumes"], ["media:/var/lib/liyun"])
        self.assertIs(data["volumes"]["media"]["external"], True)

    def test_gallery_prepares_h5_assets_before_browser_launch(self):
        tools = Path(__file__).resolve().parents[2] / "tools/ui1216"
        with TemporaryDirectory() as tmp, patch.object(sys, "path", [str(tools), *sys.path]):
            import check_all
            app = Path(tmp) / "build"
            (app / "assets").mkdir(parents=True)
            (app / "index.html").write_text(
                '<head><script type="module" crossorigin src="/assets/index-abc.js"></script></head><body></body>',
                encoding="utf8")
            deps = ['__vite__mapDeps.viteFileDeps=["assets/test.js"]']
            for module, hero in HEROES.items():
                path = app / hero[1:]
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
                deps.append('import("./' + module + '.test.js"),__vite__mapDeps([0])')
            (app / "assets/index-abc.js").write_text(";".join(deps), encoding="utf8")
            (app / "assets/test.js").touch()

            def check(site):
                html = (site / "index.html").read_text("utf8")
                self.assertIn("__LIYUN_OFFLINE_PREVIEW__", html)
                self.assertIn("/assets/test.js", html)
                self.assertTrue((site / "desktop.css").is_file())
                self.assertTrue((site / "desktop.js").is_file())

            with patch.object(check_all, "APP", app), patch.object(check_all, "check", side_effect=check) as browser:
                check_all.main()
                browser.assert_called_once()

    @staticmethod
    def stage(_, directory):
        (directory / "target/verification-results").mkdir(parents=True)
        return directory, "jar", "archive"

    def produce(self, command, *, cwd, **_):
        group = command[-1]
        for item in verify_release.GROUPS[group]:
            if item.endswith(".json"):
                path = cwd / "target" / item
                data = [{"within_budget": True, "group": group}]
            else:
                path = cwd / "target/verification-results" / (item + ".json")
                data = {"ok": True, "name": item}
            self.assertFalse(path.exists(), "leftover result for " + item)
            path.write_text(json.dumps(data), encoding="utf8")

    def test_group_reports_are_independent(self):
        with TemporaryDirectory() as tmp, patch.object(verify_release, "stage", self.stage), \
                patch.object(subprocess, "run", self.produce):
            record = Path(tmp) / "report"
            groups = ["cities", "combined", "office"]
            verify_release.run(Path("fixture.zip"), record, groups)
            for group in groups:
                for item in verify_release.GROUPS[group]:
                    if item.endswith(".json"):
                        data = json.loads((record / group / item).read_text("utf8"))
                        self.assertEqual(group, data[0]["group"])
            self.assertEqual(groups, json.loads((record / "run.json").read_text("utf8"))["passed"])

    def test_failed_group_keeps_its_measurements(self):
        def fail(command, *, cwd, **_):
            data = [{"within_budget": False, "group": "sample"}]
            (cwd / "target/city-journeys.json").write_text(json.dumps(data), encoding="utf8")
            raise subprocess.CalledProcessError(1, command)

        with TemporaryDirectory() as tmp, patch.object(verify_release, "stage", self.stage), \
                patch.object(subprocess, "run", fail):
            record = Path(tmp) / "report"
            with self.assertRaises(subprocess.CalledProcessError):
                verify_release.run(Path("fixture.zip"), record, ["cities"])
            self.assertTrue((record / "failed-city-journeys.json").is_file())
            result = json.loads((record / "run.json").read_text("utf8"))
            self.assertEqual("cities", result["failed"])
            self.assertEqual([{"group": "sample"}], result["budgets"]["cities"]["missed"])
