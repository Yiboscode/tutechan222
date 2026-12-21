"""Limit WeChat simulator traffic and storage to a disposable local project."""
import json
import re
from pathlib import Path


def _read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def prepare_copy(root: Path, release: Path, folder: Path, use_project_id: bool) -> str:
    """Only called after the build has passed the offline package checks."""
    target = (root / "target").resolve(strict=True)
    origin_file = folder.parent / "mp-media.json"
    config = folder / "project.config.json"
    temp_name = folder.parent.name
    if (not re.fullmatch(r"(?:liyun-wx|walk)-[a-z0-9_]{8}", temp_name)
            or folder.resolve(strict=True) != target / temp_name / "mp-weixin"
            or folder.resolve() == release.resolve()
            or any(p.is_symlink() or p.resolve() != folder.resolve() / p.relative_to(folder)
                   for p in folder.rglob("*"))):
        raise ValueError("Expected a fresh local WeChat test copy")
    origin = _read_json(origin_file)["origin"]
    meta = _read_json(config)
    if (not re.fullmatch(r"https://127\.0\.0\.1:[0-9]{4,5}", origin)
            or not 1024 < int(origin.rsplit(":", 1)[1]) < 65536
            or meta.get("appid") != "touristappid"
            or meta.get("setting", {}).get("urlCheck") is not False):
        raise ValueError("Expected a loopback-only test package")
    if use_project_id:
        bound = _read_json(release / "project.config.json")
        if (not re.fullmatch(r"wx[0-9a-f]{16}", bound.get("appid", ""))
                or bound.get("setting", {}).get("urlCheck") is not True):
            raise ValueError("Need a verified, locally configured Mini Program build")
        meta["appid"] = bound["appid"]
    # Prefix calls instead of individual literal keys, so computed session names also stay isolated.
    prefix = "qa:" + temp_name + ":"
    pattern = re.compile(r'(\.(?:get|set|remove)StorageSync\()(?=[a-zA-Z0-9_$.:"-]+[,)])')
    # The compiled payment helper derives a key from two identifiers (buyer and order).
    payment_key = re.compile(
        r'(\.(?:set|remove)StorageSync\()(?=[\w$]+\([\w$.]+,[\w$.]+\)[,)])'
    )
    count = 0
    for js in folder.rglob("*.js"):
        source = js.read_text(encoding="utf8")
        text = source.replace("https://liyunzp.ltd/mall-api", origin + "/mall-api")
        text, edited = pattern.subn(lambda m: m[1] + json.dumps(prefix) + "+", text)
        if js.relative_to(folder).as_posix() == "pages/liyun-work/payments.js":
            text, computed = payment_key.subn(lambda m: m[1] + json.dumps(prefix) + "+", text)
            edited += computed
        if edited != len(re.findall(r'\.(?:get|set|remove)StorageSync\(', source)) or ".clearStorageSync(" in source:
            raise ValueError("Review new storage operations before running in the IDE")
        count += edited
        if text != source:
            js.write_text(text, encoding="utf8")
    if not count:
        raise ValueError("Local test copy contained no storage calls")
    config.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf8")
    return prefix
