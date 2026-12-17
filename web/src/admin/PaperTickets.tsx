import {useState} from 'react';
import {api} from '../api';
import {AsyncState,Badge,Card,date,errorText,FieldSpec,GridTable,Notice,Pager,query,RecordForm,Row,rows,useLoad} from './common';

/**
 * 纸质水票：平台按门店和桶装水商品生成整批水票（每张一个二维码和编号），打印后由门店线下发放；
 * 送水员或门店在小程序里扫码核销，一张票只能核销一次。这里负责生成、打印、查询、人工核销和作废。
 */
const roleNames: Record<string,string> = {admin:'管理员', store:'门店', rider:'送水员'};
const printUrl = (id: string, layout: 'ticket'|'label') => `/mall-api/admin/paper-tickets/batches/${encodeURIComponent(id)}/print?layout=${layout}`;

type Voiding = {kind: 'batch'|'ticket'; row: Row};

export default function PaperTickets() {
  const options = useLoad<Row>('/admin/paper-tickets/options');
  const [batchPage, setBatchPage] = useState(1);
  const batches = useLoad<Row>(`/admin/paper-tickets/batches?${query({page: batchPage, page_size: 20})}`);
  const [selected, setSelected] = useState<Row|null>(null);
  const [status, setStatus] = useState('');
  const [serial, setSerial] = useState(''), [search, setSearch] = useState('');
  const [ticketPage, setTicketPage] = useState(1);
  const tickets = useLoad<Row>(`/admin/paper-tickets?${query({batch_id: search ? '' : selected?.id, status: search ? '' : status, q: search, page: ticketPage, page_size: 50})}`);
  const [creating, setCreating] = useState(false), [voiding, setVoiding] = useState<Voiding|null>(null);
  const [notice, setNotice] = useState(''), [error, setError] = useState(''), [busy, setBusy] = useState(false);
  const qr = options.data?.qrcode || {};
  const reload = () => { batches.reload(); tickets.reload(); };

  const fields: FieldSpec[] = [
    {key:'store_id', label:'发放门店', type:'select', required:true, options:(options.data?.stores || []).map((s: Row) => ({value:s.id, label:`${s.city_name} · ${s.name}${s.community_name ? `（${s.community_name}）` : ''}`}))},
    {key:'product_id', label:'兑换商品（桶装水）', type:'select', required:true, options:(options.data?.products || []).map((p: Row) => ({value:p.id, label:`${p.name} · ${p.merchant_name}`}))},
    {key:'quantity', label:`生成张数（每批最多 ${options.data?.max_batch ?? 500} 张）`, type:'number', step:1, required:true, min:1, max:options.data?.max_batch ?? 500},
    {key:'hotline', label:'票面服务热线（选填）', placeholder:'例如 0744-1234567'},
    {key:'terms', label:'票面使用须知', type:'textarea', help:'每行一条，原样印在客户联上。请勿写“最终解释权归本公司所有”，该类条款被市场监管规定禁止。'},
    {key:'note', label:'内部备注（不打印）', type:'textarea'},
  ];

  // 2026-11-27: administrators no longer redeem paper tickets (by code or serial); stores and riders scan them.
  const exportBatch = async (row: Row) => {
    setError('');
    try { await api.download(`/admin/paper-tickets/batches/${encodeURIComponent(row.id)}/export.csv`, `纸质水票-${row.first_serial}-${row.last_serial}.csv`); }
    catch (e) { setError(errorText(e)); }
  };
  const pick = (row: Row|null) => { setSelected(row); setSearch(''); setSerial(''); setTicketPage(1); };

  return <>
    <Notice text={error}/><Notice text={notice} kind="success"/>
    <AsyncState resource={options}>
      {qr.warning && <Notice text={qr.warning}/>}
      {qr.hint && <Notice text={qr.hint} kind="info"/>}
    </AsyncState>
    <Card title="水票批次" description="按门店和桶装水商品生成水票，每张票有独立编号和二维码。打印后由门店线下发放，送水时扫码核销，一张只能用一次。"
      actions={<button className="am-button" disabled={options.loading || !!options.error} onClick={() => setCreating(true)}>＋ 生成一批水票</button>}>
      <AsyncState resource={batches}>
        <GridTable data={rows(batches.data)} empty="还没有生成纸质水票。点“生成一批水票”开始。" columns={[
          {key:'created_at', label:'生成时间', render:b => <>{date(b.created_at)}<small>{b.created_by_name || ''}</small></>},
          {key:'store_name', label:'门店 / 商品', render:b => <>{b.store_name}<small>{b.product_name}</small></>},
          {key:'first_serial', label:'编号范围', render:b => <>{b.first_serial}<small>至 {b.last_serial}</small></>},
          {key:'quantity', label:'使用情况', render:b => <>{b.quantity} 张<small>已核销 {b.redeemed_count} · 未使用 {b.issued_count}{b.void_count ? ` · 作废 ${b.void_count}` : ''}</small></>},
          {key:'actions', label:'操作', render:b => <div className="am-actions">
            <a className="am-button ghost" href={printUrl(b.id, 'ticket')} target="_blank" rel="noreferrer">打印水票</a>
            <a className="am-button ghost" href={printUrl(b.id, 'label')} target="_blank" rel="noreferrer">打印二维码标签</a>
            <button className="am-button ghost" onClick={() => void exportBatch(b)}>导出编号</button>
            <button className="am-button ghost" onClick={() => pick(b)}>查看明细</button>
            {b.issued_count > 0 && <button className="am-button danger" onClick={() => setVoiding({kind:'batch', row:b})}>作废未使用</button>}
          </div>},
        ]}/>
        <Pager page={batchPage} total={batches.data?.total ?? rows(batches.data).length} onPage={setBatchPage}/>
      </AsyncState>
    </Card>
    <Card title={selected ? `水票明细 · ${selected.first_serial} 至 ${selected.last_serial}` : '水票明细'} description="按编号查询单张水票的核销记录。水票只由门店或送水员扫码核销；二维码损坏的水票请作废，由门店另发一张。">
      <form className="am-toolbar" onSubmit={e => { e.preventDefault(); setSearch(serial.trim().toUpperCase()); setTicketPage(1); }}>
        <input aria-label="水票编号" placeholder="输入完整编号，如 TY00000012" value={serial} onChange={e => setSerial(e.target.value)}/>
        <button className="am-button ghost">查询编号</button>
        <select aria-label="水票状态" value={status} disabled={!!search} onChange={e => { setStatus(e.target.value); setTicketPage(1); }}>
          <option value="">全部状态</option><option value="issued">未使用</option><option value="redeemed">已核销</option><option value="void">已作废</option>
        </select>
        {(selected || search) && <button type="button" className="am-button ghost" onClick={() => pick(null)}>显示全部批次</button>}
      </form>
      <AsyncState resource={tickets}>
        <GridTable data={rows(tickets.data)} empty={search ? '没有这个编号的水票' : '暂无水票'} columns={[
          {key:'serial', label:'编号', render:t => <strong>{t.serial}</strong>},
          {key:'store_name', label:'门店 / 商品', render:t => <>{t.store_name}<small>{t.product_name}</small></>},
          {key:'status', label:'状态', render:t => <Badge value={t.status}/>},
          {key:'redeemed_at', label:'核销记录', render:t => t.status === 'redeemed' ? <>{date(t.redeemed_at)}<small>{roleNames[t.redeemed_by_role] || ''} {t.redeemed_by_name || ''}{t.redeem_note ? ` · ${t.redeem_note}` : ''}</small></> : t.status === 'void' ? <>{date(t.voided_at)}<small>{t.void_reason}</small></> : '—'},
          {key:'actions', label:'操作', render:t => t.status === 'issued' ? <div className="am-actions">
            <button className="am-button danger" onClick={() => setVoiding({kind:'ticket', row:t})}>作废</button>
          </div> : null},
        ]}/>
        <Pager page={ticketPage} pageSize={50} total={tickets.data?.total ?? rows(tickets.data).length} onPage={setTicketPage}/>
      </AsyncState>
    </Card>
    {creating && <RecordForm title="生成一批纸质水票" submit="生成水票" fields={fields}
      initial={{quantity:50, terms:options.data?.default_terms || '', hotline:'', note:''}}
      onClose={() => setCreating(false)}
      onSubmit={async v => {
        const created = await api.post<Row>('/admin/paper-tickets/batches', {store_id:v.store_id, product_id:v.product_id, quantity:v.quantity, hotline:v.hotline || '', terms:v.terms || '', note:v.note || ''});
        setNotice(`已生成 ${created.quantity} 张水票，编号 ${created.first_serial} 至 ${created.last_serial}。请在批次列表中点“打印水票”。`);
        setBatchPage(1); pick(created); batches.reload();
      }}/>}
    {voiding && <RecordForm title={voiding.kind === 'batch' ? `作废本批未使用水票 · ${voiding.row.first_serial} 至 ${voiding.row.last_serial}` : `作废水票 · ${voiding.row.serial}`}
      submit="确认作废" fields={[{key:'reason', label:'作废原因', type:'textarea', required:true, help:'作废后这些水票扫码会被拒绝，并显示此原因。已核销的水票不受影响。'}]}
      initial={{reason:''}} onClose={() => setVoiding(null)}
      onSubmit={async v => {
        const reason = String(v.reason || '').trim();
        if (reason.length < 2) throw new Error('请填写作废原因');
        if (voiding.kind === 'batch') {
          const out = await api.post<Row>(`/admin/paper-tickets/batches/${encodeURIComponent(voiding.row.id)}/void`, {reason});
          setNotice(`已作废 ${out.voided} 张未使用水票。`);
        } else {
          await api.post(`/admin/paper-tickets/${encodeURIComponent(voiding.row.id)}/void`, {reason});
          setNotice(`水票 ${voiding.row.serial} 已作废。`);
        }
        reload();
      }}/>}
  </>;
}
