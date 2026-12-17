import os,sys,json,time,re
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright,expect
here=Path(__file__).resolve().parent
class Studio:
 def __init__(self,key):
  self.key=key
  self.base=os.getenv('LY_PREVIEW','http://127.0.0.1:18616')
  self.out=here/'captures'/key
  self.out.mkdir(parents=True,exist_ok=True)
  self.items=[]; self.issues=[]
 def __enter__(self):
  self.pw=sync_playwright().start()
  self.b=self.pw.chromium.launch(headless=True)
  self.new()
  return self
 def new(self):
  if hasattr(self,'page'):self.page.context.close()
  p=self.b.new_page(viewport={'width':390,'height':844},device_scale_factor=2,locale='zh-CN',timezone_id='Asia/Shanghai',is_mobile=True,has_touch=True,service_workers='block')
  p.set_default_timeout(5500)
  p.set_default_navigation_timeout(13000)
  p.on('pageerror',lambda e:self.issues.append([p.url,str(e)[:220]]))
  p.on('response',lambda r:self.issues.append([r.url,r.status]) if r.status>=400 else None)
  def guard(route):
   url=route.request.url
   if url.startswith((self.base+'/','blob:','data:')) and route.request.method=='GET':return route.continue_()
   self.issues.append(['blocked',url[:130]])
   return route.abort()
  p.context.route('**/*',guard)
  self.page=p
  return p
 def go(self,path):
  self.page.goto(self.base+'/'+path.lstrip('/'),wait_until='domcontentloaded')
  self.page.locator('uni-page-body:visible').last.wait_for(state='visible')
  self.page.wait_for_timeout(200)
  return self.page
 def shot(self,group,title,kind='页面',delay=300,**kwargs):
  p=self.page
  p.wait_for_timeout(delay)
  i=len(self.items)+1
  pc=self.out/f'{i:03}.png'
  p.screenshot(path=pc,animations='disabled',timeout=12000,**kwargs)
  row=dict(key=self.key,no=i,group=group,title=title,kind=kind,file=pc.name,url=p.url.removeprefix(self.base),text=p.locator('body').inner_text()[:4500])
  self.items.append(row);self.save()
  print(self.key,i,group,title,kind,flush=True)
  return pc
 def save(self):
  (self.out/'manifest.json').write_text(json.dumps(self.items,ensure_ascii=False,indent=1),encoding='utf8')
  (self.out/'issues.json').write_text(json.dumps(self.issues,ensure_ascii=False,indent=1),encoding='utf8')
 def __exit__(self,*args):
  self.save()
  if self.issues:print('Issues',self.issues[:4],flush=True)
  self.b.close()
  self.pw.stop()
