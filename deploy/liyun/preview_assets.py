"""Keep wide-screen preview controls and IP-only settings out of normal client builds."""
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
MOBILE = Path("public/index.html")
ADMIN = Path("public/mall/index.html")
SCRIPT = re.compile(r'<script type="module" crossorigin src="(/assets/index-[A-Za-z0-9_-]+\.js)"></script>')


def decorate(name, content):
    if name not in (MOBILE, ADMIN):
        return content
    html = content.decode("utf-8")
    if html.count("</head>") != 1 or html.count("</body>") != 1:
        raise ValueError("Unrecognized client entry point")
    html = html.replace("</head>", '<meta name="liyun-sample" content="true">\n  </head>')
    if name == MOBILE:
        [entry] = SCRIPT.findall(html)
        # Keep direct mobile links, nested frames and any deep links with parameters unchanged.
        boot = """<script type="module">
          window.__LIYUN_OFFLINE_PREVIEW__ = true
          const desktopRoutes = ['/', '/pages/liyun-shop/home', '/pages/liyun-work/index', '/pages/liyun-shop/flow/specialties']
          if (self === top && matchMedia('(min-width: 891px) and (pointer: fine)').matches &&
              desktopRoutes.includes(location.pathname) && !location.search && !location.hash) {
            const style = document.createElement('link')
            style.rel = 'stylesheet'
            style.href = '/desktop.css'
            document.head.append(style)
            import('/desktop.js')
          } else {
            import('MOBILE_ENTRY')
          }
        </script>""".replace("MOBILE_ENTRY", entry)
        html = SCRIPT.sub(lambda _: boot, html)
        html = html.replace("</body>", (HERE / "desktop.html").read_text(encoding="utf-8") + "</body>")
    return html.encode("utf-8")
