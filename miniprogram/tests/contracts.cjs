/* Unit contract checks only. wx calls are isolated stubs, never provider/payment proof. */
const assert=require('node:assert/strict');
const path=require('node:path');
const fs=require('node:fs');
const base=path.resolve(__dirname,'..');
const config=require(path.join(base,'config.js'));
const staticOrigin = config.apiOrigin;
config.apiOrigin='https://mall.example.invalid';
const storage=new Map(),calls=[],postFixture={};
let paymentOptions=null;
const fixture={
  '/bootstrap':{cities:[{id:'city-qa',name:'Test city'}],communities:[{id:'com-qa',city_id:'city-qa',name:'Test community'}],config:{},capabilities:{}},
  '/cart':{items:[{id:'product-qa',product_id:'product-qa',name:'QA item',price_cents:6800,quantity:2,images:[{id:'image-qa',url:'/mall-api/media/image-qa'}]}],total_cents:13600},
  '/addresses':{items:[{id:'address-qa',name:'QA receiver',phone:'13800000001',city_id:'city-qa',community_id:'com-qa',detail:'QA address',is_default:true,latitude:29.117,longitude:110.479}]},
};
const app={globalData:{user:{id:'user-qa',role:'user'}},async requireUser(){return this.globalData.user;},async bootstrap(){Object.assign(this.globalData,fixture['/bootstrap']);return this.globalData;},pendingSalesCode(){return this.globalData.salesCode||'';},clearSalesCode(){this.globalData.salesCode='';}};
global.getApp=()=>app;
global.wx={getStorageSync:key=>storage.get(key),setStorageSync:(key,value)=>storage.set(key,value),removeStorageSync:key=>storage.delete(key),
  request(options){const apiPath=options.url.split('/mall-api')[1];calls.push({method:options.method,path:apiPath,data:options.data,header:options.header});
    if(apiPath==='/orders/order-qa/payment')return options.success({statusCode:200,data:{data:{payment_params:{appId:'test-only',timeStamp:'1234',nonceStr:'nonce',package:'prepay_id=unit-test',signType:'RSA',paySign:'test-signature'}}}});
    if(apiPath==='/orders/order-qa/payment/refresh')return options.success({statusCode:200,data:{data:{id:'order-qa',status:'pending_payment'}}});
    if(apiPath==='/auth/me')return options.success({statusCode:401,data:{error:{code:'UNAUTHENTICATED',message:'Session expired'}}});
    if(options.method==='POST'&&Object.hasOwn(postFixture,apiPath))return options.success({statusCode:200,data:{data:postFixture[apiPath]}});
    if(options.method==='POST'||options.method==='PATCH')return options.success({statusCode:200,data:{data:{id:'saved-qa'}}});
    assert.ok(Object.hasOwn(fixture,apiPath),'Unexpected API path '+apiPath);options.success({statusCode:200,data:{data:fixture[apiPath]}});},
  login:options=>options.success({code:'unit-test-code'}),
  requestPayment(options){paymentOptions=options;options.success({errMsg:'requestPayment:ok'});},
  navigateTo(){throw new Error('Unexpected navigation in contract test');},
};
const api=require(path.join(base,'utils/api.js'));
const view=require(path.join(base,'utils/view.js'));
function loadPage(name){let definition;global.Page=value=>definition=value;const source=path.join(base,'pages',name,'index.js');delete require.cache[require.resolve(source)];require(source);assert.ok(definition);const page={...definition,data:JSON.parse(JSON.stringify(definition.data)),setData(values){for(const [key,value] of Object.entries(values)){const parts=key.split('.');let target=this.data;while(parts.length>1){const part=parts.shift();target[part]=target[part]||{};target=target[part];}target[parts[0]]=value;}}};return page;}

