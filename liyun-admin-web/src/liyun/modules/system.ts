import type { Action, Context, Field, ModuleGroup, Resource, Row, Values } from '../model.ts'
import { cities, mockDate, pick, staffNames } from '../model.ts'

const field = (key:string,label:string,required=true): Field => ({key,label,required})
const select = (key:string,label:string,options:string[]): Field => ({key,label,type:'select',options,required:true})
const long = (key:string,label:string): Field => ({key,label,type:'textarea',table:false})
const boolean = (key:string,label:string,defaultValue=true): Field => ({key,label,type:'switch',default:defaultValue})
const roleLabels=['总部管理员','城市负责人','财务复核员','业务查阅员']
const departments=['总部','运营部','销售管理部','产品采购部','仓储物流部','财务部','行政人事部','技术部','综合管理部','城市销售团队']
const toggle = (slug:string): Action[] => [
  {label:'启用',from:['停用'],run(row,_,ctx){ctx.update(slug,row.id,{status:'启用'})}},
  {label:'停用',from:['启用'],confirm:'停用后保留原档案及历史记录。',run(row,_,ctx){ctx.update(slug,row.id,{status:'停用'})}}
]

const source = (slug:string,title:string,examples:string[],fields:Field[],seed:(i:number)=>Values,description?:string):Resource => ({
  slug,title,description,statuses:['启用','停用'],fields,seed:i=>({title:pick(examples,i)+' '+i,...seed(i),status:i%11?'启用':'停用'}),actions:toggle(slug)
})

const users: Resource = {
  slug:'system-users',title:'用户与账户',titleLabel:'用户姓名',description:'管理员工、城市负责人、商家票务员和技术运维账户在模拟环境中的授权信息。',statuses:['启用','停用','锁定'],
  fields:[field('username','登录标识'),{key:'assigned',label:'绑定角色',type:'relation',relation:'system-roles',required:true},field('department','部门'),select('city','负责城市',[...cities]),field('phone','联系号码'),field('expires','授权截止日'),long('note','授权依据')],
  seed:i=>({title:pick(staffNames,i)+' '+i,username:'user'+(2026000+i),assigned:'system-roles-'+(1+(i-1)%4),department:pick(departments,i),city:pick(cities,i),phone:'138****'+(1000+i),expires:'2027-06-30',status:i%19?'启用':'锁定'}),
  validate(values,ctx,previous){if(ctx.rows('system-users').some(row=>row.id!==previous?.id&&row.username===values.username))throw new Error('此登录标识已存在')},
  actions:[...toggle('system-users'),{label:'解除锁定',from:['锁定'],run(row,_,ctx){ctx.update('system-users',row.id,{status:'启用'})}}]
}
const roles: Resource = {
  slug:'system-roles',title:'角色与权限',titleLabel:'角色名称',description:'前四个内置角色参与右上角的模拟角色切换。可调整菜单范围、写入权限和导出权限。',
  statuses:['启用','停用'],fields:[field('code','角色代码'),select('scope','数据范围',['全部','本城市','本部门','个人']),boolean('canEdit','允许写入'),boolean('canExport','允许导出'),long('groups','许可菜单分组（用逗号分隔；空值为全部）'),long('fields','字段权限说明')],
  seed:i=>({title:i<=4?roleLabels[i-1]:'业务授权角色 '+i, code:'LYROLE-'+i, scope:i===2?'本城市':'全部',canEdit:i!==4,canExport:![2,4].includes(i),groups:'',fields:i===2?'仅本城市业务范围内展示数据。':'按照岗位职责显示授权字段。',status:'启用'}),
  validate(values,ctx,previous){if(ctx.rows('system-roles').some(row=>row.id!==previous?.id&&row.code===values.code))throw new Error('角色代码已被使用')},
  actions:toggle('system-roles'),hideDelete:true
}
const org: Resource = source('system-departments','组织架构与部门',departments,[field('parent','直属上级部门'),field('lead','负责人'),field('location','地区'),field('costCenter','成本中心'),long('scope','职责范围')],i=>({
  parent:i===1?'董事长':i%7===0?'总经理':'分管副总经理',lead:pick(staffNames,i),location:pick(cities,i),costCenter:'CC-'+(100+i),scope:'在授权范围内处理所属业务和审批。'
}))
const audit: Resource = {
  slug:'system-logs',title:'操作与审计日志',titleLabel:'操作对象',description:'本页合并显示 100 条历史模拟记录和当前浏览器内新产生的操作日志。',fields:[field('resource','功能模块'),field('action','动作'),field('operator','操作人'),field('recordId','业务编号'),field('createdAt','发生时间'),long('detail','操作详情')],
  statuses:['成功','失败'],hideCreate:true,hideDelete:true,hideEdit:true,report:true,
  seed:i=>({title:pick(['合同审核','调整价格','库存复核','导出城市台账','票务核销','账户授权'],i),resource:pick(['商家合同','商品管理','仓储','财务','水票','系统'],i),action:pick(['审批','编辑','复核','导出','发放','启用'],i),operator:pick(staffNames,i),recordId:'AUD-'+i,createdAt:mockDate(i)+'T10:35:00',detail:'模拟业务操作留痕。',status:i%17?'成功':'失败'})
}

