"""Exercise our packaged storefront at a fixed preview address with disposable browser data.
No user profile, real credentials, remote submissions, proxied page substitutions or domain redirects.
"""
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
from http.server import ThreadingHTTPServer
from urllib.parse import urlsplit
from zipfile import ZipFile
import threading
import os
from ui_delta import entries

PREVIEW_TARGETS = {
    "ip": "http://192.0.2.10",
    "domain": "https://liyunzp.ltd",
    "www": "https://www.liyunzp.ltd",
}
PUBLIC = PREVIEW_TARGETS[os.environ.get("LY_PREVIEW_TARGET", "domain")]


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class PreviewHTTPServer(ThreadingHTTPServer):
    # The phone and the embedded desktop viewer preload dozens of assets together.
    request_queue_size = 128


@contextmanager
def client_target(release, public=False):
    """Keep existing tests local by default. The only external target is the selected preview host."""
    with ZipFile(release) as archive:
        known = entries(archive)
        if public:
            yield PUBLIC, known
            return
        from client_smoke import Portal
        with PreviewHTTPServer(("127.0.0.1", 0), Portal) as server:
            server.archive = archive
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                yield f"http://127.0.0.1:{server.server_port}", known
            finally:
                server.shutdown()
                thread.join()


class BrowserProbe:
    def __init__(self, site, shots=None):
        target = urlsplit(site)
        if site != PUBLIC and not (target.scheme=="http" and target.hostname=="127.0.0.1" and target.port):
            raise ValueError("Unexpected test target")
        self.site = site
        self.public = site == PUBLIC
        self.shots = shots
        self.issues = []
        self.started = utc()
        self.browser_version = None
        self.requests = Counter()
        self.responses = Counter()
        self.documents = set()
        self.paths = set()
        self.methods = set()
        self.images = set()
        if shots:
            shots.mkdir(parents=True, exist_ok=True)

    def guard(self, route):
        req = route.request
        url = req.url
        if url.startswith(("blob:", "data:")):
            return route.continue_()
        if not url.startswith(self.site + "/") or req.method != "GET":
            self.issues.append(("not a permitted preview read", req.method, urlsplit(url).path[:96]))
            return route.abort()
        self.paths.add(urlsplit(url).path)
        self.requests[req.resource_type] += 1
        self.methods.add(req.method)
        return route.continue_()

    def response(self, response):
        if response.url.startswith(("blob:", "data:")):
            return
        path = urlsplit(response.url).path
        self.responses[str(response.status)] += 1
        if not response.url.startswith(self.site + "/"):
            self.issues.append(("unapproved destination", path[:96]))
        if response.status >= 400:
            self.issues.append((response.status, path[:96]))
        if response.request.resource_type == "document":
            self.documents.add(path)
        if response.request.resource_type == "image" and response.status in (200,304):
            self.images.add(path)

    def new_page(self, browser, width=1440, height=922, phone=False, **extra):
        self.browser_version=browser.version
        page = browser.new_page(
            viewport={"width":width, "height":height}, locale="zh-CN", is_mobile=phone,
            has_touch=phone, service_workers="block", **extra)
        page.set_default_timeout(18000 if self.public else 9500)
        page.set_default_navigation_timeout(36000 if self.public else 13000)
        if not self.public:
            # Simulate the missing crypto API only for the localhost fixture.
            page.add_init_script("Object.defineProperty(Crypto.prototype,'randomUUID',{value:undefined})")
        page.context.route("**/*", self.guard)
        page.on("pageerror", lambda e:self.issues.append(("client", str(e)[:165])))
        page.context.on("response", self.response)
        page.on("requestfailed", lambda req:self.issues.append(("network",urlsplit(req.url).path,req.failure))
                if req.failure and "ABORTED" not in req.failure and req.resource_type not in ("media",) else None)
        return page

    def shot(self, page, name):
        if self.shots:
            page.screenshot(path=self.shots/(name+".png"),animations="disabled")

    def finish(self):
        assert self.methods=={"GET"} and self.documents and not self.issues, self.issues[:6]
        return dict(origin=self.site, browser=self.browser_version, started=self.started, completed=utc(), methods=sorted(self.methods),
                    statuses=dict(self.responses), requests=dict(self.requests),
                    document_paths=sorted(self.documents), unique_ip_paths=len(self.paths),
                    unique_images=len(self.images), errors=self.issues)
