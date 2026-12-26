"""Static phone demo for a single local network. Never proxy a database, API or login."""
import argparse
import ipaddress
import mimetypes
import re
import socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit


def wifi_address():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        # Ask the OS for the default outbound interface. No datagram is sent.
        sock.connect(("192.0.2.1", 80))
        return sock.getsockname()[0]


class Demo(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.headers.get("Host") != self.server.authority or not ipaddress.ip_address(self.client_address[0]).is_private:
            return self.send_error(403)
        path = unquote(urlsplit(self.path).path)
        if path in ("/", "/index.html") or re.fullmatch(r"/pages/[a-zA-Z0-9_/-]+", path):
            content = self.server.index
            mime = "text/html; charset=utf-8"
        else:
            if not path.startswith(("/assets/", "/static/", "/pages/", "/uni_modules/")) or any(x in path for x in ("\\", ":", "\0", "..")):
                return self.send_error(404)
            file = (self.server.root / path[1:]).resolve()
            if not file.is_relative_to(self.server.root) or not file.is_file() or file.suffix.lower() in (".map", ".html"):
                return self.send_error(404)
            content = file.read_bytes()
            mime = {".js": "application/javascript", ".css": "text/css"}.get(file.suffix, mimetypes.guess_type(file)[0])
        total = len(content)
        start, end = 0, total - 1
        byte_range = self.headers.get("Range")
        if byte_range:
            match = re.fullmatch(r"bytes=(\d*)-(\d*)", byte_range)
            if not match or not any(match.groups()):
                return self.send_error(416)
            if match[1]:
                start = int(match[1])
                if match[2]:
                    end = min(int(match[2]), end)
            else:
                start = max(0, total - int(match[2]))
            if start > end:
                return self.send_error(416)
        self.send_response(206 if byte_range else 200)
        if byte_range:
            self.send_header("Content-Range", f"bytes {start}-{end}/{total}")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Type", mime or "application/octet-stream")
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Cache-Control", "no-store" if mime and mime.startswith("text/html") else "private, max-age=300")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "frame-ancestors 'none'; connect-src 'self' blob:; form-action 'none'; base-uri 'none'")
        self.end_headers()
        if self.command == "GET":
            try:
                self.wfile.write(content[start:end + 1])
            except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
                # A mobile browser can close a media range request as the user scrolls.
                pass

    do_HEAD = do_GET


if __name__ == "__main__":
    import qrcode
    cli = argparse.ArgumentParser()
    cli.add_argument("--address", default=None)
    cli.add_argument("--port", type=int, default=8188)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    addr = ipaddress.IPv4Address(args.address or wifi_address())
    if not any(addr in ipaddress.ip_network(x) for x in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8")):
        raise SystemExit("请连接本地 Wi-Fi 再启动")
    out = args.out.resolve()
    root = out / "h5"
    index = (root / "index.html").read_text(encoding="utf-8")
    flag = '<script>window.__LIYUN_OFFLINE_PREVIEW__=true</script>'
    with ThreadingHTTPServer((str(addr), args.port), Demo) as httpd:
        httpd.root = root.resolve()
        httpd.index = index.replace("<head>", "<head>" + flag).encode("utf-8")
        httpd.authority = f"{addr}:{httpd.server_port}"
        url = "http://" + httpd.authority + "/pages/liyun-shop/home"
        qrcode.make(url).save(out / "手机体验.png")
        (out / "手机体验.url").write_text("[InternetShortcut]\nURL=" + url + "\n", encoding="ascii")
        print(f"同一 Wi-Fi 浏览器访问 {url} 。仅使用示例数据，不支持收款、真实寄件或正式兑水。", flush=True)
        httpd.timeout = 1
        stop = out / ".stop"
        stop.unlink(missing_ok=True)
        try:
            while not stop.exists():
                httpd.handle_request()
        except KeyboardInterrupt:
            pass
        finally:
            stop.unlink(missing_ok=True)
