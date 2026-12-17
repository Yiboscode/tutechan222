from steps import Flow
with Flow('merchant') as s:
 link='water/workbench?tab=merchant'
 p=s.go(link,'商户入驻','商户入驻与身份切换')
 s.pick(0,'工作台身份')
 s.around('商户入驻申请');s.snap('空白申请与进度','表单')
 s.pick(1,'经营城市');s.pick(2,'服务社区')
 s.c('提交模拟申请');s.notice('缺少商户资料','反馈')
 def submit(name,title='',phone='13800000000',reg='LYMOCK20261216'):
  fields=p.locator(".water-panel").filter(has_text="商户入驻申请").locator(".water-input input")
  for j,value in enumerate([name,"林晓",phone,reg]):s.put(fields.nth(j),value)
  if title:s.snap(title,'表单','商户入驻申请',top=80)
  s.c('提交模拟申请')
 def admin():
  s.go('water/workbench?tab=issue','平台入驻审核');s.c('商户入驻')
 def application(name):return p.locator('.work-item').filter(has=p.get_by_text(name,exact=True)).first
 a,b='云山特产生活馆','云山特产生活馆旗舰店'
 submit(a,phone='12345');s.notice('联系电话格式提示','反馈')
 submit(a,reg='LY12');s.notice('登记号长度提示','反馈')
 submit(a,'填写入驻资料');s.notice('入驻提交成功');s.snap('等待平台审核','结果',application(a))
 s.go(link);submit(a);s.notice('重复申请拦截','反馈')
 admin();s.snap('待审核门店',at='平台入驻审核')
 s.c('驳回申请',application(a));s.snap('填写驳回原因','弹窗')
 s.put(s.f('.water-sheet textarea'),'请补充清晰的执照登记信息。');s.snap('录入审核意见','表单')
 s.c('保存记录');s.notice('申请已驳回')
 s.go(link,'商户入驻');s.snap('查看驳回说明','结果',application(a))
 submit(b,'补充资料重新申请');s.snap('重新提交后的进度','结果',application(b))
 admin();s.c('通过申请',application(b));s.confirm('确认通过入驻');s.notice('平台审批已通过')
 s.go(link,'商户入驻');s.snap('入驻通过与历史记录','结果',application(b))
 s.click('合同、质检与结算 ›','进入商家经营')
