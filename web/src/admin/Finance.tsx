import {useState} from 'react';
import {api} from '../api';
import {AsyncState,Badge,Card,date,GridTable,MediaUpload,Metrics,money,Notice,Pager,RecordForm,Row,rows,useLoad} from './common';

export default function Finance(){
  const [tab,setTab]=useState('settlements'),[page,setPage]=useState(1),[decision,setDecision]=useState<Row|null>(null),[manual,setManual]=useState<{kind:string;record:Row}|null>(null),[notice,setNotice]=useState('');
  const summary=useLoad('/admin/finance'),settlements=useLoad(`/admin/settlements?page=${page}&page_size=20`),ledgers=useLoad(`/admin/ledgers?page=${page}&page_size=20`),withdrawals=useLoad(`/admin/withdrawals?page=${page}&page_size=20`),compensations=useLoad('/admin/compensations');
  const reload=()=>{summary.reload();settlements.reload();ledgers.reload();withdrawals.reload();compensations.reload();};
  return <><Notice text={notice} kind="success"/><AsyncState resource={summary}><Metrics data={summary.data}/></AsyncState>
    <div className="am-tabbar">{[['settlements','订单分账'],['ledgers','资金账本'],['withdrawals','提现审核'],['compensations','赔偿款登记']].map(([key,name])=><button key={key} className={tab===key?'active':''} onClick={()=>{setTab(key);setPage(1);}}>{name}</button>)}</div>
    {tab==='settlements'?<Card title="逐单分账与冲正" description="每订单只有一份结算记录，退款按原分配冲正。"><AsyncState resource={settlements}><GridTable data={rows(settlements.data)} columns={[
      {key:'order_id',label:'订单'},{key:'total_cents',label:'结算总额',render:r=>money(r.total_cents)},
      {key:'allocations',label:'收款主体与分配',render:r=><div>{(Array.isArray(r.allocations)?r.allocations:[]).map((a:any,i:number)=><small key={i}>{Array.isArray(a)?`${a[0]} · ${a[1]}  ${money(a[2])}`:`${a.owner_type} · ${a.owner_id}  ${money(a.amount_cents)}`}</small>)}</div>},
      {key:'reversed',label:'冲正',render:r=><Badge value={r.reversed?'refunded':'completed'}/>},{key:'created_at',label:'记账时间',render:r=>date(r.created_at)} ]}/><Pager page={page} total={settlements.data?.total??rows(settlements.data).length} onPage={setPage}/></AsyncState></Card>
    :tab==='ledgers'?<Card title="实际账户流水" description="平台账本按记账主体逐笔列示，实际支付凭证另行留存。"><AsyncState resource={ledgers}><GridTable data={rows(ledgers.data)} columns={[
      {key:'owner_type',label:'账户类型',render:r=><Badge value={r.owner_type}/>},{key:'owner_id',label:'账户主体'},{key:'order_id',label:'关联订单'},{key:'kind',label:'记账类型',render:r=><Badge value={r.kind}/>},{key:'amount_cents',label:'变动额',render:r=>money(r.amount_cents)},{key:'note',label:'说明'},{key:'created_at',label:'时间',render:r=>date(r.created_at)} ]}/><Pager page={page} total={ledgers.data?.total??rows(ledgers.data).length} onPage={setPage}/></AsyncState></Card>
    :tab==='withdrawals'?<Card title="提现审批与实际出款" description="批准后仍等待支付处理。人工登记必须先实际出款，再上传真实凭证并据实确认。"><AsyncState resource={withdrawals}><GridTable data={rows(withdrawals.data)} columns={[
      {key:'owner_type',label:'类型',render:r=><Badge value={r.owner_type}/>},{key:'owner_id',label:'账户'},{key:'amount_cents',label:'提现额',render:r=>money(r.amount_cents)},{key:'status',label:'状态',render:r=><Badge value={r.status}/>},{key:'created_at',label:'提交时间',render:r=>date(r.created_at)},{key:'note',label:'审核意见'},
      {key:'actions',label:'操作',render:r=>r.status==='requested'?<button className="am-button" onClick={()=>setDecision(r)}>审核</button>:r.status==='approved'?<button className="am-button ghost" onClick={()=>setManual({kind:'withdrawals',record:r})}>登记实际出款</button>:null} ]}/><Pager page={page} total={withdrawals.data?.total??rows(withdrawals.data).length} onPage={setPage}/></AsyncState></Card>
    :<Card title="假货赔偿款的实际支付登记" description="先完成原实付退款，再处理另行批准的赔偿款。此处记录真实线下打款凭证。"><AsyncState resource={compensations}><GridTable data={rows(compensations.data)} columns={[
      {key:'order_id',label:'订单'},{key:'reason',label:'申请原因'},{key:'amount_cents',label:'批准赔偿额',render:r=>money(r.amount_cents)},{key:'status',label:'支付状态',render:r=><Badge value={r.status}/>},{key:'created_at',label:'建立时间',render:r=>date(r.created_at)},
      {key:'actions',label:'核验',render:r=>r.status==='pending_payment'?<button className="am-button ghost" onClick={()=>setManual({kind:'compensations',record:r})}>登记实际赔付款</button>:null}]}/></AsyncState></Card>}
    {decision&&<RecordForm title={`提现审核 · ${money(decision.amount_cents)}`} fields={[{key:'approve',label:'批准申请并进入支付处理',type:'checkbox'},{key:'note',label:'审核意见',type:'textarea',required:true}]} initial={{approve:true,note:''}} onClose={()=>setDecision(null)} onSubmit={async body=>{await api.post(`/admin/withdrawals/${decision.id}/decision`,body);reload();setNotice('提现审批结果已保存。批准不表示到账，请核对实际支付处理结果。');}}/>}
    {manual&&<RecordForm title={`核对真实${manual.kind==='withdrawals'?'提现出款':'赔偿付款'} · ${money(manual.record.amount_cents)}`} initial={{reference:'',note:'',confirm_manual:false,proof:[]}} extraKeys={['proof']} fields={[
      {key:'reference',label:'真实银行 / 支付机构交易流水号',required:true,help:'每个支付流水号仅可登记一次，请核对收款人、金额与支付完成状态。'},
      {key:'note',label:'实际出款核验说明（至少5字）',type:'textarea',required:true},
      {key:'confirm_manual',label:'我已核对实际出款及收款信息，凭证与本笔金额一致',type:'checkbox',required:true},
    ]} extra={(values,setValues)=><><Notice text="此操作只登记管理员核对的真实付款，不会代替银行或支付机构转账。尚未实际出款时请关闭本表单。" kind="info"/><MediaUpload kind="license" label="上传实际付款凭证" values={values.proof||[]} onChange={proof=>setValues(previous=>({...previous,proof}))}/></>} onClose={()=>setManual(null)} onSubmit={async body=>{
      if(!body.confirm_manual)throw new Error('请先据实核对付款并勾选确认');
      if(!body.proof?.length)throw new Error('必须上传实际付款凭证');
      if(body.note?.trim().length<5)throw new Error('请填写至少5字的实际付款核验说明');
      await api.post(`/admin/${manual.kind}/${manual.record.id}/manual-payment`,{reference:body.reference.trim(),proof_media_id:body.proof[0].id,note:body.note.trim(),confirm_manual:true});
      reload();setNotice('实际付款凭证已留存，账务已按管理员核验结果登记。');
    }}/>}
  </>;
}
