"""Static-only staged deploy beside the current IP site. No backend or credential files in this bundle."""
from pathlib import Path
import argparse
import re
from hashlib import sha256
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
from ui_delta import entries, WEB

HERE=Path(__file__).resolve().parent
DEFAULT_REVISION = "ly-web-1219"


def web_revision(name):
    if name != DEFAULT_REVISION and not re.fullmatch(r"ly-web-[0-9]{4}-r[1-9][0-9]{0,3}", name):
        raise ValueError("Use a versioned ly-web-MMDD-rN folder")
    return name


def make(source,target,revision=DEFAULT_REVISION):
    web_revision(revision)
    if target.exists():
        raise FileExistsError("Keep the previous web archive and choose a new revision")
    with ZipFile(source) as archive:
        manifest=entries(archive)
        files={}
        for name, expected in manifest.items():
            if not name.startswith(WEB): continue
            key=name[len(WEB):]
            item=archive.read(name)
            assert sha256(item).hexdigest()==expected and not key.endswith(('.map','.log','.zip','.conf','.env','.jar'))
            files["public/"+key]=item
        for path in ("public/index.html","public/ui/index.html","public/ui/phone.png","public/mall/index.html","public/static/liyun/water-source.mp4"):
            assert files[path]
        index=files["public/index.html"].decode()
        assert '湘ICP备2026063227号-1' in index and 'https://beian.miit.gov.cn/' in index
        assert '__LIYUN_OFFLINE_PREVIEW__ = true' in index and "liyun-sample" in files['public/mall/index.html'].decode()
        assert not any(b'127.0.0.1:1861' in item for key,item in files.items() if key.endswith('.html'))
        target.parent.mkdir(exist_ok=True,parents=True)
        with ZipFile(target,"w",compression=ZIP_DEFLATED,compresslevel=6) as public:
            def write(name, data):
                info=ZipInfo(revision+'/'+name)
                info.create_system=3
                info.external_attr=0o100644 << 16
                info.compress_type=ZIP_DEFLATED
                public.writestr(info,data)
            for name,data in sorted(files.items()):
                write(name,data)
            write("SHA256SUMS",''.join(sha256(v).hexdigest()+'  '+k+'\n' for k,v in sorted(files.items())))
    with ZipFile(target) as verify:
        assert verify.testzip() is None
        assert all(entry.external_attr >> 16 == 0o100644 for entry in verify.infolist())
    print(target,len(files),"web files",target.stat().st_size,"bytes",sha256(target.read_bytes()).hexdigest())

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("target",type=Path)
    parser.add_argument("--web-revision",type=web_revision,default=DEFAULT_REVISION)
    args=parser.parse_args()
    if not __debug__: raise RuntimeError("Keep assertions enabled")
    make(args.source,args.target,args.web_revision)
