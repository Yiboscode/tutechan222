"""Keep wide-screen preview controls and preview-only settings out of normal client builds."""
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
MOBILE = Path("public/index.html")
ADMIN = Path("public/mall/index.html")
SCRIPT = re.compile(r'<script type="module" crossorigin src="(/assets/index-[A-Za-z0-9_-]+\.js)"></script>')


HEROES = {
    "pages-liyun-shop-home": "/static/liyun/figma/member-wave.jpg",
    "pages-liyun-shop-flow-specialties": "/static/liyun/figma/tea-leaves.jpg",
}


def route_assets(root, entry):
    """Read Vite's emitted dependency lists as JSON. Never run code from a bundle."""
    source = (root / entry.lstrip("/")).read_text(encoding="utf-8")
    files = re.search(r'__vite__mapDeps\.viteFileDeps\s*=\s*(\[[^]]+\])', source)
    if not files:
        raise ValueError("Missing Vite dependency table. Check the client build before publishing.")
    table = json.loads(files[1])
    routes = {}
    for module, hero in HEROES.items():
        job = re.search(r'import\("\./' + re.escape(module)
                        + r'[.][\w-]+\.js"\),__vite__mapDeps\((\[[\d, ]+\])\)', source)
        if not job or not (root / hero[1:]).is_file():
            raise ValueError("Missing startup assets for " + module)
        selected = [table[i] for i in json.loads(job[1])]
        if not all(re.fullmatch(r"assets/[a-zA-Z0-9_.-]+\.(js|css)", name) and
                   (root / name).is_file() for name in selected):
            raise ValueError("Invalid startup dependency in " + module)
        # UniApp emits static template images as Vite assets, but leaves dynamic
        # carousel URLs alone. Preload the exact URL used by the rendered page.
        if module == "pages-liyun-shop-home":
            emitted = list((root / "assets").glob("member-wave-*.jpg"))
            if emitted:
                if len(emitted) != 1 or emitted[0].read_bytes() != (root / hero[1:]).read_bytes():
                    raise ValueError("Ambiguous home banner. Build into a clean directory.")
                hero = "/assets/" + emitted[0].name
        routes[module] = [hero] + ["/" + item for item in dict.fromkeys(selected)]
    return routes


def preload(root, entry):
    routes = route_assets(root, entry)
    return """<script>
    (() => {
      const path = location.pathname
      const home = path === '/' || path === '/pages/liyun-shop/home'
      const shop = path === '/pages/liyun-shop/flow/specialties'
      const desktop = self === top && (home || shop || path === '/pages/liyun-work/index') &&
        !location.search && !location.hash && matchMedia('(min-width: 891px) and (pointer: fine)').matches
      window.__LIYUN_DESKTOP_PREVIEW__ = desktop
      const first = desktop ? ['/desktop.js', '/desktop.css'] :
        ['ENTRY', ...(home ? HOME_ASSETS : shop ? SHOP_ASSETS : [])]
      for (const href of first) {
        const link = document.createElement('link')
        link.setAttribute('data-ly-start', '')
        link.href = href
        if (href.endsWith('.js')) {
          link.rel = 'modulepreload'
          link.crossOrigin = ''
        } else {
          link.rel = 'preload'
          link.as = href.endsWith('.css') ? 'style' : 'image'
          if (link.as === 'image') link.fetchPriority = 'high'
        }
        document.head.appendChild(link)
      }
    })()
    </script>""".replace("ENTRY", entry).replace("HOME_ASSETS", json.dumps(
        routes["pages-liyun-shop-home"], separators=(",", ":"))).replace("SHOP_ASSETS", json.dumps(
        routes["pages-liyun-shop-flow-specialties"], separators=(",", ":")))


def decorate(name, content, root=None):
    if name not in (MOBILE, ADMIN):
        return content
    html = content.decode("utf-8")
    if html.count("</head>") != 1 or html.count("</body>") != 1:
        raise ValueError("Unrecognized client entry point")
    html = html.replace("</head>", '<meta name="liyun-sample" content="true">\n  </head>')
    if name == MOBILE:
        html = html.replace("</head>", """<style>
      .ly-record { text-align: center; padding: 10px 0 16px; font: 13px/1.5 "Microsoft YaHei","PingFang SC",sans-serif; }
      .ly-record a, .ly-desk .ly-record a { display: inline-block; color: #265d52; text-decoration: none; padding: 4px 0; }
      .ly-record a:hover, .ly-record a:focus { text-decoration: underline; }
      .reference-home .ly-record { padding-bottom: calc(64px + env(safe-area-inset-bottom)); }
      .ly-desk .ly-record { padding: 10px 0; }
      body .ly-desk { padding-bottom: 0; }
      body .ly-desk main { height: clamp(644px, calc(100dvh - 148px), 890px); }
      @media (min-width:891px) and (max-height:778px) {
        body .ly-desk main { height: clamp(482px, calc(100dvh - 122px), 688px); }
      }
    </style>\n  </head>""")
        [entry] = SCRIPT.findall(html)
        if root is None or html.count("<head>") != 1:
            raise ValueError("A built H5 client is required for route hints")
        # Discover critical modules and the correct hero before blocking stylesheets.
        html = html.replace("<head>", "<head>\n    " + preload(root, entry))
        # Keep direct mobile links, nested frames and any deep links with parameters unchanged.
        boot = """<script type="module">
          window.__LIYUN_OFFLINE_PREVIEW__ = true
          const record = document.querySelector('.ly-record')
          if (self !== top) record.remove()
          if (window.__LIYUN_DESKTOP_PREVIEW__) {
            const style = document.createElement('link')
            style.rel = 'stylesheet'
            style.href = '/desktop.css'
            document.head.append(style)
            document.querySelector('#preview-desktop').content.querySelector('.ly-desk').append(record)
            import('/desktop.js')
          } else {
            if (self === top) {
              const mountRecord = () => {
                const note = document.querySelector('.reference-home .brand-footnote')
                if (note && note.nextElementSibling !== record) note.after(record)
              }
              new MutationObserver(mountRecord).observe(document.getElementById('app'), {childList:true, subtree:true})
              mountRecord()
            }
            import('MOBILE_ENTRY')
          }
        </script>""".replace("MOBILE_ENTRY", entry)
        html = SCRIPT.sub(lambda _: boot, html)
        html = html.replace("</body>", '<div class="ly-record"><a href="https://beian.miit.gov.cn/" target="_blank" rel="noopener noreferrer">湘ICP备2026063227号-1</a></div>\n' + (HERE / "desktop.html").read_text(encoding="utf-8") + "</body>")
    return html.encode("utf-8")
