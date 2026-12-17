const api=require('../../utils/api'),v=require('../../utils/view'),config=require('../../config');
// 澧沄商城: search, category tabs and the product grid (moved here from the home page).
Page({data:{loading:true,error:'',products:[],cities:[],cityIndex:0,q:'',category:'',categories:[],page:1,total:0},
 async onLoad(query){if(query&&query.q)this.setData({q:query.q});await this.init();},
 async init(){try{const app=await getApp().bootstrap(),selected=wx.getStorageSync('mall_city_id');const cities=app.cities||[];let cityIndex=cities.findIndex(c=>c.id===selected);if(cityIndex<0)cityIndex=Math.max(0,cities.findIndex(c=>c.name===(config.launchCityName||'张家界')));this.setData({cities,cityIndex});await Promise.all([this.load(true),this.loadCategories()]);}catch(e){v.feedback(this,e);}},
 async onPullDownRefresh(){try{await this.init();}finally{wx.stopPullDownRefresh();}},
 onReachBottom(){this.next();},
 async load(reset){this.setData({loading:true,error:''});const page=reset?1:this.data.page;try{const city=this.data.cities[this.data.cityIndex];const result=await api.get('/catalog/products?'+api.query({city_id:city&&city.id,category:this.data.category,q:this.data.q,page,page_size:20}));const products=v.rows(result).map(v.product);this.setData({products:reset?products:this.data.products.concat(products),page,total:result.total||products.length,loading:false});}catch(e){if(!reset)this.setData({page:Math.max(1,page-1)});v.feedback(this,e);}},
 // Categories only shape the filter tabs; a failure here must not block browsing.
 async loadCategories(){try{const city=this.data.cities[this.data.cityIndex];const data=await api.get('/catalog/categories?'+api.query({city_id:city&&city.id}));this.setData({categories:v.rows(data).map(c=>typeof c==='string'?c:c.name).filter(Boolean)});}catch(e){this.setData({categories:[]});}},
 pickCategory(e){const value=e.currentTarget.dataset.value||'';if(value===this.data.category)return;this.setData({category:value});this.load(true);},
 input(e){this.setData({q:e.detail.value});},search(){this.load(true);},clearSearch(){this.setData({q:''});this.load(true);},
 showAll(){this.setData({q:'',category:''});this.load(true);},
 changeCity(e){this.setData({cityIndex:Number(e.detail.value),category:''});const city=this.data.cities[this.data.cityIndex];if(city)wx.setStorageSync('mall_city_id',city.id);this.load(true);this.loadCategories();},
 next(){if(this.data.loading||this.data.products.length>=this.data.total)return;this.setData({page:this.data.page+1});this.load(false);},
 open(e){v.navigate('/pages/product/index?id='+encodeURIComponent(e.currentTarget.dataset.id));},retry(){this.init();},
 onShareAppMessage(){return{title:'澧沄臻品商城 · 好物精选',path:'/pages/mall/index'};}
});
