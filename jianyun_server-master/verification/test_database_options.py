"""Local fixture tuning is opt-in. Never accept a DSN or an arbitrary MySQL flag."""
import unittest

from localdb import database_options


class LocalOptionsTest(unittest.TestCase):
    def test_cleanup_retries_only_a_transient_windows_lock(self):
        from localdb import isolated_directory
        from unittest.mock import patch
        for code, expected in [(32, 2), (5, 1), (112, 1), (145, 2)]:
            with self.subTest(code=code), patch("localdb.tempfile.TemporaryDirectory") as factory, patch("localdb.time.sleep"):
                issue = OSError("temporary fixture case")
                issue.winerror = code
                tmp = factory.return_value
                tmp.cleanup.side_effect = [issue, None]
                if expected == 1:
                    with self.assertRaises(OSError):
                        with isolated_directory():
                            pass
                else:
                    with isolated_directory() as path:
                        self.assertEqual(path, tmp.name)
                self.assertEqual(tmp.cleanup.call_count, expected)

    def test_cleanup_aborts_after_bounded_retries(self):
        from localdb import isolated_directory
        from unittest.mock import patch
        with patch("localdb.tempfile.TemporaryDirectory") as factory, patch("localdb.time.sleep"):
            error = OSError("locked")
            error.winerror = 32
            factory.return_value.cleanup.side_effect = error
            with self.assertRaises(OSError):
                with isolated_directory():
                    pass
            self.assertEqual(factory.return_value.cleanup.call_count, 7)

    def test_resource_models(self):
        from localdb import resource_plan
        cpus=list(range(18,34))
        self.assertEqual(resource_plan("free", cpus), {})
        self.assertEqual(resource_plan("compact", cpus), {"mysql":[18],"java":[20,22]})
        self.assertEqual(resource_plan("expanded", cpus),
                         {"mysql":[18,20],"java":[22,24,26,28]})
        self.assertEqual(resource_plan("balanced", cpus),
                         {"mysql":[18,20,22,24],"java":[26,28,30,32]})
        with self.assertRaises(ValueError):
            resource_plan("balanced", [0,1,2,3,4,5,6])
        self.assertEqual(resource_plan("compact", [0,1,2,3]), {"mysql":[0],"java":[1,2]})
        with self.assertRaises(ValueError):
            resource_plan("expanded",[0,1,2])
        with self.assertRaises(ValueError):
            resource_plan("unexpected", cpus)

    def test_no_changes_by_default(self):
        self.assertEqual(([], ""), database_options({}))
        self.assertEqual(([], ""), database_options({"SPRING_DATASOURCE_URL": "do-not-use"}))

    def test_profile_has_explicit_bounds_and_no_durability_exceptions(self):
        options, suffix = database_options({
            "LIYUN_VERIFY_BUFFER_MIB": "192",
            "LIYUN_VERIFY_REDO_MIB": "512",
            "LIYUN_VERIFY_LOCAL_SESSION": "1",
        })
        self.assertEqual(["--innodb-buffer-pool-size=192M", "--max-connections=50",
                          "--innodb-redo-log-capacity=512M"], options)
        self.assertEqual("&useLocalSessionState=true", suffix)
        self.assertEqual((["--innodb-buffer-pool-size=384M", "--max-connections=50"], ""),
                         database_options({"LIYUN_VERIFY_BUFFER_MIB": "384"}))

    def test_invalid_options_abort_before_launch(self):
        for k, v in (("BUFFER_MIB", "-1"), ("REDO_MIB", "9999"),
                     ("REDO_MIB", "512 --skip-log-bin"), ("LOCAL_SESSION", "true&other=0")):
            with self.subTest(k=k, v=v):
                with self.assertRaises(ValueError):
                    database_options({"LIYUN_VERIFY_" + k: v})


if __name__ == "__main__":
    unittest.main()
