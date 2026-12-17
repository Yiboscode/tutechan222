from capture import Studio,expect,here
import re,sys,traceback
class Flow(Studio):
 def __enter__(self):
  super().__enter__()
  self.group=''
  return self
 def __exit__(self,*args):
  if args[0]:
   self.page.screenshot(path=here/(self.key+'-failure.png'))
   print('FAILED',self.key,' '.join(self.page.locator('body').inner_text().split())[-720:])
  return super().__exit__(*args)
 def v(self,x,parent=None):
  if not isinstance(x,str):return x
  return (parent or self.page).get_by_text(x,exact=True).filter(visible=True).first
 def f(self,x,parent=None):return (parent or self.page).locator(x).filter(visible=True).first
 def c(self,x,parent=None):self.v(x,parent).click(timeout=3600);self.wait(130)
 def wait(self,t=300):self.page.wait_for_timeout(t)
 def put(self,l,x):l.fill(str(x));l.blur();self.wait(100)
 def field(self,title,x):self.put(self.page.locator('.water-field').filter(has_text=title).locator('input:visible').first,x)
 def around(self,x,top=110):
  self.v(x).evaluate('(el,t)=>window.scrollBy(0,el.getBoundingClientRect().top - t)',top);self.wait(130)
 def snap(self,title,k='页面',at=None,delay=260,top=110):
  if at is not None:self.around(at,top)
  self.shot(self.group,title,k,delay=delay)
 def click(self,x,t,k='页面',at=None,delay=330):
  self.c(x);self.snap(t,k,at,delay)
 def confirm(self,title,yes=True):
  a=self.f('uni-modal');expect(a).to_be_visible(timeout=2600);self.snap(title,'弹窗',delay=200)
  self.c(a.locator('.uni-modal__btn_primary' if yes else '.uni-modal__btn_default'));self.wait(135)
 def see(self,x):expect(self.page.locator('body')).to_contain_text(x,timeout=2600)
 def go(self,path,group=None,title=None):
  if group:self.group=group
  p=super().go('/pages/liyun-'+path)
  if title:self.snap(title)
  return p
 def notice(self,t,k='结果'):
  loc=self.f('.water-notice');self.snap(t,k,loc,200,80)
 def pick(self,n=0,ok=True):
  self.page.locator('uni-picker:visible').nth(n).click();self.wait()
  self.snap('选择'+(ok if isinstance(ok,str) else '项目'),'弹窗')
  self.c('完成' if ok else '取消');self.wait(330)
 def top(self):self.page.evaluate('window.scrollTo(0,0)');self.wait(240)
