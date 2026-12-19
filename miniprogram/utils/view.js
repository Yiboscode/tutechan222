const api = require('./api');
const statusNames={pending_payment:'待付款',paid:'已付款，待发货',shipped:'已发货',delivering:'配送中',delivered:'待确认收货',completed:'已完成',refund_pending:'售后处理中',refunded:'已退款',cancelled:'已取消',requested:'待审批',approved:'已批准',processing:'支付处理中',rejected:'已驳回',pending:'待审核',active:'经营中',disabled:'已停用',paid_out:'已出款',paid_manual:'已人工登记出款',confirmed_manual:'已核验线下付款'};
function money(value){return (Number(value||0)/100).toFixed(2);}
function date(value){if(!value)return '';const d=new Date(typeof value==='number'?value*1000:value);return d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0')+' '+String(d.getHours()).padStart(2,'0')+':'+String(d.getMinutes()).padStart(2,'0');}
function rows(data){return Array.isArray(data)?data:(data&&data.items)||[];}
function product(p){const price=money(p.price_cents).split('.');return {...p,price_text:money(p.price_cents),price_int:price[0],price_dec:price[1],images:(p.images||[]).map(m=>({...m,url:api.absolute(m.url)})),video:p.video?{...p.video,url:api.absolute(p.video.url)}:null};}
const KIND_NAMES={goods:'商品订单',water:'社区订水',gift:'满赠赠水',ticket:'水票'};
function ticketStatus(o){const t=o.ticket||{};if(o.status==='paid')return '水票剩余 '+(t.remaining||0)+' 张';if(o.status==='completed')return '水票已全部核销';return null;}
function canRefund(o) {
  if (o.kind === 'gift' || (o.refund && o.refund.status !== 'rejected')) return false;
  if (o.kind === 'ticket') return o.status === 'paid' && Number(o.ticket && o.ticket.remaining) > 0;
  return ['paid', 'shipped', 'delivering', 'delivered', 'completed'].includes(o.status);
}
function order(o){const items=o.items||[];const ticketText=o.kind==='ticket'?ticketStatus(o):null;return {...o,can_refund:canRefund(o),kind_text:KIND_NAMES[o.kind]||'订单',ticket_redeemed:o.ticket?Number(o.ticket.redeemed||0):0,total_text:money(o.total_cents),created_text:date(o.created_at),status_text:ticketText||statusNames[o.status]||o.status,item_count:items.reduce((n,i)=>n+(Number(i.quantity)||0),0),refund:o.refund?{...o.refund,status_text:statusNames[o.refund.status]||o.refund.status}:o.refund,items:items.map(i=>({...i,price_text:money(i.price_cents)})),address_text:o.address?[o.address.name,o.address.phone,o.address.detail].filter(Boolean).join(' · '):''};}
function feedback(page,error){page.setData({error:error.message||'请求未完成',busy:false,loading:false});}
function confirm(content){return new Promise(resolve=>wx.showModal({title:'请确认',content,success:r=>resolve(r.confirm),fail:()=>resolve(false)}));}
// Tab pages cannot be opened with navigateTo; route them through switchTab (no query string allowed there).
const TAB_PAGES=['/pages/home/index','/pages/water/index','/pages/cart/index','/pages/me/index'];
function navigate(url){const path=String(url).split('?')[0];if(TAB_PAGES.includes(path))wx.switchTab({url:path});else wx.navigateTo({url});}
function giftEvery(){const app=typeof getApp==='function'?getApp():null;const config=(app&&app.globalData&&app.globalData.config)||{};return Math.max(1,Number(config.water_gift_every)||10);}
function waterProgress(progress){const every=giftEvery(),done=Number((progress||{}).paid_completed_quantity||0),current=done%every;return {every,done,current,remain:every-current,percent:Math.round(current/every*100),dots:every<=20?Array.from({length:every},(_,i)=>i<current):[]};}
function location(address){if(!address||address.latitude==null||address.longitude==null){wx.showModal({title:'缺少实际位置',content:'此地址尚未配置经纬度，请先完善地址。',showCancel:false});return;}wx.openLocation({latitude:Number(address.latitude),longitude:Number(address.longitude),name:address.name||'配送地址',address:address.detail||'',fail:e=>wx.showModal({title:'导航未打开',content:e.errMsg||'请检查微信位置授权',showCancel:false})});}
// Save a base64 data-URL image (QR codes) to the phone album.
function saveDataImage(dataUrl,name){return require('./privacy').requirePrivacy().then(()=>new Promise((resolve,reject)=>{const m=/^data:image\/(png|jpeg|jpg);base64,(.+)$/.exec(String(dataUrl||''));if(!m){reject(new Error('图片数据无效'));return;}const path=wx.env.USER_DATA_PATH+'/'+(name||'qrcode')+'.'+(m[1]==='png'?'png':'jpg');wx.getFileSystemManager().writeFile({filePath:path,data:m[2],encoding:'base64',success:()=>wx.saveImageToPhotosAlbum({filePath:path,success:resolve,fail:e=>reject(new Error(e.errMsg&&e.errMsg.includes('auth')?'请在设置中允许保存到相册':(e.errMsg&&e.errMsg.includes('cancel')?'已取消保存':e.errMsg||'保存失败')))}),fail:e=>reject(new Error(e.errMsg||'图片写入失败'))});}));}
module.exports={money,date,rows,product,order,feedback,confirm,navigate,location,statusNames,giftEvery,waterProgress,saveDataImage,TAB_PAGES};
