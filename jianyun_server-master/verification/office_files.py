"""Authenticated file area exercised with synthetic files on the isolated MySQL instance."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import http.client
import json
from pathlib import Path
import secrets

from application import ROOT


def put(api, user, name, blob, expected=200):
    boundary = secrets.token_hex(12)
    body = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\n'
            'Content-Type: application/octet-stream\r\n\r\n').encode()+blob+f'\r\n--{boundary}--\r\n'.encode()
    conn=http.client.HTTPConnection("127.0.0.1",api.port,timeout=30)
    try:
        conn.request("POST","/mall-api/work/files",body,{"Authorization":"Bearer "+api.tokens[user],
                    "Content-Type":"multipart/form-data; boundary="+boundary})
        reply=conn.getresponse()
        info=json.loads(reply.read())
        assert reply.status==expected, (reply.status,info.get("error"),expected)
        return info.get("data")
    finally:
        conn.close()


def download(api,user,fid,expected,segment=False):
    headers={"Authorization":"Bearer "+api.tokens[user]} if user else {}
    if segment: headers["Range"]="bytes=5-14"
    conn=http.client.HTTPConnection("127.0.0.1",api.port,timeout=25)
    try:
        conn.request("GET","/mall-api/work/files/"+fid,headers=headers)
        reply=conn.getresponse()
        content=reply.read()
        assert reply.status==expected, (reply.status,expected)
        if expected in (200,206):
            assert "private" in reply.getheader("Cache-Control") and "no-store" in reply.getheader("Cache-Control")
            assert reply.getheader("Content-Disposition").startswith("attachment;")
            assert reply.getheader("X-Content-Type-Options")=="nosniff"
        return content
    finally:
        conn.close()


def verify(api):
    assert api.origin==f"http://127.0.0.1:{api.port}" and api.scalar("SELECT DATABASE()")=="mall_test"
    private=Path(api.env["MALL_MEDIA_ROOT"])/"office-files"
    assert private.resolve().is_relative_to(api.base.resolve())
    api.call("/work/files",expected=401)
    api.call("/work/files","demo_user",expected=403)
    put(api,"demo_user","no.txt",b"not an employee",403)
    put(api,"employee","wrong.jpg",b"invalid picture",400)
    put(api,"employee","sample.exe",b"plain text",400)
    put(api,"employee","over.txt",b"z"*(12*1024*1024+1),413)
    media=ROOT.parent/"liyun-miniapp/static/liyun"
    items=[("video.mp4",(media/"water-source.mp4").read_bytes()),
           ("bottle.jpg",(media/"water-refill-display.jpg").read_bytes()),
           ("file.pdf",next((ROOT.parent/"liyun-admin-web/public/media/files").glob("*.pdf")).read_bytes()),
           ("中文文件.txt","这是一份测试材料。".encode())]
    ids=[]
    for name,blob in items:
        receipt=put(api,"employee",name,blob)
        assert receipt["name"]==name and receipt["sha256"]==hashlib.sha256(blob).hexdigest()
        assert receipt["bytes"]==len(blob) and "path" not in receipt
        fid=receipt["id"]
        ids.append(fid)
        assert download(api,"employee",fid,200)==blob
        assert download(api,"employee",fid,206,segment=True)==blob[5:15]
        for user,status in [(None,401),("manager",404),("demo_admin",404)]:
            assert download(api,user,fid,status)!=blob
        api.call("/work/files/"+fid+"/remove","manager",{},expected=404)
    api.passed("Office files: own downloads, byte ranges, original digest, name and size, other users cannot read or delete")
    with ThreadPoolExecutor(12) as pool:
        uploads=list(pool.map(lambda i:put(api,"employee","same"+str(i)+".txt",b"same contents"),range(12)))
    assert len({row["id"] for row in uploads})==1
    ids.append(uploads[0]["id"])
    overview=api.call("/work/files","employee")
    assert len(overview["items"])==len(ids)==len(list(private.iterdir()))
    assert overview["used"]==sum(len(data) for _,data in items)+len(b"same contents")
    assert not api.call("/work/files","manager")["items"]
    for fid in ids:
        api.call("/work/files/"+fid+"/remove","employee",{})
        download(api,"employee",fid,404)
    assert not list(private.iterdir())
    assert api.call("/work/files","employee")["used"]==0
    api.passed("12 simultaneous uploads of the same file stored a single copy and cleanup restored quota")


def screen(browser,api):
    from mobile import desktop,hit,visible,capture
    from playwright.sync_api import expect
    sample={"name":"联调说明.txt","mimeType":"text/plain","buffer":"跨设备测试资料".encode()}
    with desktop(browser,api,"employee") as page:
        hit(page,"我的文件")
        visible(page,"暂无文件，上传后可跨设备下载")
        picker=page.get_by_test_id("private-files-upload")
        picker.set_input_files(sample)
        visible(page,sample["name"])
        picker.set_input_files(sample)
        visible(page,"已保存 0 个文件，跳过 1 个重复文件")
        expect(page.locator(".my-files .el-table__row")).to_have_count(1)
        capture(page,"67-private-files")
    with desktop(browser,api,"manager") as page:
        hit(page,"我的文件")
        visible(page,"暂无文件，上传后可跨设备下载")
    with desktop(browser,api,"employee") as page:
        hit(page,"我的文件")
        visible(page,sample["name"])
        with page.expect_download() as pending:
            page.locator(".my-files a").first.click()
        result=pending.value
        assert result.path().read_bytes()==sample["buffer"]
        hit(page,"删除")
        hit(page,"取消")
        visible(page,sample["name"])
        hit(page,"删除")
        hit(page,"确认删除")
        visible(page,"暂无文件，上传后可跨设备下载")
    api.passed("Admin web can reopen owner files in a new browser, filter duplicates, download, cancel and confirm removal")


if __name__=="__main__":
    import os
    from application import application
    from mobile import ASSETS
    from playwright.sync_api import sync_playwright
    with application(static_dir=ASSETS) as api:
        verify(api)
        with sync_playwright() as pw:
            browser=pw.chromium.launch(channel=os.getenv("MALL_BROWSER_CHANNEL","chrome"),headless=True)
            try: screen(browser,api)
            finally: browser.close()
