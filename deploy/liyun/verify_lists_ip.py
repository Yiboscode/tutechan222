"""Test cold IP list navigation, local CSV downloads, selection and search in a clean browser."""
import argparse
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from playwright.sync_api import sync_playwright,expect
from ip_harness import PUBLIC,BrowserProbe
from verify_pages import registry


def verify():
    probe=BrowserProbe(PUBLIC)
    pages=registry()
    sections=set()
    result={}
    with sync_playwright() as pw, TemporaryDirectory() as tmp:
        br=pw.chromium.launch(headless=True)
        page=probe.new_page(br,1536,886,reduced_motion="reduce")
        expect.set_options(timeout=12000)
        rows=page.locator(".el-table__body .el-table__row")
        count=page.locator(".list-label span")
        search=page.get_by_placeholder("名称、业务单号或其他字段")
        def click(label):
            page.get_by_role("button",name=label,exact=True).click()
        def export(label):
            with page.expect_download() as download:
                click(label)
            path=Path(tmp)/"rows.csv"
            download.value.save_as(path)
            with path.open(encoding="utf-8-sig",newline="") as f:
                data=list(csv.reader(f))
            download.value.delete()
            assert data[0][0]=="编号" and data[0][-1]=="状态"
            assert all(len(line)==len(data[0]) for line in data)
            assert all(line[0] and line[1] and line[-1] for line in data[1:])
            return data[1:]
        try:
            page.goto(PUBLIC+"/mall/",wait_until="networkidle")
            for i,item in enumerate(pages):
                slug=item["slug"]
                first=item["section"] not in sections
                route=PUBLIC+"/mall/#/workspace/"+slug
                page.goto(route,wait_until="commit")
                if first:
                    page.reload(wait_until="domcontentloaded")
                expect(page.locator("h1")).to_have_text(item["title"])
                expect(count).to_have_text("100 条记录")
                expect(rows).to_have_count(10)
                exported=export("导出")
                ids=[x[0] for x in exported]
                assert len(set(ids))==len(ids)==100,slug
                assert ids[:10]==rows.locator(".record-id").all_inner_texts(),slug
                if first:
                    rows.first.locator(".el-checkbox").click()
                    assert export("导出选中")==exported[:1]
                    rows.first.locator(".el-checkbox").click()
                    sections.add(item["section"])
                search.fill(ids[-1])
                click("搜索")
                expect(rows.locator(".record-id").filter(has_text=ids[-1]).first).to_have_text(ids[-1])
                search.fill("不存在的模拟商品与单号-20261215")
                click("搜索")
                expect(count).to_have_text("0 条记录")
                expect(rows).to_have_count(0)
                click("重置")
                expect(count).to_have_text("100 条记录")
                expect(rows.first.locator(".record-id")).to_have_text(ids[0])
                assert not probe.issues,probe.issues[:3]
                result[slug]={"rows":len(ids),"fields":len(exported[0]),"selected_export":first,
                              "match_last":True,"no_match":True,"reset":True}
                if i%16==0:
                    print("PASS",i+1,item["title"],"export, lookup, empty and reset",flush=True)
        finally:
            br.close()
    print("PASS",len(result),"full CSV tables,",len(sections),"selected-record exports")
    return dict(network=probe.finish(),full_exports=len(result),selected_exports=len(sections),
                rows=sum(v["rows"] for v in result.values()),pages=result)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    cli=argparse.ArgumentParser()
    cli.add_argument("--record",type=Path,required=True)
    args=cli.parse_args()
    result=verify()
    args.record.parent.mkdir(exist_ok=True,parents=True)
    args.record.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
