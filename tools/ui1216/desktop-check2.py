import sys
from pathlib import Path
import re,json
from playwright.sync_api import sync_playwright,expect
u=Path(__file__).parent;o=u.parents[1]/'output/preview';o.mkdir(parents=True,exist_ok=True)
host=sys.argv[1] if len(sys.argv)>1 else 'http://127.0.0.1:18618'
local='127.0.0.1' in host
with sync_playwright() as pw:
 b=pw.chromium.launch(headless=True)
 p=b.new_page(viewport={'width':1380,'height':915},locale='zh-CN',timezone_id='Asia/Shanghai',service_workers='block')
 issues=[]
 p.on('pageerror',lambda err:issues.append(str(err)[:94]))
 p.on('response',lambda r:issues.append([r.url, r.status]) if r.status>=400 else None)
 p.set_default_timeout(13000)
 p.goto(host+'/ui/')
 links=p.locator('nav a')
 t=p.frame_locator('iframe').locator('uni-page-body:visible').last
 expect(t).to_contain_text('桶装水',timeout=18000)
 p.wait_for_timeout(1000)
 if not local:p.screenshot(path=o/'公网电脑首页.png')
 assert links.count()==24
 seen=[]
 for i,(name,path) in enumerate(json.loads((u/'menu.json').read_text('utf8'))):
  link=links.nth(i)
  try:
   if i>0:link.click()
   exp=path.split('?')[0]
   if '?go=' in path:exp='work/'+{'rider':'delivery','station':'delivery'}.get(path.split('=')[-1],path.split('=')[-1])
   p.frames[-1].wait_for_url(lambda url:'/pages/liyun-'+exp in url and '?go=' not in url and ('&view='+str(i+1)+'#') in url,timeout=10000)
   p.wait_for_timeout(750)
   expect(t).to_contain_text(re.compile(r'\S[\s\S]{4,}'),timeout=11000)
   text=' '.join(t.inner_text().split())
   markers={'我的水票':'可用水票','水票水卡':'团单套餐','商户入驻':'提交模拟申请','水票发放':'发放电子水票','纸票核销':'查询水票','岗位工作台':'切换身份','骑手配送':'骑手配送','配送路线':'配送路线','调度仓储':'调度仓储','移动审批':'移动审批','发起申请':'发起申请','商家发货':'商家订单','门店履约':'门店履约','渠道业绩':'渠道经营'}
   if name in markers:assert markers[name] in text,(name,text[:65])
   seen.append([name,text[:28]])
   print(name,text[:26],flush=True)
   if i==14 and not local:p.screenshot(path=o/'公网配送路线.png')
  except Exception as e:print('FAIL',name,str(e)[:120]);issues.append([name,str(e)[:132]])
 print('desktop issues',str(issues)[:420],len(seen))
 (u/('desktop-stage.json' if local else 'desktop-live.json')).write_text(json.dumps(dict(links=seen,issues=issues),ensure_ascii=False,indent=2),'utf8')
 b.close()
 assert len(seen)==24 and not issues