const integrations: Resource = {
  slug:'system-interfaces',title:'接口与对接管理',titleLabel:'接口名称',description:'维护 OA、商城、支付、短信、地图和财务软件的对接资料及本地联调记录。',
  statuses:['待联调','已联调','异常','停用'],
  fields:[select('system','来源',['OA','商城','财务软件','微信支付','支付宝支付','配送','站内通知']),select('method','请求方法',['GET','POST','PUT','PATCH']),field('path','接口路径'),field('version','接口版本'),field('owner','负责人'),long('response','最近模拟回包')],
  seed:i=>({title:pick(['订单状态同步','付款回调核对','审批完成通知','配送签收回执','财务凭证传输'],i)+' '+i,system:pick(['OA','商城','财务软件','微信支付','支付宝支付','配送'],i),method:i%2?'POST':'GET',path:'/local-simulation/v1/workflow/'+i,version:'v1.'+i%5,owner:pick(staffNames,i),response:'本地接口摘要，待按业务编号核对。',status:pick(['待联调','已联调','异常','已联调'],i)}),
  actions:[{label:'运行模拟联调',from:['待联调','异常','已联调'],fields:[field('key','幂等业务号')],run(row,values,ctx){
    const key=String(values.key)
    const exists=ctx.rows('system-interface-logs').some(log=>log.interface===row.id&&log.bizKey===key&&log.status==='成功')
    if(exists)throw new Error('该业务号已联调成功，请查看接口日志')
    const response=JSON.stringify({code:0,businessId:key,status:'接受',runtime:'本地模拟'})
    ctx.create('system-interface-logs',{title:row.title,interface:row.id,bizKey:key,response,status:'成功',time:ctx.now})
    ctx.update('system-interfaces',row.id,{response,status:'已联调'})
  }}]
}
const integrationLogs: Resource = {
  slug:'system-interface-logs',title:'接口日志与重试',titleLabel:'接口流水',hideCreate:true,hideEdit:true,hideDelete:true,report:true,statuses:['成功','失败','待重试'],
  fields:[{key:'interface',label:'接口定义',type:'relation',relation:'system-interfaces'},field('bizKey','业务编号'),field('time','执行时间'),long('response','返回摘要')],
  seed:i=>({title:'接口调用 '+i,interface:'system-interfaces-'+i,bizKey:'REQ-'+i,time:mockDate(i)+' 10:00',response:i%9?'code=0，已确认':'目标已超时',status:i%9?'成功':'失败'}),
  actions:[{label:'模拟重试',from:['失败','待重试'],run(row,_,ctx){ctx.update('system-interface-logs',row.id,{status:'成功',response:'本地重试成功，复用相同业务号',time:ctx.now})}}]
}
function saveFile(filename:string,body:string) {
  if (typeof document === 'undefined') return
  const link=document.createElement('a')
  const url=URL.createObjectURL(new Blob([body],{type:'application/json'}))
  link.href=url
  link.download=filename
  link.click()
  setTimeout(()=>URL.revokeObjectURL(url),1000)
}
const backups:Resource = {
  slug:'system-backups',title:'备份与恢复检查',titleLabel:'备份任务',description:'导出当前浏览器的模拟增量数据，并记录恢复检查。',statuses:['待执行','已导出','校验通过','校验失败'],fields:[field('owner','操作人'),select('type','备份范围',['全业务模拟增量','参数与字典','订单和账本']),field('at','最后执行时间',false),long('note','校验说明')],hideDelete:true,
  seed:i=>({title:'本地备份作业 '+i,owner:pick(staffNames,i),type:pick(['全业务模拟增量','参数与字典','订单和账本'],i),at:mockDate(i)+' 23:40',note:'核对备份文件完整性及校验结果。',status:pick(['待执行','已导出','校验通过','校验失败'],i)}),
  actions:[
    {label:'导出模拟备份',fields:[field('purpose','备份用途')],run(row,input,ctx){
      const snapshot=typeof localStorage==='undefined'?null:localStorage.getItem('liyun.admin.workspace.v1')
      const contents=JSON.stringify({kind:'澧沄臻品模拟增量',scope:'全业务模拟增量',backupAt:ctx.now,purpose:input.purpose,state:snapshot?JSON.parse(snapshot):{overrides:{},audit:[]}},null,2)
      ctx.update('system-backups',row.id,{status:'已导出',at:ctx.now,note:input.purpose,exported:contents.length})
      saveFile('澧沄臻品-模拟备份-'+ctx.now.slice(0,10)+'.json',contents)
    }},
    {label:'登记恢复检查',from:['已导出','校验失败'],fields:[select('result','检查结果',['通过','失败']),long('note','检查记录')],run(row,input,ctx){
      ctx.update('system-backups',row.id,{status:input.result==='通过'?'校验通过':'校验失败',note:input.note,at:ctx.now})
    }}
  ]
}