(async()=>{
  api.saveSession({token:'unit-test-token',user:{id:'user-qa',role:'user'}});
  app.globalData.capabilities={sandbox:true,payments:false};
  await assert.rejects(api.pay('order-qa'),/未开启微信支付/);
  assert.equal(calls.length,0,'Disabled real payment must not request a preorder');
  app.globalData.capabilities={sandbox:false,payments:true};
  let linkPrompts=0;wx.showModal=o=>{linkPrompts++;o.success({confirm:true});};
  const payment=await api.pay('order-qa');
  assert.equal(linkPrompts,1,'First payment on this device asks before linking WeChat (item 26)');
  assert.equal(payment.status,'pending_payment','Client must preserve server state after wx callback');
  assert.equal(paymentOptions.package,'prepay_id=unit-test');assert.equal(paymentOptions.appId,undefined);
  assert.deepEqual(calls.filter(c=>c.path.includes('/payment')).map(c=>c.path),['/orders/order-qa/payment','/orders/order-qa/payment/refresh']);
  assert.deepEqual(calls[0].data,{mode:'jsapi',wx_code:'unit-test-code'});
  assert.equal(calls[0].header.Authorization,'Bearer unit-test-token');
  app.globalData.capabilities.payment_methods=[{id:'wechat', name:'微信支付'}];
  fixture['/orders/order-qa']={id:'order-qa',kind:'goods',status:'pending_payment',total_cents:8900,items:[]};
  const cashierWx=loadPage('pay');
  cashierWx.onLoad({id:'order-qa'});
  await cashierWx.onShow();
  await cashierWx.submit();
  assert.equal(cashierWx.data.paid,false);
  assert.equal(cashierWx.data.awaiting,true);
  assert.match(cashierWx.data.notice,/尚未确认/);
  const beforeRetry=calls.length;
  await cashierWx.submit();
  assert.equal(calls.length,beforeRetry);
  for (const status of ['paid','completed','cancelled','refund_pending','refunded']) {
    const result={...fixture['/orders/order-qa'],status,paid_at:1};
    fixture['/orders/order-qa']=result;
    const confirmed=['paid','completed'].includes(status);
    cashierWx.finishPayment(result);
    assert.equal(cashierWx.data.paid,confirmed);
    assert.equal(cashierWx.data.notice.includes('付款成功'),confirmed);
    await cashierWx.refresh();
    assert.equal(cashierWx.data.paid,confirmed);
    assert.equal(cashierWx.data.order.status,status);
    assert.equal(cashierWx.data.notice,'');
  }
  const partial={kind:'ticket',status:'paid',ticket:{quantity:4,redeemed:1,remaining:3}};
  assert.equal(view.order(partial).can_refund,true);
  assert.equal(view.order({...partial,refund:{status:'requested'}}).can_refund,false);
  assert.equal(view.order({...partial,refund:{status:'rejected'}}).can_refund,true);
  assert.equal(view.order({...partial,ticket:{remaining:0}}).can_refund,false);
  assert.equal(view.order({...partial,status:'completed'}).can_refund,false);
  assert.equal(view.order({kind:'gift',status:'paid'}).can_refund,false);
  const refreshed=calls.filter(c=>c.path.endsWith('/payment/refresh')).length;
  wx.requestPayment=options=>options.fail({errMsg:'requestPayment:fail cancel'});
  await assert.rejects(api.pay('order-qa'),/取消/);
  assert.equal(calls.filter(c=>c.path.endsWith('/payment/refresh')).length,refreshed,'Cancelled payment must not report success');
  const cart=loadPage('cart');await cart.onShow();assert.equal(cart.data.items[0].product_id,'product-qa');assert.equal(cart.data.items[0].quantity,2);assert.equal(cart.data.total_text,'136.00');assert.equal(cart.data.items[0].product.images[0].url,'https://mall.example.invalid/mall-api/media/image-qa');
  const addresses=loadPage('addresses');await addresses.onShow();addresses.edit({currentTarget:{dataset:{id:'address-qa'}}});await addresses.save();
  const saved=calls.find(c=>c.method==='PATCH'&&c.path==='/addresses/address-qa');assert.ok(saved);assert.equal(saved.data.is_default,true);assert.equal(saved.data.latitude,29.117);assert.equal(saved.data.community_id,'com-qa');assert.equal(saved.data.id,undefined);
  assert.equal(view.order({total_cents:6800,created_at:1792500000,status:'completed',items:[],address:{name:'QA',phone:'13800000001',detail:'QA address'}}).total_text,'68.00');
  await assert.rejects(api.get('/auth/me'),e=>e.status===401);assert.equal(api.token(),'');assert.equal(app.globalData.user,null);
  api.saveSession({token:'expired-upload-token',user:{id:'user-qa',role:'user'}});
  wx.uploadFile=options=>options.success({statusCode:401,data:JSON.stringify({error:{message:'Session expired'}})});
  await assert.rejects(api.upload('/qa/fixture.jpg','image'),/Session expired/);
  assert.equal(api.token(),'');assert.equal(app.globalData.user,null);
  wx.chooseMedia=undefined;wx.chooseImage=options=>options.success({tempFilePaths:['/qa/older-wechat.jpg']});
  assert.equal((await api.chooseImages(3)).tempFiles[0].tempFilePath,'/qa/older-wechat.jpg');
  wx.chooseMedia=options=>options.success({tempFiles:[{tempFilePath:'/qa/current-wechat.jpg'}]});
  assert.equal((await api.chooseImages(1)).tempFiles[0].tempFilePath,'/qa/current-wechat.jpg');
  wx.chooseMedia=options=>options.fail({errMsg:'chooseMedia:fail cancel'});await assert.rejects(api.chooseImages(1),/取消/);
  fixture['/bootstrap'].cities=[{id:'city-other',name:'QA other city'},{id:'city-qa',name:'张家界'}];
  fixture['/catalog/products?city_id=city-qa&page=1&page_size=20']={items:[],total:0};
  fixture['/catalog/products?city_id=city-other&page=1&page_size=20']={items:[],total:0};
  // Home also loads the category tabs for the selected city.
  fixture['/catalog/categories?city_id=city-qa']=['QA category'];fixture['/catalog/categories?city_id=city-other']=[];
  const home=loadPage('home');await home.onShow();assert.equal(home.data.cityIndex,1,'Launch city must not depend on alphabetic city order');
  assert.equal(home.data.every,10,'Gift threshold falls back to 10 when not configured');
  // Products moved from the home page to the 澧沄商城 page; its tabs still come from the city category API.
  const mall=loadPage('mall');await mall.onLoad({});assert.equal(mall.data.cityIndex,1,'Mall uses the same launch city');assert.deepEqual(mall.data.categories,['QA category'],'Mall category tabs must come from the city category API');
  assert.ok(calls.some(c=>c.path==='/catalog/products?city_id=city-qa&page=1&page_size=20'),'Mall loads the city product list');
  // Videos without a playable address are hidden in production and flagged in the test environment.
  const videos=require(path.join(base,'data/videos.js'));assert.equal(home.data.videos.length,1,'The configured promo video is shown');
  assert.match(staticOrigin, /^https:\/\//);
  assert.equal(home.data.videos[0].src,staticOrigin+'/mall-static/videos/tianyuan-senquan.mp4','Promo video points at the configured static media host');
  assert.equal(home.data.videos[0].poster,staticOrigin+'/mall-static/images/videos/promo-poster.jpg','Poster uses the same media host');
  assert.equal(videos.resolve({home_videos:[{title:'Pending QA',category:'company'}]},true)[0].pending,true,'Unconfigured videos are flagged in sandbox');assert.equal(videos.resolve({home_videos:[{title:'Pending QA',category:'company'}]},false).length,0,'Unconfigured videos are hidden in production');
  assert.equal(home.data.content.quality.items.length,3,'Company sections show under the promo video');
  assert.ok(home.data.content.faq.some(f=>/每实付并完成 10 桶/.test(f.v)),'FAQ uses the configured gift threshold');
  const homeContent=require(path.join(base,'data/home-content.js'));assert.equal(homeContent.resolve({home_content:{footer:'QA shop'}},10).footer,'QA shop','Home text can be replaced from config');
  assert.equal(videos.resolve({home_videos:[{title:'Health QA',category:'health',src:'/mall-api/media/v1'}]},false)[0].src,'https://mall.example.invalid/mall-api/media/v1','Configured videos resolve against apiOrigin');
  const view2=require(path.join(base,'utils/view.js'));const wp=view2.waterProgress({paid_completed_quantity:17});assert.deepEqual([wp.current,wp.remain,wp.dots.filter(Boolean).length],[7,3,7],'Water progress must count completed buckets toward the next gift');
  storage.set('mall_city_id','city-other');await home.onShow();assert.equal(home.data.cityIndex,0,'Explicit valid city choice must be preserved');storage.delete('mall_city_id');
  const activeTask={id:'active-delivery',number:'QA-active',status:'delivering',total_cents:100,items:[]};
  const oldTask={id:'completed-delivery',number:'QA-completed',status:'completed',total_cents:100,items:[]};
  fixture['/delivery/stats']={available_count:0,accepted_count:1,completed_count:1};
  fixture['/delivery/tasks']={items:[oldTask,activeTask]};fixture['/delivery/records']={items:[oldTask]};
  const delivery=loadPage('delivery');await delivery.load();assert.deepEqual(delivery.data.tasks.map(i=>i.id),['active-delivery'],'Completed delivery must not appear in active tasks');
  delivery.setData({tab:'records'});await delivery.load();assert.deepEqual(delivery.data.tasks.map(i=>i.id),['completed-delivery'],'Completed delivery must remain in records');
  // Scanned codes: mini program code scene, plain QR link, wx.scanCode results and share links.
  const scene=require(path.join(base,'utils/scene.js'));
  assert.deepEqual(scene.parse({query:{scene:'s%3DSellerCode12'}}),{type:'customer',code:'SellerCode12'});
  assert.deepEqual(scene.parse({query:{q:encodeURIComponent('https://mall.example.invalid/mall-api/qr/r/RefCode1234')}}),{type:'referral',code:'RefCode1234'});
  assert.deepEqual(scene.fromScan({scanType:'WX_CODE',path:'pages/water/index?scene=w%3DStoreCode12'}),{type:'ticket',code:'StoreCode12'});
  assert.equal(scene.fromScan({result:'https://example.com/other'}),null,'Unrelated QR codes are rejected');
  assert.deepEqual(scene.parse({query:{scene:'c=home'}}),{type:'company',code:'home'});
  // Ticket orders show their remaining balance instead of a shipping status.
  assert.equal(view.order({kind:'ticket',status:'paid',ticket:{quantity:5,redeemed:2,remaining:3},items:[],total_cents:8000}).status_text,'水票剩余 3 张');
  // Water page (2026-11-27): customers show a short-lived code to staff; a retired store code only explains the new flow.
  fixture['/water']={products:[{id:'water-qa',name:'QA water',price_cents:1600,stock:50,images:[]}],progress:{paid_completed_quantity:3},orders:[],tickets:{total:4,stores:[{store_id:'store-qa',store_name:'QA store',remaining:4}],redemptions:[]}};
  let waterModal=null;wx.showModal=o=>{waterModal=o;if(o.success)o.success({confirm:true});};
  const water=loadPage('water');water.onLoad({scene:'w%3DStoreCode12'});await water.onShow();await new Promise(r=>setTimeout(r,0));
  assert.equal(water.data.tickets.total,4);assert.match(waterModal.content,/出示核销码/,'A retired store code explains the new flow');
  assert.equal(calls.filter(c=>c.path==='/water/tickets/redeem'||c.path.startsWith('/water/tickets/store')).length,0,'Customers no longer redeem tickets themselves');
  fixture['/water/tickets/holder-code']={code:'HolderCode12',scene:'h=HolderCode12',expires_at:Math.floor(Date.now()/1000)+600,image:'data:image/png;base64,AAAA',note:'n',tickets:{total:4}};
  fixture['/water/tickets/holder-code?refresh=true']={...fixture['/water/tickets/holder-code'],code:'HolderCode13',scene:'h=HolderCode13'};
  await water.showHolder();assert.equal(water.data.holder.code,'HolderCode12');assert.ok(/^\d\d:\d\d$/.test(water.data.holder.expire_text));
  await water.showHolder({currentTarget:{dataset:{refresh:'1'}}});assert.equal(water.data.holder.code,'HolderCode13','Refresh issues a new code');
  water.setData({mode:'ticket'});water.data.addresses=fixture['/addresses'].items;await water.submit({currentTarget:{dataset:{}}});
  assert.ok(calls.some(c=>c.method==='POST'&&c.path==='/water/tickets'&&c.data.product_id==='water-qa'),'Ticket mode posts to /water/tickets');
  // Registration carries a customer code scanned before signing up; a scanned referral code is filled in and locked.
  app.globalData.salesCode='SellerCode12';app.globalData.user=null;
  const login=loadPage('login');login.onLoad({scene:'r%3DRefCode1234'});assert.equal(login.data.referral_code,'RefCode1234');assert.equal(login.data.referralLocked,true);assert.equal(login.data.register,true);
  login.setData({username:'qa_user',password:'qa-password-2026',name:'QA',phone:'13800000001',agreement:true});await login.submit();
  const reg=calls.find(c=>c.path==='/auth/register');assert.equal(reg.data.sales_code,'SellerCode12');assert.equal(reg.data.referral_code,'RefCode1234');assert.equal(app.globalData.salesCode,'','Customer code is consumed by registration');
  app.globalData.user={id:'user-qa',role:'user'};
  // Marketing page: members get customer / referral / company codes.
  fixture['/marketing/qrcode?type=customer']={type:'customer',title:'客户码（计业绩）',note:'n',image:'data:image/png;base64,AAAA'};
  const marketing=loadPage('marketing');marketing.onLoad({});await marketing.loadQr('customer');assert.equal(marketing.data.qr.type,'customer');
  marketing.setData({info:{referral_code:'SellerCode12'},qrTab:'customer'});assert.equal(marketing.onShareAppMessage().path,'/pages/mall/index?sales_code=SellerCode12','Sharing the customer code opens the mall with attribution');
  marketing.setData({qrTab:'referral'});assert.ok(marketing.onShareAppMessage().path.startsWith('/pages/login/index?referral_code='));
  const before=calls.length;config.apiOrigin='';await assert.rejects(api.get('/bootstrap'),/HTTPS API/);assert.equal(calls.length,before,'Unconfigured origin must not issue a request');
  const appJson=JSON.parse(fs.readFileSync(path.join(base,'app.json'),'utf8'));
  for(const page of appJson.pages){assert.ok(fs.existsSync(path.join(base,page+'.js')));assert.ok(fs.existsSync(path.join(base,page+'.wxml')));}
  // Printed paper tickets: one code per ticket (t=<code>), scanned and confirmed by delivery staff or the store.
  config.apiOrigin='https://mall.example.invalid';
  assert.deepEqual(scene.parse({query:{scene:'t%3DPaperCode1234'}}),{type:'paper',code:'PaperCode1234'});
  assert.deepEqual(scene.fromScan({scanType:'QR_CODE',result:'https://mall.example.invalid/mall-api/qr/t/PaperCode1234'}),{type:'paper',code:'PaperCode1234'});
  fixture['/paper-tickets/lookup?code=PaperCode1234']={ticket:{serial:'TY00000012',product_name:'QA water 15L',store_name:'QA store'},can_redeem:true,reason:''};
  postFixture['/paper-tickets/redeem']={ticket:{serial:'TY00000012',product_name:'QA water 15L',status:'redeemed'},already:false};
  let paperModal=null;wx.showModal=options=>{paperModal=options;if(options.success)options.success({confirm:true});};
  wx.scanCode=options=>options.success({scanType:'QR_CODE',result:'https://mall.example.invalid/mall-api/qr/t/PaperCode1234'});
  api.saveSession({token:'rider-token',user:{id:'rider-qa',role:'rider'}});
  const riderPage=loadPage('delivery');await riderPage.scanPaper();
  const paperCall=calls.find(c=>c.method==='POST'&&c.path==='/paper-tickets/redeem');
  assert.deepEqual(paperCall.data,{code:'PaperCode1234'},'Paper tickets are redeemed by their own code');
  assert.match(paperModal.content,/TY00000012/,'Staff confirm the serial before redeeming');assert.match(riderPage.data.notice,/TY00000012/);
  postFixture['/paper-tickets/redeem']={ticket:{serial:'TY00000012',product_name:'QA water 15L',status:'redeemed'},already:true,message:'这张水票已于 2026-11-23 10:00 由送水员「QA」核销，不能重复使用'};
  await riderPage.scanPaper();assert.match(riderPage.data.error,/不能重复使用/,'A repeated scan is shown as a warning, not a success');
  wx.scanCode=options=>options.success({scanType:'QR_CODE',result:'https://mall.example.invalid/mall-api/qr/w/StoreCode12'});
  await riderPage.scanPaper();assert.match(riderPage.data.error,/不是本平台打印的纸质水票/,'Store verification codes are not paper tickets');
  wx.scanCode=options=>options.fail({errMsg:'scanCode:fail cancel'});riderPage.setData({error:''});
  await riderPage.scanPaper();assert.equal(riderPage.data.error,'','Cancelling the camera is not an error');
  // A customer who opens a paper ticket with the WeChat camera is told to hand it to the rider; nothing is redeemed.
  api.saveSession({token:'user-token',user:{id:'user-qa',role:'user'}});
  const redeemsBefore=calls.filter(c=>c.path==='/paper-tickets/redeem').length;paperModal=null;
  const customerWater=loadPage('water');customerWater.onLoad({scene:'t%3DPaperCode1234'});await customerWater.onShow();
  assert.match(paperModal.content,/送水员/);assert.equal(calls.filter(c=>c.path==='/paper-tickets/redeem').length,redeemsBefore);
  assert.equal(app.globalData.paperCode,'','The scanned code is consumed once');

  const request = wx.request;
  const withdrawalKeys = [];
  wx.request = options => {
    if (!options.url.endsWith('/finance/withdrawals')) return request(options);
    withdrawalKeys.push(options.data.idempotency_key);
    if (withdrawalKeys.length === 1) return options.fail({errMsg:'request:fail timeout'});
    options.success({statusCode:200,data:{data:{id:'withdrawal-qa'}}});
  };
  await assert.rejects(api.withdraw(1000), /timeout/);
  await api.withdraw(1000);
  await api.withdraw(1000);
  assert.equal(withdrawalKeys[0], withdrawalKeys[1], 'A retry after connection loss preserves the withdrawal key');
  assert.notEqual(withdrawalKeys[1], withdrawalKeys[2], 'A completed withdrawal clears its pending key');
  wx.request = request;

  api.saveSession({token:'temporary-password-token',user:{id:'temporary-qa',role:'store',must_change_password:true}});
  const reset = loadPage('login');
  reset.onLoad({});
  assert.equal(reset.data.mustChange, true);
  reset.setData({oldPassword:'temporary-password',newPassword:'replacement-password'});
  await reset.changeTemporaryPassword();
  assert.deepEqual(calls.find(c=>c.path==='/auth/password').data,{old_password:'temporary-password',new_password:'replacement-password'});
  assert.equal(api.token(),'');
  assert.equal(app.globalData.user,null);
  // ---- 第 26 条：关联微信可选 ----
  app.globalData.capabilities={sandbox:false,payments:true};config.apiOrigin='https://mall.example.invalid';
  app.globalData.user={id:'user-opt',role:'user'};
  let prompts=0;wx.showModal=o=>{prompts++;o.success({confirm:false});};
  await assert.rejects(api.pay('order-qa'),/暂停付款/);
  assert.equal(prompts,1,'Declining the link prompt stops the payment');
  postFixture['/auth/login']={token:'opt-token',user:{id:'user-opt',role:'user'}};wx.login=o=>o.success({code:'unit-test-code'});
  const optOut=loadPage('login');optOut.onLoad({});optOut.setData({username:'opt_user',password:'qa-password-2026',agreement:true});
  let mark=calls.length;await optOut.submit();assert.equal(optOut.data.loggedIn,true,optOut.data.error);
  assert.equal(calls.slice(mark).filter(c=>c.path==='/auth/wechat/link').length,0,'Login without opt-in does not link WeChat');
  const optIn=loadPage('login');optIn.onLoad({});optIn.setData({username:'opt_user',password:'qa-password-2026',agreement:true,linkWechatOptIn:true});
  mark=calls.length;await optIn.submit();assert.equal(optIn.data.loggedIn,true,optIn.data.error);
  assert.equal(calls.slice(mark).filter(c=>c.path==='/auth/wechat/link').length,1,'Login with opt-in links WeChat once');
  // ---- 多端 App：不关联微信，付款跳转小程序 ----
  app.globalData.capabilities={sandbox:false,payments:true};
  const realBase=wx.getAppBaseInfo;wx.getAppBaseInfo=()=>({host:{env:'SAAASDK'}});
  let launched=null;wx.miniapp={launchMiniProgram:o=>{launched=o;o.success({});}};
  config.apiOrigin='https://mall.example.invalid';config.miniProgramUserName='';
  await assert.rejects(api.pay('order-app'),/原始 ID/);
  config.miniProgramUserName='gh_0123456789ab';
  mark=calls.length;const appPay=await api.pay('order-app');
  assert.equal(appPay.launched,true);assert.equal(launched.path,'pages/orders/index?id=order-app');assert.equal(launched.userName,'gh_0123456789ab');
  assert.equal(calls.length,mark,'App payment makes no JSAPI preorder request');
  await assert.rejects(api.linkWechat(),/App 内不支持关联微信/);
  wx.getAppBaseInfo=realBase;delete wx.miniapp;config.miniProgramUserName='';
  // ---- 2026-11-27: WeChat one-tap login / registration ----
  app.globalData.user=null;app.globalData.capabilities={wechat_login:true};
  postFixture['/auth/wechat/login']={status:'need_register',ticket:'T'.repeat(43)};
  wx.login=o=>o.success({code:'wx-login-code'});
  const wxLogin=loadPage('login');wxLogin.onLoad({});assert.equal(wxLogin.data.wechatAvailable,true);
  assert.equal(wxLogin.data.agreement,false,'The agreement checkbox starts unchecked');
  await wxLogin.wechatLogin();assert.match(wxLogin.data.error,/勾选/,'The agreement must be accepted before WeChat login');
  wxLogin.setData({agreement:true});await wxLogin.wechatLogin();assert.equal(wxLogin.data.wxTicket,'T'.repeat(43));
  postFixture['/auth/wechat/register']={status:'logged_in',token:'wx-token',user:{id:'wx-user',role:'user',has_password:false}};
  wxLogin.setData({name:'微信用户',phone:'13900000011'});await wxLogin.wechatRegister();
  const wxReg=calls.find(c=>c.path==='/auth/wechat/register');
  assert.deepEqual(wxReg.data,{ticket:'T'.repeat(43),name:'微信用户',phone:'13900000011'},'Only the filled fields are sent');
  assert.equal(wxLogin.data.loggedIn,true,wxLogin.data.error);assert.equal(api.token(),'wx-token');assert.match(wxLogin.data.notice,/设置登录密码/);
  postFixture['/auth/wechat/login']={status:'logged_in',token:'wx-token-2',user:{id:'wx-user',role:'user',has_password:true}};
  const wxAgain=loadPage('login');wxAgain.onLoad({});wxAgain.setData({agreement:true});await wxAgain.wechatLogin();
  assert.equal(wxAgain.data.loggedIn,true);assert.equal(api.token(),'wx-token-2');
  app.globalData.capabilities={};

  // ---- 2026-11-27: store / rider staff scan the customer's ticket code ----
  fixture['/staff/water-tickets/lookup?code=HolderCode12']={customer:{name:'李*',phone_masked:'139****0002'},remaining:3,stores:[],outside_scope:0};
  postFixture['/staff/water-tickets/redeem']={quantity:2,remaining:1,customer:{name:'李*'}};
  let sheet=null,staffModal=null;
  wx.showActionSheet=o=>{sheet=o;o.success({tapIndex:1});};
  wx.showModal=o=>{staffModal=o;if(o.success)o.success({confirm:true});};
  wx.scanCode=o=>o.success({scanType:'QR_CODE',result:'h=HolderCode12'});
  api.saveSession({token:'store-token',user:{id:'store-qa',role:'store'}});
  const storePage=loadPage('store');await storePage.scanTicket();
  const staffCall=calls.find(c=>c.method==='POST'&&c.path==='/staff/water-tickets/redeem');
  assert.equal(staffCall.data.code,'HolderCode12');assert.equal(staffCall.data.quantity,2);assert.ok(staffCall.data.idempotency_key.length>=8);
  assert.deepEqual(sheet.itemList,['1 桶','2 桶','3 桶']);assert.match(staffModal.content,/李\*/);assert.match(storePage.data.notice,/已核销 2 桶/);
  // One button reads both kinds of code: a paper ticket still goes to the paper-ticket API.
  wx.scanCode=o=>o.success({scanType:'QR_CODE',result:'https://mall.example.invalid/mall-api/qr/t/PaperCode1234'});
  postFixture['/paper-tickets/redeem']={ticket:{serial:'TY00000013',product_name:'QA water 15L',status:'redeemed'},already:false};
  api.saveSession({token:'rider-token',user:{id:'rider-qa',role:'rider'}});
  const riderScan=loadPage('delivery');await riderScan.scanTicket();assert.match(riderScan.data.notice,/TY00000013/);
  wx.scanCode=o=>o.success({scanType:'QR_CODE',result:'https://example.com/not-ours'});
  await riderScan.scanTicket();assert.match(riderScan.data.error,/出示核销码/);
  // A customer who opens a ticket code with the WeChat camera is told staff must scan it; nothing is redeemed.
  api.saveSession({token:'user-token',user:{id:'user-qa',role:'user'}});
  const staffBefore=calls.filter(c=>c.path==='/staff/water-tickets/redeem').length;staffModal=null;
  const holderWater=loadPage('water');holderWater.onLoad({scene:'h%3DHolderCode12'});await holderWater.onShow();
  assert.match(staffModal.content,/门店或送水员/);assert.equal(calls.filter(c=>c.path==='/staff/water-tickets/redeem').length,staffBefore);
  assert.equal(app.globalData.holderCode,'','The scanned code is consumed once');

  // ---- 2026-11-27: cashier (simulated Alipay and bank card) ----
  app.globalData.capabilities={online_payment:true,payment_methods:[{id:'alipay',name:'支付宝（模拟）',mode:'simulated',sandbox:true},{id:'bankcard',name:'银行卡（模拟）',mode:'simulated',sandbox:true}]};
  fixture['/orders/order-pay']={id:'order-pay',number:'MPAY1',kind:'goods',status:'pending_payment',total_cents:6800,items:[]};
  fixture['/payment/bank-cards']={items:[{id:'card-qa',bank_name:'中国工商银行',card_type:'储蓄卡',last4:'0000',holder:'张*',phone_masked:'138****0001'}],max_cards:5};
  postFixture['/orders/order-pay/payment/alipay']={mode:'simulated',trade_no:'AS-qa',amount_cents:6800,title:'支付宝收银台（模拟）',note:'模拟环境'};
  postFixture['/orders/order-pay/payment/alipay/confirm']={id:'order-pay',status:'paid'};
  let payModal=null;wx.showModal=o=>{payModal=o;if(o.success)o.success({confirm:true});};
  const cashier=loadPage('pay');cashier.onLoad({id:'order-pay'});await cashier.onShow();
  assert.deepEqual(cashier.data.methods.map(m=>m.id),['alipay','bankcard']);assert.equal(cashier.data.method,'alipay');
  await cashier.submit();assert.match(payModal.content,/68\.00/);assert.equal(cashier.data.paid,true,cashier.data.error);
  assert.ok(calls.some(c=>c.path==='/orders/order-pay/payment/alipay/confirm'&&c.data.trade_no==='AS-qa'));
  postFixture['/orders/order-pay/payment/bankcard']={trade_no:'BS-qa',challenge_id:'pc-qa',sandbox_code:'123456',sms_note:'模拟环境不发送短信',card:{phone_masked:'138****0001'}};
  postFixture['/orders/order-pay/payment/bankcard/confirm']={id:'order-pay',status:'paid'};
  const cardPay=loadPage('pay');cardPay.onLoad({id:'order-pay'});await cardPay.onShow();cardPay.choose({currentTarget:{dataset:{id:'bankcard'}}});
  assert.equal(cardPay.data.cards.length,1);await cardPay.submit();
  assert.match(cardPay.data.notice,/123456/);assert.equal(cardPay.data.paid,false);assert.equal(cardPay.data.buttonText,'确认付款');
  cardPay.setData({smsCode:'12345'});await cardPay.submit();assert.match(cardPay.data.error,/6 位/);
  cardPay.setData({smsCode:'123456'});await cardPay.submit();
  assert.deepEqual(calls.find(c=>c.path==='/orders/order-pay/payment/bankcard/confirm').data,{trade_no:'BS-qa',challenge_id:'pc-qa',code:'123456'});
  assert.equal(cardPay.data.paid,true,cardPay.data.error);
  // Order pages send "去付款" to the cashier instead of paying inline.
  let navigated=null;const realNavigate=wx.navigateTo;wx.navigateTo=o=>{navigated=o.url;};
  const ordersPage=loadPage('orders');await ordersPage.action({currentTarget:{dataset:{id:'order-pay',action:'pay'}}});
  assert.equal(navigated,'/pages/pay/index?id=order-pay');wx.navigateTo=realNavigate;
  app.globalData.capabilities={};
  // ---- 隐私与协议页 ----
  const service=loadPage('service');service.onLoad({tab:'privacy'});
  assert.equal(service.data.tab,'privacy');assert.ok(service.data.privacy.length>=8);
  assert.ok(service.data.privacy.some(s=>(s.items||[]).some(l=>l.includes('快递100'))),'Privacy guide names the logistics query provider');
  assert.ok(!JSON.stringify(service.data.privacy).includes('账号注销后可删除'),'Old unsupported promise removed');
  console.log('PASS: JSAPI callback refresh/cancellation, Bearer auth, request/upload 401 revocation, launch city fallback, flat cart shape, real address body, empty-origin guard, page references, mall categories, home video rules, water gift progress, scanned codes, ticket redemption, customer-code registration, promotion codes, paper ticket scanning, withdrawal retries, temporary password change, optional WeChat linking, App pay via mini program, privacy pages, WeChat login/registration, staff ticket redemption, cashier (Alipay / bank card).');
})().catch(error=>{console.error(error);process.exitCode=1;});
