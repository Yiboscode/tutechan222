const api=require('../../utils/api'),v=require('../../utils/view'),config=require('../../config'),banners=require('../../data/banners'),videos=require('../../data/videos'),homeContent=require('../../data/home-content');
// The home page draws its own navigation bar; align it with the WeChat capsule on each phone (iOS and Android differ).
function navLayout(){try{const win=(wx.getWindowInfo?wx.getWindowInfo():{})||{};const status=win.statusBarHeight||20;const menu=wx.getMenuButtonBoundingClientRect?wx.getMenuButtonBoundingClientRect():null;if(menu&&menu.height&&menu.top>=status)return{status,height:(menu.top-status)*2+menu.height,right:Math.max(0,(win.windowWidth||375)-menu.left)+12};return{status,height:44,right:110};}catch(e){return{status:20,height:44,right:110};}}
Page({data:{isApp:false,nav:{status:20,height:44,right:110},navSolid:false,error:'',cities:[],cityIndex:0,q:'',every:10,sandbox:false,banners:[],bannerIndex:0,bannerPlay:true,videoTabs:videos.CATEGORIES,videoTab:'company',videos:[],shownVideos:[],playingId:'',content:homeContent.resolve({},10)},
 onLoad(){this.setData({nav:navLayout(),isApp:require('../../utils/platform').isApp()});},
 async onShow(){this.setData({bannerPlay:true,error:''});try{const app=await getApp().bootstrap(),selected=wx.getStorageSync('mall_city_id');const cities=app.cities||[];let cityIndex=cities.findIndex(c=>c.id===selected);if(cityIndex<0)cityIndex=Math.max(0,cities.findIndex(c=>c.name===(config.launchCityName||'张家界')));const every=v.giftEvery(),sandbox=!!(app.capabilities||{}).sandbox,slides=banners.resolve(app.config,every);this.setData({cities,cityIndex,sandbox,every,banners:slides,bannerIndex:Math.min(this.data.bannerIndex,Math.max(0,slides.length-1)),videos:videos.resolve(app.config,sandbox),content:homeContent.resolve(app.config,every)});this.showVideos(this.data.videoTab);}catch(e){v.feedback(this,e);}},
 // Stop the carousel and any playing video while another tab or page covers the home page.
 onHide(){this.setData({bannerPlay:false,playingId:''});},
 // Transparent over the header at the top, solid once content slides under it; setData only when the state flips.
 onPageScroll(e){const solid=e.scrollTop>8;if(solid!==this.data.navSolid)this.setData({navSolid:solid});},
 async onPullDownRefresh(){try{await this.onShow();}finally{wx.stopPullDownRefresh();}},
 showVideos(tab){this.setData({videoTab:tab,shownVideos:this.data.videos.filter(x=>x.category===tab),playingId:''});},
 switchVideoTab(e){const tab=e.currentTarget.dataset.tab;if(tab!==this.data.videoTab)this.showVideos(tab);},
 // Only one video plays at a time: the tapped poster becomes a player, every other card stays a poster.
 playVideo(e){const item=this.data.videos.find(x=>x.id===e.currentTarget.dataset.id);if(!item)return;if(item.pending){wx.showModal({title:'视频待上传',content:'请把视频上传到服务器，并在 data/videos.js 中填写播放地址。正式环境会自动隐藏未填写地址的视频。',showCancel:false});return;}this.setData({playingId:item.id});},
 videoEnded(){this.setData({playingId:''});},videoError(){this.setData({playingId:''});wx.showToast({title:'视频暂时无法播放',icon:'none'});},
 input(e){this.setData({q:e.detail.value});},clearSearch(){this.setData({q:''});},
 // Products live on the 澧沄商城 page; searching from the home page opens it with the keyword.
 search(){const q=this.data.q.trim();this.setData({q:''});v.navigate('/pages/mall/index'+(q?'?q='+encodeURIComponent(q):''));},
 changeCity(e){this.setData({cityIndex:Number(e.detail.value)});const city=this.data.cities[this.data.cityIndex];if(city)wx.setStorageSync('mall_city_id',city.id);},
 bannerChange(e){this.setData({bannerIndex:e.detail.current});},
 bannerTap(e){const item=this.data.banners[Number(e.currentTarget.dataset.index)];if(!item)return;if(item.action==='products')this.mall();else if(item.action==='water')this.water();else if(item.action==='link')v.navigate(item.link);},
 mall(){v.navigate('/pages/mall/index');},water(){v.navigate('/pages/water/index');},orders(){v.navigate('/pages/orders/index');},addresses(){v.navigate('/pages/addresses/index');},retry(){this.onShow();},onShareAppMessage(){return{title:'澧沄臻品商城 · 山里的好物',path:'/pages/home/index'};}
});