const appVersions:Resource = {
  slug:'system-versions',title:'APP 与小程序版本',titleLabel:'版本名称',statuses:['草稿','测试中','待发布','已发布','已回滚'],
  fields:[select('platform','客户端',['微信小程序','支付宝小程序','Android','iOS']),field('version','版本号'),field('owner','负责人'),field('target','发布范围'),long('change','更新内容'),long('rollback','回滚说明')],
  seed:i=>({title:'客户端版本 '+i,platform:pick(['微信小程序','支付宝小程序','Android','iOS'],i),version:'1.'+Math.floor(i/10)+'.'+i%10,owner:pick(staffNames,i),target:i%2?'张家界市试点':'全部测试账号',change:'核对登录、下单和水票核销。',status:pick(['草稿','测试中','待发布','已发布'],i)}),
  actions:[
    ...[['提交测试','草稿','测试中'],['确认通过','测试中','待发布'],['登记发布','待发布','已发布']].map(([label,from,target]):Action=>({label,from:[from],run(row,_,ctx){ctx.update('system-versions',row.id,{status:target})}})),
    {label:'登记回滚',from:['已发布'],fields:[field('rollback','回滚原因及目标版本')],run(row,input,ctx){ctx.update('system-versions',row.id,{status:'已回滚',rollback:input.rollback})}}
  ]
}
export const system:ModuleGroup[] = [
  {key:'organization',title:'组织与权限',icon:'user',resources:[
    org,users,roles,
    source('system-posts','岗位与职级',['业务员','采购经理','财务会计','技术负责人','城市副总'],[field('department','所属部门'),field('level','职级'),field('role','关联职责'),long('memo','岗位说明')],i=>({department:pick(departments,i),level:'P'+(1+i%8),role:pick(roleLabels,i),memo:'按主管审批和城市数据范围配置。'})),
    source('system-menus','菜单与动作权限',['审批管理','商品运营','财务核对','配送履约','城市合伙'],[field('code','权限代码'),field('route','菜单入口'),field('actions','可用动作'),field('owner','责任部门')],i=>({code:'lyun:work:'+i,route:'/workspace/permission-'+i,actions:pick(['查看、新增','审核、导出','查看、复核'],i),owner:pick(departments,i)}))
  ]},
  {key:'systems',title:'系统与技术',icon:'settings',resources:[
    source('system-dictionaries','数据字典',['合同状态','订单来源','核销方式','岗位等级','支付方式'],[field('code','字典编码'),field('value','键值'),field('meaning','展示文本'),{key:'sort',label:'排序',type:'number',min:0,required:true}],i=>({code:'LY_DICT_'+i,value:'v'+i,meaning:pick(['已核销','微信支付','正常','已审核','支付宝支付'],i),sort:i})),
    source('system-settings','参数与规则版本',['配送时效','签收出账','票务提醒','合伙人分成','文档留存'],[field('name','参数键'),field('value','参数值'),field('version','规则版本'),{key:'effective',label:'生效时间',type:'date'},long('purpose','参数说明')],i=>({name:'lyun.config.'+i,value:pick(['15 分钟','T+1','提前 30 天','15%','3 年'],i),version:'V2026.12.'+i,effective:mockDate(i),purpose:'本地规则版本台账，按业务主管确认后更新。'})),
    audit,integrations,integrationLogs,appVersions,backups,
    source('system-assets','服务器、域名与证书',['商城 Web 节点','小程序接口节点','运营资料存储','业务域名证书'],[select('type','台账类别',['服务器','域名','SSL 证书','应用服务']),field('endpoint','主机或域名'),field('owner','维护人'),{key:'expiry',label:'有效期',type:'date'},long('check','维护记录')],i=>({type:pick(['服务器','域名','SSL 证书','应用服务'],i),endpoint:'asset-'+i+'.liyun.example',owner:pick(staffNames,i),expiry:'2027-0'+(1+i%8)+'-15',check:'核对证书有效期、端口配置及备份状态。'})),
    source('system-alerts','运行监控与告警',['支付超期','签收分账延迟','库存对账差异','备份异常','配送超时'],[field('rule','告警规则'),select('level','级别',['提醒','警告','严重']),field('owner','跟进人'),field('time','发生时间'),long('evidence','处理证据')],i=>({rule:'MON-'+i,level:pick(['提醒','警告','严重'],i),owner:pick(staffNames,i),time:mockDate(i)+' 15:20',evidence:'按业务编号复核状态及重试结果。'}))
  ]}
]

