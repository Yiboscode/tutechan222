const api=require('../../utils/api'),v=require('../../utils/view'),scene=require('../../utils/scene');
const privacy=require('../../utils/privacy'),platform=require('../../utils/platform');
Page({data:{register:false,username:'',password:'',name:'',phone:'',referral_code:'',referralLocked:false,error:'',busy:false,loggedIn:false,mustChange:false,oldPassword:'',newPassword:'',notice:'',agreement:false,linkWechatOptIn:false,isApp:false,wechatAvailable:false,wxTicket:'',phoneCode:''},
 goBack(){wx.navigateBack({fail:()=>wx.switchTab({url:'/pages/home/index'})});},
 // A scanned referral code (or a shared invitation) opens registration with the code filled in and locked.
 onLoad(query){const caps=getApp().globalData.capabilities||{};this.setData({isApp:platform.isApp(),wechatAvailable:!platform.isApp()&&caps.wechat_login!==false});const app=getApp(),hit=scene.parse(query);const code=(hit&&hit.type==='referral'?hit.code:'')||query.referral_code||app.globalData.referralCode||'';this.setData({referral_code:code,referralLocked:!!code,register:!!code,mustChange:!!(api.token()&&app.globalData.user?.must_change_password)});if(code&&app.globalData.user&&api.token()&&!this.data.mustChange)this.setData({notice:'您已登录。如需加入营销体系成为该推荐人的团队成员，请前往“推广与收益”。'});},
 field(e){this.setData({[e.currentTarget.dataset.key]:e.detail.value});},agreement(e){this.setData({agreement:e.detail.value.includes('agreed')});},linkOptIn(e){this.setData({linkWechatOptIn:e.detail.value.includes('link')});},openService(){wx.navigateTo({url:'/pages/service/index?tab=service'});},openPrivacy(){wx.navigateTo({url:'/pages/service/index?tab=privacy'});},toggle(){this.setData({register:!this.data.register,error:""});},
 async submit(){this.setData({busy:true,error:'',notice:''});try{const d=this.data,app=getApp();if(!d.agreement){this.setData({busy:false,error:'请先阅读并勾选同意《用户服务协议》与《隐私保护指引》'});return;}
  let bound=null;
  if(d.register){const salesCode=app.pendingSalesCode();const reg=await api.post('/auth/register',{username:d.username,password:d.password,name:d.name,phone:d.phone,referral_code:d.referral_code||undefined,sales_code:salesCode||undefined});if(salesCode)app.clearSalesCode();bound=reg&&reg.sales_binding;}
  const data=await api.post('/auth/login',{username:d.username,password:d.password,client:'bearer'});api.saveSession(data);await app.bootstrap();
  if (data.user?.must_change_password) {
    this.setData({mustChange:true,password:'',busy:false});
    return;
  }
  const salesNote=bound&&bound.sales_user?'已绑定专属顾问 '+bound.sales_user.name+'。':'';
  this.setData({loggedIn:true,busy:false});
  if(d.linkWechatOptIn&&!d.isApp){try{await api.linkWechat();this.setData({notice:'平台账号已登录，当前微信已关联此账号。'+salesNote});}catch(e){this.setData({notice:'平台账号已登录；微信关联未完成：'+e.message+'。可稍后在「我的 → 账户与安全」中关联。'+(salesNote?' '+salesNote:'')});}}else{this.setData({notice:'平台账号已登录。'+(d.isApp?'':'未关联微信，首次微信付款时会再征求你的同意。')+salesNote});}}catch(e){v.feedback(this,e);this.setData({busy:false});}},
 async changeTemporaryPassword() {
  if (this.data.busy) return;
  this.setData({busy:true,error:''});
  try {
    await api.post('/auth/password',{old_password:this.data.oldPassword,new_password:this.data.newPassword});
    api.clearSession();
    getApp().globalData.user=null;
    this.setData({mustChange:false,register:false,oldPassword:'',newPassword:'',busy:false,notice:'密码已修改，请使用新密码重新登录。'});
  } catch (error) { v.feedback(this,error); }
 },
 // 微信一键登录：已绑定的账号直接登录；首次使用的微信补充姓名和手机号完成注册（App 内不提供）。
 async wechatLogin(){if(this.data.busy)return;if(!this.data.agreement){this.setData({error:'请先阅读并勾选同意《用户服务协议》与《隐私保护指引》'});return;}this.setData({busy:true,error:'',notice:''});try{const out=await api.wechatLogin();if(out.status==='logged_in'){await this.finishWechat(out);return;}this.setData({wxTicket:out.ticket,busy:false,notice:'首次使用微信登录，请补充姓名和手机号完成注册。'});}catch(e){v.feedback(this,e);}},
 getPhone(e){const code=e.detail&&e.detail.code;if(code)this.setData({phoneCode:code,error:''});else this.setData({error:'未授权微信手机号，可以手动填写'});},
 async wechatRegister(){const d=this.data,app=getApp();if(d.busy)return;if(!d.name.trim()){this.setData({error:'请填写姓名'});return;}if(!d.phoneCode&&!d.phone.trim()){this.setData({error:'请填写手机号，或点「使用微信绑定的手机号」'});return;}this.setData({busy:true,error:'',notice:''});try{const salesCode=app.pendingSalesCode();const body={ticket:d.wxTicket,name:d.name.trim()};if(d.phoneCode)body.phone_code=d.phoneCode;else body.phone=d.phone.trim();if(d.referral_code)body.referral_code=d.referral_code;if(salesCode)body.sales_code=salesCode;const out=await api.wechatRegister(body);if(salesCode)app.clearSalesCode();await this.finishWechat(out);}catch(e){v.feedback(this,e);if(e.code==='WECHAT_TICKET')this.setData({wxTicket:'',phoneCode:''});}},
 async finishWechat(out){api.saveSession(out);api.markWechatLinked();await getApp().bootstrap();const bound=out.sales_binding;this.setData({loggedIn:true,busy:false,wxTicket:'',phoneCode:'',notice:'已使用微信登录。'+(bound&&bound.sales_user?'已绑定专属顾问 '+bound.sales_user.name+'。':'')+(out.user&&out.user.has_password===false?'如需在 App 或网页登录，可在「我的 → 账户与安全」设置登录密码。':'')});},
 cancelWechat(){this.setData({wxTicket:'',phoneCode:'',notice:''});},
 continue(){wx.navigateBack({fail:()=>wx.switchTab({url:'/pages/me/index'})});}
});
