"""Check file contents after SHA comparison with the published preview."""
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


def check(release, mini, mobile=MOBILE, ui=None, gallery=None):
    out=dict(started=utc())
    with ZipFile(release) as ar:
        public={k.removeprefix("liyun-1215/") for k in ar.namelist() if k.startswith(WEB)}
        assert len(public) == len([k for k in ar.namelist() if k.startswith(WEB)])
        local={}
        for base,prefix in [(mobile/"dist/build/h5","public/"),(ADMIN/"dist","public/mall/")]:
            files={prefix+x.relative_to(base).as_posix():x for x in base.rglob("*") if x.is_file() and x.suffix.lower() not in ('.map','.log')}
            assert not files.keys() & local.keys()
            local.update(files)
            out[prefix]=len(files)
        here=Path(__file__).parent
        local.update({"public/"+n:here/n for n in ["desktop.js","desktop.css"]})
        if ui:
            assert (ui/'ui/index.html').is_file() and (ui/'ui/phone.png').is_file()
            for path in ui.rglob('*'):
                rel=path.relative_to(ui)
                if not path.is_file() or rel.as_posix()=='index.html' or rel.parts[0]=='view': continue
                assert path.resolve().is_relative_to(ui.resolve()) and not any(k.startswith('.') for k in rel.parts)
                name='public/'+rel.as_posix()
                if name in local:
                    assert path.read_bytes()==local[name].read_bytes(),name
                else:
                    assert rel.parts[0]=='assets' or rel.as_posix() in ('ui/index.html','ui/phone.png')
                    local[name]=path
        if gallery:
            from gallery_bundle import entries
            rows=entries((gallery/'index.html').read_bytes())
            for rel in ['index.html',*sorted({r[4] for r in rows})]:
                assert (gallery/rel).resolve().is_relative_to(gallery.resolve())
                local['public/view/'+rel]=gallery/rel
        assert public==local.keys(),(sorted(public-local.keys())[:8],sorted(local.keys()-public)[:8])
        documents=[]
        types=Counter()
        for name,source in sorted(local.items()):
            data=ar.read("liyun-1215/"+name)
            assert decorate(Path(name),source.read_bytes(), source.parent)==data,name
            ext=source.suffix.lower()
            types[ext]+=1
            if ext==".pdf":
                with pymupdf.open(stream=data,filetype="pdf") as pdf:
                    assert not pdf.needs_pass and len(pdf)>0,name
                    for page in pdf:
                        pix=page.get_pixmap(matrix=pymupdf.Matrix(.56,.56),colorspace=pymupdf.csGRAY,alpha=False)
                        assert pix.width>0 and pix.height>0 and min(pix.samples)<235,name
                    documents.append({"path":name.removeprefix("public/"),"pages":len(pdf)})
            elif ext in (".jpg",".jpeg",".png",".webp",".gif"):
                with Image.open(BytesIO(data)) as image:
                    image.load()
                    assert min(image.size)>0,name
            elif ext==".mp4":
                assert data[4:8] == b'ftyp' and b'moov' in data and b'mdat' in data,name
            elif ext==".svg":
                assert ElementTree.fromstring(data).tag.endswith("svg")
            elif ext==".json":
                json.loads(data)
        out.update(files=len(public),types=dict(types),documents=documents,
                   pdf_pages=sum(r['pages'] for r in documents),checked_images=sum(types[k] for k in (".jpg",".jpeg",".png",".webp",".gif")))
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
    cli.add_argument("--ui",type=Path,help="Exact hash mode preview passed to package.py")
    cli.add_argument("--gallery",type=Path,help="Optional view directory included in the release")
    cli.add_argument("--record",type=Path,required=True)
    args=cli.parse_args()
    report=check(args.release,args.mini,args.mobile,args.ui,args.gallery)
    args.record.parent.mkdir(exist_ok=True,parents=True)
    args.record.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
