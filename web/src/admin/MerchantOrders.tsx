import {useState} from 'react';
import {api} from '../api';
import {AsyncState,Badge,Card,date,FieldSpec,GridTable,ModalBox,money,Notice,OrderDetail,Pager,query,RecordForm,Row,rows,useLoad} from './common';

export default function MerchantOrders(){
  const [status,setStatus]=useState(''),[page,setPage]=useState(1),[detail,setDetail]=useState<Row|null>(null),[ship,setShip]=useState<Row|null>(null),[communityChoice,setCommunityChoice]=useState(false),[notice,setNotice]=useState('');
  const r=useLoad(`/merchant/orders?${query({status,page,page_size:20})}`);
  const community=ship&&(['water','gift'].includes(ship.kind)||communityChoice);
  const fields:FieldSpec[]=community?[{key:'confirm_handoff',label:'我已核对实物并交付社区配送',type:'checkbox',required:true}]:[{key:'carrier_code',label:'承运商代码',required:true,placeholder:'例如 SF / YD / ZTO'},{key:'tracking_no',label:'实际快递单号',required:true,placeholder:'填写承运商提供的真实单号'}];
  return <><Card title="订单发货" description="商品录入实际承运信息；桶装水与赠水交付社区配送。"><Notice text={notice} kind="success"/>
    <div className="am-toolbar"><select aria-label="订单状态" value={status} onChange={e=>{setStatus(e.target.value);setPage(1);}}><option value="">全部订单</option>{Object.entries({pending_payment:'待付款',paid:'待发货',shipped:'已发货',delivering:'配送中',delivered:'待确认收货',completed:'已完成',refund_pending:'售后中',refunded:'已退款'}).map(([key,label])=><option key={key} value={key}>{label}</option>)}</select><button className="am-button ghost" onClick={r.reload}>刷新订单</button></div>
    <AsyncState resource={r}><GridTable data={rows(r.data)} columns={[
      {key:'number',label:'订单',render:o=><><strong>{o.number||o.id}</strong><small>{date(o.created_at)}</small></>},
      {key:'kind',label:'类型',render:o=><Badge value={o.kind}/>},
      {key:'items',label:'商品',render:o=>(o.items||[]).map((i:Row)=>`${i.name} × ${i.quantity}`).join(' / ')},
      {key:'total_cents',label:'实付/应付',render:o=>money(o.total_cents)},
      {key:'status',label:'状态',render:o=><Badge value={o.status}/>},
      {key:'actions',label:'操作',render:o=><div className="am-actions"><button className="am-button ghost" onClick={()=>setDetail(o)}>详情</button>{o.status==='paid'&&o.kind!=='ticket'&&<button className="am-button" onClick={()=>{setCommunityChoice(['water','gift'].includes(o.kind));setShip(o);}}>{['water','gift'].includes(o.kind)?'交付社区配送':'登记发货'}</button>}</div>},
    ]}/><Pager page={page} total={r.data?.total??rows(r.data).length} onPage={setPage}/></AsyncState>
    </Card>{detail&&<ModalBox title="订单详情" onClose={()=>setDetail(null)} wide><OrderDetail order={detail}/></ModalBox>}
    {ship&&<RecordForm title={`${community?'交付社区配送':'发货'} · ${ship.number||ship.id}`} fields={fields} initial={{confirm_handoff:false}} extra={()=> <>{ship.store_id&&ship.kind==='goods'&&<label className="am-field" style={{marginTop:18}}><span>实际配送方式</span><select value={communityChoice?'community':'carrier'} onChange={event=>setCommunityChoice(event.target.value==='community')}><option value="carrier">承运商快递配送</option><option value="community">交付关联门店的社区配送</option></select></label>}{community&&<Notice text="请在已实际交付社区配送后确认。服务端会记录交接，配送员接单并送达后仍需用户确认收货。社区配送无需填写快递单号。" kind="info"/>}</>} onClose={()=>setShip(null)} onSubmit={async body=>{
      if(community&&!body.confirm_handoff)throw new Error('请先核对实际交接并勾选确认');
      const payload=community?{carrier_code:'community',tracking_no:''}:{carrier_code:body.carrier_code.trim(),tracking_no:body.tracking_no.trim()};
      if(!community&&(!payload.carrier_code||!payload.tracking_no))throw new Error('承运商与真实快递单号均不能为空');
      await api.post(`/merchant/orders/${ship.id}/ship`,payload);r.reload();setNotice(community?'已记录社区配送交接，后续配送状态以实际接单与送达记录为准。':'实际发货信息已保存，物流查询以承运商返回为准。');
    }}/>}
  </>;
}
