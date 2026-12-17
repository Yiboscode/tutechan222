import os,sys
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
class TestSite(SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
 def do_GET(self):
  p=urlsplit(self.path).path
  if p.startswith('/pages/') and not Path(self.translate_path(p)).is_file():self.path='/index.html'
  return super().do_GET()
class Service(ThreadingHTTPServer):request_queue_size=128
os.chdir(sys.argv[1])
print('Running test storefront',Path.cwd(),flush=True)
Service(('127.0.0.1',int(sys.argv[2])),TestSite).serve_forever()
