"""Read-only HTTPS smoke tests intended to run on the mall server."""

import argparse
import hashlib
import json
from html.parser import HTMLParser
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen


class Assets(HTMLParser):
    def __init__(self):
        super().__init__()
        self.paths = []

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if name in ("src", "href") and value and value.startswith("/mall/assets/"):
                self.paths.append(value)


def check(origin, expected_vendor, expect_sandbox=False, require_media=False):
    site = urlsplit(origin)

    def read(path, status=200):
        url = urljoin(origin, path)
        if urlsplit(url).netloc != site.netloc:
            raise AssertionError("Smoke tests must stay on the configured mall origin")
        request = Request(url, headers={"Cache-Control": "no-cache"})
        try:
            response = urlopen(request, timeout=12)
        except HTTPError as error:
            response = error
        with response:
            assert response.status == status, (path, response.status, status)
            assert urlsplit(response.url).netloc == site.netloc
            return response.headers, response.read()

    _, page = read("/mall/")
    assets = Assets()
    assets.feed(page.decode())
    assert any(path.endswith(".js") for path in assets.paths)
    assert any(path.endswith(".css") for path in assets.paths)
    for path in assets.paths:
        assert read(path)[1]
    print("Web shell and published JS/CSS: OK", flush=True)

    def data(path):
        return json.loads(read("/mall-api" + path)[1])["data"]

    assert data("/health")["status"] == "ok"
    config = data("/bootstrap")["capabilities"]
    if expect_sandbox:
        assert config["sandbox"] is True and config["payments"] is False
    print("API and expected payment mode: OK", flush=True)

    products = data("/catalog/products")
    urls = [image["url"] for item in products["items"] for image in item.get("images", [])
            if image.get("url")]
    if require_media:
        assert urls, "No public catalog image to test"
    if urls:
        headers, contents = read(urls[0])
        assert contents and headers.get("Content-Type", "").startswith("image/")
        print("Catalog and published media: OK", flush=True)
    else:
        print("Catalog: OK", flush=True)

    assert read("/mall-api/console/dashboard")[1]
    vendor = read("/mall-api/console/dashboard/echarts.min.js")[1]
    assert vendor and (not expected_vendor or hashlib.sha256(vendor).hexdigest() == expected_vendor)
    assert json.loads(read("/mall-api/admin/finance", 401)[1])["error"]["code"] == "UNAUTHENTICATED"
    print("Dashboard bundle and anonymous permission boundary: OK", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--vendor-sha256")
    parser.add_argument("--expect-sandbox", action="store_true")
    parser.add_argument("--require-media", action="store_true")
    args = parser.parse_args()
    check(args.origin, args.vendor_sha256, args.expect_sandbox, args.require_media)
