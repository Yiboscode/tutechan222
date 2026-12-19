"""Build the upload for the dedicated preview from a test JAR and two compiled clients."""
import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED, ZIP_STORED
import yaml
from preview_assets import decorate

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DEST = Path("liyun-1215")
parser=argparse.ArgumentParser()
parser.add_argument("jar",type=Path)
parser.add_argument("output",type=Path)
parser.add_argument("--ui",type=Path,help="Hash-router site from build_preview.py")
parser.add_argument("--gallery",type=Path,help="Optional completed local screenshot gallery (view folder)")
args=parser.parse_args()
if not __debug__:
    raise RuntimeError("Run without -O")
with ZipFile(args.jar) as jar:
    configs={name for name in jar.namelist() if name.startswith("BOOT-INF/classes/application") and not name.endswith(".class")}
    assert configs=={"BOOT-INF/classes/application.yml","BOOT-INF/classes/application-test.yml"},configs
    assert b'default: "test"' in jar.read("BOOT-INF/classes/application.yml")
    assert jar.testzip() is None
    assert not any(name.endswith((".jks",".pfx",".pem",".sql.gz",".p12",".key",".env",".properties.local",".db")) for name in jar.namelist())
    for entry in ["mall-db/003-platform.sql","cn/jianyun/mall/PreviewBootstrap.class","cn/jianyun/mall/platform/PreviewStatus.class"]:
        assert "BOOT-INF/classes/"+entry in jar.namelist()
contents={Path("service.jar"):args.jar,Path("nginx.conf"):HERE/"nginx.conf"}
for path in HERE.glob("*.compose.yaml"):
    config=yaml.safe_load(path.read_text(encoding="utf8"))
    for name,item in config["services"].items():
        assert not item.get("privileged")
        assert all(p.startswith("127.0.0.1:") for p in item.get("ports", []))
        assert not any(target.endswith(":latest") for target in (item["image"],))
    contents[Path(path.name)]=path
for name in ['water-refill-display.jpg','tea-product.jpg','honey-bottle-display.jpg']:
    contents[Path("pictures")/name]=ROOT/"liyun-miniapp/static/liyun"/name
assert len(json.loads((HERE/"monitor/overview.json").read_text(encoding="utf8"))["panels"])>=10
for name in ["prometheus.yml","alerts.yml","data-source.yaml","dashboards.yaml","overview.json"]:
    assert yaml.safe_load((HERE/'monitor'/name).read_text(encoding="utf8"))
    contents[Path("monitor")/name]=HERE/"monitor"/name
for where,path in [
    ("public",ROOT/"liyun-miniapp/dist/build/h5"),
    ("public/mall",ROOT/"liyun-admin-web/dist"),
]:
    assert (path/"index.html").is_file()
    for file in path.rglob("*"):
        if file.is_file() and file.suffix.lower() not in (".map", ".log"):
            relative=file.relative_to(path)
            assert file.resolve().is_relative_to(path.resolve()) and not any(part.startswith(".") for part in relative.parts)
            target=Path(where)/relative
            assert target not in contents, target
            assert file.suffix.lower() in {".mp4",".gif",".jpg",".jpeg",".webp",".mp3",".wav",".svg",".png",".css",".js",".woff",".woff2",".ico",".ttf",".otf",".eot",".html",".pdf",".json",".txt",".webm",".m4a",".avif",".wasm"},relative
            contents[target]=file
for asset in ("desktop.js", "desktop.css"):
    target = Path("public")/asset
    assert target not in contents
    contents[target]=HERE/asset
if args.ui:
    assert (args.ui/"ui/index.html").is_file() and (args.ui/"ui/phone.png").is_file()
    for source in args.ui.rglob("*"):
        rel=source.relative_to(args.ui)
        if not source.is_file() or rel.as_posix()=="index.html" or rel.parts[0]=="view": continue
        assert source.resolve().is_relative_to(args.ui.resolve()) and not any(n.startswith(".") for n in rel.parts)
        target=Path("public")/rel
        if target in contents:
            assert source.read_bytes()==contents[target].read_bytes(), "Inconsistent shared resource: "+str(rel)
        else:
            assert (rel.parts[0]=="assets" and source.suffix in {".js",".css",".woff2",".ttf",".woff",".svg"}) or rel.as_posix() in {"ui/index.html","ui/phone.png"},rel
            contents[target]=source
if args.gallery:
    assert (args.gallery/"index.html").is_file()
    from gallery_bundle import entries as gallery_entries
    rows=gallery_entries((args.gallery/'index.html').read_bytes())
    for source in [args.gallery/'index.html',*(args.gallery/k for k in sorted({r[4] for r in rows}))]:
        assert source.resolve().is_relative_to(args.gallery.resolve())
        contents[Path("public/view")/source.relative_to(args.gallery)]=source
manifest=[]
args.output.parent.mkdir(parents=True,exist_ok=True)
with ZipFile(args.output,"w",compression=ZIP_DEFLATED,compresslevel=6) as archive:
    for name,file in sorted(contents.items()):
        info=ZipInfo.from_file(file,(DEST/name).as_posix())
        info.create_system=3
        info.external_attr=0o100644 << 16
        data = decorate(name, file.read_bytes(), file.parent)
        archive.writestr(info,data,compress_type=ZIP_STORED if name.suffix==".jar" else ZIP_DEFLATED)
        manifest.append(hashlib.sha256(data).hexdigest()+"  "+name.as_posix())
    info=ZipInfo((DEST/"SHA256SUMS").as_posix(),info.date_time)
    info.create_system=3
    info.external_attr=0o100644 << 16
    archive.writestr(info,"\n".join(manifest)+"\n")
with ZipFile(args.output) as archive:
    assert archive.testzip() is None
    assert all(item.external_attr>>16 == 0o100644 for item in archive.infolist())
print(args.output,len(contents)+1,"entries",args.output.stat().st_size,"bytes")
print("SHA256",hashlib.sha256(args.output.read_bytes()).hexdigest())
