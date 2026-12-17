"""Low-rate GET-only validation of the IP preview's published sample catalog and media."""
import argparse
from collections import Counter
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from urllib.parse import urlencode
from zipfile import ZipFile
from PIL import Image
from check_public import Published, WEB
from ip_harness import PUBLIC, utc


def verify(release):
    report = dict(origin=PUBLIC, started=utc(), methods=["GET"])
    site = Published()
    try:
        assert site.data("/health")["status"] == "ok"
        cities = site.data("/cities")["items"]
        names = {x["id"]:x["name"] for x in cities if x["active"]}
        assert names and all(re.fullmatch(r"city_\w+", k) for k in names)
        counts = {row["name"]:row["count"] for row in site.data("/catalog/categories")["items"]}
        report.update(cities=list(names.values()), categories=counts)
        assert sum(counts.values()) == 100
        def search(**params):
            return site.data("/catalog/products?" + urlencode(dict(page=1, page_size=20) | params))
        rows = []
        for i in range(1,6):
            part = search(page=i)
            assert part["total"] == 100 and part["page"] == i and len(part["items"]) == 20
            rows.extend(part["items"])
        assert len({row["id"] for row in rows}) == 100
        assert Counter(x["category"] for x in rows) == counts
        assert not search(page=6)["items"]
        assert set(x["city_id"] for x in rows) <= names.keys()
        for city in names:
            found = search(city_id=city)
            assert found["total"] == sum(x["city_id"]==city for x in rows)
            assert all(x["city_id"]==city for x in found["items"])
        for category,count in counts.items():
            found = search(category=category)
            assert found["total"] == count and all(x["category"]==category for x in found["items"])
        terms = {"莓茶":10, "毛尖":10, "蜂蜜":10, "没有这个品种":0}
        for term, count in terms.items():
            result = search(q=term)
            assert count == result["total"] == len(result["items"])
            assert all(term in x["name"] for x in result["items"])
        report.update(keywords=terms, empty_page_after_last=True, filters=["city_id","category","q"])
        print("PASS IP routing, health, cities, categories, keyword filters, five catalog pages and empty states")
        pictures = {}
        keys = ["id", "name", "city_id", "category", "status", "kind", "merchant_id", "merchant_name",
                "stock", "price_cents", "images", "description", "sales_count"]
        for i,row in enumerate(rows,1):
            assert re.fullmatch(r"p_[a-zA-Z0-9_-]+",row["id"])
            item = site.data("/catalog/products/"+row["id"])
            assert all(row[k]==item[k] for k in keys), (i, "list/detail mismatch")
            assert item["name"] and item["price_cents"]>0 and item["stock"]>=0 and item["images"]
            assert item["status"] == "approved" and isinstance(item["reviews"],list)
            for ref in item["images"]:
                url=ref["url"]
                assert re.fullmatch(r"/mall-api/media/m_[a-zA-Z0-9_-]+",url)
                if url not in pictures:
                    raw=site.read(url,"image/jpeg")
                    with Image.open(BytesIO(raw)) as pic:
                        pic.load()
                        assert pic.format == "JPEG" and min(pic.size)>0
                        pictures[url] = [len(raw), sha256(raw).hexdigest(), list(pic.size)]
                assert ref["size_bytes"] == pictures[url][0]
            if i%20==0:
                print("Checked",i,"details,",len(pictures),"distinct image paths",flush=True)
        report.update(details=len(rows), compared_fields=keys, detail_mismatches=0,
                      image_references=sum(len(x["images"]) for x in rows),
                      unique_images=len(pictures), unique_image_content=len({x[1] for x in pictures.values()}),
                      distinct_names=len({x["name"] for x in rows}),
                      image_dimensions=sorted({tuple(x[2]) for x in pictures.values()}))
        with ZipFile(release) as ar:
            route = "static/liyun/water-source.mp4"
            blob = ar.read(WEB+route)
            assert blob == site.read("/"+route,"video/mp4")
            site.client.request("GET", "/"+route, headers={"Range":"bytes=1024-3071", "Accept-Encoding":"identity"})
            resp = site.client.getresponse()
            assert resp.status==206 and resp.getheader("Content-Range")==f"bytes 1024-3071/{len(blob)}"
            assert resp.read()==blob[1024:3072]
            import cv2
            with TemporaryDirectory() as temp:
                f=Path(temp)/"source.mp4"
                f.write_bytes(blob)
                cap=cv2.VideoCapture(str(f))
                try:
                    size=int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
                    fps=cap.get(cv2.CAP_PROP_FPS)
                    n=0
                    while cap.grab():
                        ok,frame=cap.retrieve()
                        assert ok and frame.size>0
                        n+=1
                    assert n==size>0 and fps>0
                finally:
                    cap.release()
            report.update(video=dict(status=206,bytes=len(blob),fps=fps,frames=n,seconds=round(n/fps,2),
                                    sha256=sha256(blob).hexdigest(),range_bytes=2048))
        assert site.data("/health")["status"] == "ok"
        report["completed"] = utc()
        print("PASS All products and JPEG photos, full MP4, partial content and each decoded video frame")
        return report
    finally:
        site.client.close()


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    parser = argparse.ArgumentParser()
    parser.add_argument("release", type=Path)
    parser.add_argument("--record", type=Path, required=True)
    args = parser.parse_args()
    result = verify(args.release)
    args.record.parent.mkdir(parents=True,exist_ok=True)
    args.record.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
