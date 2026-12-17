from playwright.sync_api import sync_playwright
import json,sys,os
from pathlib import Path
u=Path(__file__).parent
origin=sys.argv[1] if len(sys.argv)>1 else 'http://127.0.0.1:18618'
live='127.0.0.1' not in origin
def main():
 with sync_playwright() as pw:
  b=pw.chromium.launch(headless=True)
  issues=[]
  def fresh(w,h):
   p=b.new_page(viewport={'width':w,'height':h},is_mobile=w<600,has_touch=w<600,timezone_id='Asia/Shanghai',locale='zh-CN',service_workers='block')
   p.set_default_timeout(6500 if not live else 17000)
   p.on('pageerror',lambda e:issues.append(str(e)[:100]))
   p.on('response',lambda r:issues.append([r.url[:120],r.status]) if r.status>=400 else None)
   p.on('console',lambda c:issues.append(c.text[:130]) if c.type=='error' else None)
   def handle(r):
    if r.request.url.startswith((origin+'/','blob:','data:')) and r.request.method=='GET' and '/mall-api' not in r.request.url:return r.continue_()
    issues.append('deny '+r.request.url[:100]);r.abort()
   p.context.route('**/*',handle)
   return p
  p=fresh(1440,930); p.goto(origin+'/ui/',wait_until='domcontentloaded')
  p.wait_for_timeout(1800)
  p.screenshot(path=u/'desk-check.png')
  print('desktop',p.locator('nav a').count(),[fr.url for fr in p.frames],issues)
  p.locator('nav a').nth(1).click()
  p.frame_locator('iframe').locator('uni-page-body:visible').last.wait_for()
  p.wait_for_timeout(560);print('desktop-link',p.frames[-1].locator('body').inner_text()[:21])
  p.close()
  p=fresh(390,844)
  for i,(name,path) in enumerate(json.loads((u/'menu.json').read_text(encoding='utf8'))):
   try:
    p.goto(origin+'/ui/?t='+str(i)+'#/pages/liyun-'+path,wait_until='domcontentloaded')
    p.locator('uni-page-body:visible').last.wait_for()
    if '?go=' in path:p.wait_for_url(lambda a:'?go=' not in a,timeout=4400)
    p.wait_for_timeout(540)
    txt=' '.join(p.locator('uni-page-body:visible').last.inner_text().split())
    print(i,name,p.url.split('#')[-1],txt[:27])
    if any(a in txt for a in ['联调模式','请先连接业务','请先登录工作台']) or len(txt)<6:issues.append((name,txt[:49]))
   except Exception as e:print(str(e)[:112]);issues.append(name)
   if i==0:p.screenshot(path=u/'home-check.png')
   if i==2:
    p.get_by_text('地图选点',exact=True).first.click()
    p.get_by_text('确认送达点',exact=True).first.click()
    p.get_by_text('提交订水订单',exact=True).first.click()
    p.locator('uni-modal:visible .uni-modal__btn_primary').first.click()
    p.wait_for_timeout(500)
    p.locator('uni-modal:visible .uni-modal__btn_primary').first.click()
    p.get_by_text('待门店交接',exact=True).first.wait_for()
    print('PASS sample order')
  print('issues',issues[:14])
  assert not issues
  b.close()
main()