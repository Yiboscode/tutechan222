"""Verify the vendored upstream set. Pass the original ZIP to audit individual method bodies."""

import argparse
import hashlib
import json
import re
import zipfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
SOURCE = BASE.parent / "src/main"
PACKAGE = "java/cn/iocoder/yudao"
LICENSE = SOURCE / "resources/META-INF/LICENSE-ruoyi-vue-pro.txt"
LOCK = BASE / "upstream.json"
COMMIT = "24ea3bfd04c6af6d2dc645104eadfb5e5907609c"
UPSTREAM = "https://github.com/YunaiV/ruoyi-vue-pro"
EXTRACTED = {"CollectionUtils.java": 8, "TradePriceCalculatorHelper.java": 8}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def inventory():
    return {p.relative_to(SOURCE).as_posix(): p for p in sorted((SOURCE / PACKAGE).rglob("*.java"))}


def audit(archive):
    with zipfile.ZipFile(archive) as z:
        assert z.comment.decode("ascii") == COMMIT, "Use the pinned GitHub source archive"
        assert (
            z.read(next(n for n in z.namelist() if n.endswith("/LICENSE") and n.count("/") == 1))
            == LICENSE.read_bytes()
        )
        entries = {}
        for path, source in inventory().items():
            (upstream,) = [n for n in z.namelist() if n.endswith("/src/main/" + path)]
            full = z.read(upstream)
            copy = source.read_bytes()
            row = {"path": upstream.split("/", 1)[1], "source_sha256": digest(full), "local_sha256": digest(copy)}
            if source.name in EXTRACTED:
                methods = re.findall(r"^    (?:public|private) static [\s\S]*?\n    }", copy.decode(), re.MULTILINE)
                assert len(methods) == EXTRACTED[source.name] and all(m.encode() in full for m in methods), path
                row["unchanged_methods"] = [m.split("(", 1)[0].split()[-1] for m in methods]
            else:
                assert full == copy, path
            entries[path] = row
        return {
            "source": UPSTREAM,
            "commit": COMMIT,
            "license_sha256": digest(LICENSE.read_bytes()),
            "files": entries,
        }


def verify(archive=None, write=False):
    if write:
        if not archive:
            raise ValueError("Original ZIP required to write the source manifest")
        LOCK.write_text(json.dumps(audit(archive), indent=2) + "\n", encoding="utf8")
    locked = json.loads(LOCK.read_text(encoding="utf8"))
    assert locked["commit"] == COMMIT and locked["source"] == UPSTREAM
    assert locked["license_sha256"] == digest(LICENSE.read_bytes())
    files = inventory()
    assert len(files) == 18 and files.keys() == locked["files"].keys()
    for path, file in files.items():
        row = locked["files"][path]
        assert digest(file.read_bytes()) == row["local_sha256"], path
        if file.name not in EXTRACTED:
            assert row["source_sha256"] == row["local_sha256"]
        else:
            assert len(row["unchanged_methods"]) == EXTRACTED[file.name]
    if archive:
        assert locked == audit(archive)
    print("PASS Yudao source provenance: 16 full classes, 16 methods in 2 partial classes and MIT license")
    return locked


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path)
    cli.add_argument("--write", action="store_true", help="Write manifest after verifying original source")
    options = cli.parse_args()
    if not __debug__:
        raise RuntimeError("Assertions must be enabled")
    verify(options.archive, options.write)
