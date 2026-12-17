"""Produce a UI-only update without touching the JAR, services, accounts, data or configs."""
import argparse
from hashlib import sha256
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

BASE = 'liyun-1215/'
WEB = BASE + 'public/'
MANIFEST = BASE + 'SHA256SUMS'


def entries(archive):
    raw = archive.read(MANIFEST).decode('utf8').splitlines()
    table = {}
    for line in raw:
        checksum, name = line.split('  ', 1)
        path = PurePosixPath(name)
        if path.is_absolute() or '..' in path.parts or path.as_posix() != name or '\\' in name:
            raise ValueError(name)
        key = BASE + name
        item = archive.getinfo(key)
        if item.external_attr >> 16 != 0o100644 or key in table or sha256(archive.read(item)).hexdigest() != checksum:
            raise ValueError(name)
        table[key] = checksum
    if set(archive.namelist()) != set(table) | {MANIFEST} or len(archive.namelist()) != len(table)+1:
        raise ValueError("Unexpected archive contents")
    return table


def backend(entries):
    return {name: sig for name, sig in entries.items() if not name.startswith(WEB)}


def delta(base, release, output):
    if output.resolve() in (release.resolve(),base.resolve()):
        raise ValueError("Use a new output path")
    with ZipFile(base) as old, ZipFile(release) as new:
        before, after = entries(old), entries(new)
        if backend(before) != backend(after):
            raise ValueError("Server files changed. Do not deploy this as a UI patch.")
        changes = [name for name in after if before.get(name) != after[name]]
        # Copy assets first so both sets of hashed chunks are usable throughout the update.
        changes.sort(key=lambda name: (name.endswith('/index.html'), name))
        with ZipFile(output, "w") as result:
            for name in [*changes, MANIFEST]:
                data = new.read(name)
                result.writestr(new.getinfo(name), data)
    with ZipFile(output) as archive:
        if archive.testzip() is not None:
            raise ValueError("Corrupt delta")
        print(len(changes), "changed UI assets, unchanged service and configuration")
        print("SHA256",sha256(output.read_bytes()).hexdigest(),"bytes",output.stat().st_size)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    for name in ("base","release","output"):
        cli.add_argument(name,type=Path)
    args=cli.parse_args()
    delta(args.base,args.release,args.output)
