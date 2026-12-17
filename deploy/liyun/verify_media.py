"""Check file contents after SHA comparison with the published IP preview."""
import argparse
from collections import Counter
import hashlib
from io import BytesIO
import json
from pathlib import Path
import sys
from xml.etree import ElementTree
from zipfile import ZipFile
from PIL import Image
import pymupdf
from ip_harness import utc
from preview_assets import decorate
from check_public import WEB

ROOT=Path(__file__).resolve().parents[2]
MOBILE=ROOT/"liyun-miniapp"
ADMIN=ROOT/"liyun-admin-web"
sys.path.insert(0,str(ROOT/"jianyun_server-master/verification"))
import packages
import upstream


def check(release, mini, mobile=MOBILE):
    out=dict(started=utc())
    with ZipFile(release) as ar:
        public={k.removeprefix("liyun-1215/") for k in ar.namelist() if k.startswith(WEB)}
        assert len(public)==355
        local={}
        for base,prefix in [(mobile/"dist/build/h5","public/"),(ADMIN/"dist","public/mall/")]:
            files={prefix+x.relative_to(base).as_posix():x for x in base.rglob("*") if x.is_file()}
            assert not files.keys() & local.keys()
            local.update(files)
            out[prefix]=len(files)
        here=Path(__file__).parent
        local.update({"public/"+n:here/n for n in ["desktop.js","desktop.css"]})
        assert public==local.keys()
        documents=[]
        types=Counter()
        for name,source in sorted(local.items()):
            data=ar.read("liyun-1215/"+name)
            assert decorate(Path(name),source.read_bytes())==data,name
            ext=source.suffix.lower()
            types[ext]+=1
            if ext==".pdf":
                with pymupdf.open(stream=data,filetype="pdf") as pdf:
                    assert not pdf.needs_pass and len(pdf)>0,name
                    for page in pdf:
                        pix=page.get_pixmap(matrix=pymupdf.Matrix(.56,.56),colorspace=pymupdf.csGRAY,alpha=False)
                        assert pix.width>0 and pix.height>0 and min(pix.samples)<235,name
                    documents.append({"path":name.removeprefix("public/"),"pages":len(pdf)})
            elif ext in (".jpg",".jpeg",".png"):
                with Image.open(BytesIO(data)) as image:
                    image.load()
                    assert min(image.size)>0,name
            elif ext==".svg":
                assert ElementTree.fromstring(data).tag.endswith("svg")
            elif ext==".json":
                json.loads(data)
        out.update(files=len(public),types=dict(types),documents=documents,
                   pdf_pages=sum(r['pages'] for r in documents),checked_images=sum(types[k] for k in (".jpg",".jpeg",".png")))
        print("PASS",len(public),"matched client files",len(documents),"PDFs",out["pdf_pages"],"pages",out["checked_images"],"raster images")
        jar=ar.read("liyun-1215/service.jar")
        assert jar==(ROOT/"jianyun_server-master/target/mall-backend-1.0.0.jar").read_bytes()
        out["service_sha256"]=hashlib.sha256(jar).hexdigest()
    folder=mobile/"dist/build/mp-weixin"
    with ZipFile(mini) as ar:
        files={"mp-weixin/"+x.relative_to(folder).as_posix():x for x in folder.rglob("*")
               if x.is_file() and x.name!="project.private.config.json"}
        assert files.keys()==set(ar.namelist())
        for key,f in files.items():
            assert ar.read(key)==f.read_bytes(),key
        out["wechat_files"]=len(files)
        out["wechat_sha256"]=hashlib.sha256(mini.read_bytes()).hexdigest()
        print("PASS",len(files),"identical files in mini program archive")
    out["wechat"]=packages.verify(folder,write=False)
    out["upstream_class_files"]=len(upstream.verify()["files"])
    out["completed"]=utc()
    return out


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    cli=argparse.ArgumentParser()
    cli.add_argument("release",type=Path)
    cli.add_argument("mini",type=Path)
    cli.add_argument("--mobile",type=Path,default=MOBILE,
                     help="Directory of the exact mobile build under test")
    cli.add_argument("--record",type=Path,required=True)
    args=cli.parse_args()
    report=check(args.release,args.mini,args.mobile)
    args.record.parent.mkdir(exist_ok=True,parents=True)
    args.record.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
