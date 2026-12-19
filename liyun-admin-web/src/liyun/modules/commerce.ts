import type { Action, Field, ModuleGroup, Resource, Values } from '../model.ts'
import { cities, mockDate, pick, productNames, staffNames } from '../model.ts'

const text = (key: string, label: string, required = true): Field => ({ key, label, required })
const choice = (key: string, label: string, options: string[], required = true): Field => ({ key, label, type: 'select', options, required })
const notes = (key: string, label: string, required = false): Field => ({ key, label, type: 'textarea', table: false, required })
const numeric = (key: string, label: string, currency = false, min = 0): Field => ({ key, label, type: currency ? 'currency' : 'number', min, required: true })
const date = (key: string, label: string): Field => ({ key, label, type: 'date', required: true })
const reference = (key: string, label: string, relation: string): Field => ({ key, label, type: 'relation', relation, required: true })
const frozen = (key: string, label: string, currency = false): Field => ({ key, label, type: currency ? 'currency' : 'text', readonly: true })
const channels = ['微信支付', '支付宝支付']
const categories = ['地方茶饮', '山野土蜂蜜', '土家腊味', '山珍干货', '社区饮水', '农副产品']
const dates = (i: number) => mockDate(i)
const money = (value: number) => Math.round(value * 100)
const yuan = (cents: number) => cents / 100
const value = (obj: Values, key: string) => String(obj[key] ?? '')
const transfer = (slug: string, label: string, from: string[], status: string, message?: string): Action => ({
  label, from, confirm: message, run(row, _, ctx) { ctx.update(slug, row.id, { status }) }
})
const launch = (slug: string, active = '已上架'): Action[] => [
  transfer(slug, '提交审核', ['草稿', '已驳回'], '待审核'),
  transfer(slug, '审核通过', ['待审核'], '待发布'),
  { label: '驳回', from: ['待审核'], fields: [notes('reason', '驳回原因', true)], run(row, input, ctx) {
    ctx.update(slug, row.id, { status: '已驳回', reason: input.reason })
  } },
  transfer(slug, '发布', ['待发布', '已下架'], active),
  transfer(slug, '下架', [active], '已下架')
]
const publishStates = ['草稿', '待审核', '待发布', '已上架', '已驳回', '已下架']
const includedCities = { ...choice('city', '服务城市', [...cities]) }
const product: Resource = {
  slug: 'mall-products', title: '商品与 SKU', titleLabel: '商品名称', description: '维护土特产和饮水商品的规格、零售价、库存、销售城市与上架审核。',
  statuses: publishStates,
  fields: [
    text('sku', 'SKU 编码'), choice('category', '商品类目', categories), text('spec', '商品规格'),
    numeric('price', '零售价', true, .01), numeric('available', '可售量'), includedCities,
    text('merchant', '供货商家'), notes('summary', '商品说明'), notes('reason', '审核意见')
  ],
  seed: i => ({
    title: pick(productNames, i) + ' · ' + ['标准装','组合装','家庭装'][Math.floor((i - 1) / 8) % 3] + ' ' + i,
    sku: 'LY-SKU-' + String(i).padStart(5, '0'), category: pick(categories, i),
    spec: pick(['100g', '500g', '400g', '150g', '15L × 1桶', '12.5L × 1桶', '520mL × 24瓶'], i),
    price: 26 + (i * 13 % 160) + .9, available: 50 + i * 3, city: pick(cities, i),
    merchant: pick(['武陵山茶合作社','澧水蜂业','天源森泉','土家山货商行'], i),
    status: i <= 60 ? '已上架' : pick(publishStates, i), summary: '按订单规格拣货，发出前核对包装和批次。'
  }),
  validate(values, ctx, previous) {
    if (!Number.isInteger(Number(values.available))) throw new Error('可售量必须为整数')
    if (ctx.rows('mall-products').some(row => row.id !== previous?.id && row.sku === values.sku)) throw new Error('SKU 编码已存在')
  },
  actions: [...launch('mall-products'), {
    label: '调整库存', fields: [{ ...numeric('delta', '调整数量'), min: -10000, help: '负数为减少。' }, notes('reason', '调整原因', true)],
    run(row, input, ctx) {
      const delta = Number(input.delta)
      const next = Number(row.available) + delta
      if (!Number.isInteger(delta) || delta === 0 || next < 0) throw new Error('调整量必须为非零整数，且调整后库存不能小于 0')
      ctx.update('mall-products', row.id, { available: next, reason: input.reason })
    }
  }]
}

const orderStatuses = ['待支付', '待发货', '配送中', '已签收', '已完成', '已取消']
const fullyRefunded = (sale: Values) =>
  money(Number(sale.amount || 0)) > 0 && money(Number(sale.refunded || 0)) >= money(Number(sale.amount))

const order: Resource = {
  slug: 'mall-orders', title: '商城订单', titleLabel: '订单编号', description: '处理订单、付款、快递发货、同城配送与签收。订单金额和商品规格在付款时锁定。',
  statuses: [...orderStatuses, '已退款'], hideDelete: true, hideEdit: true, report: true,
  fields: [
    reference('product', '购买商品', 'mall-products'), numeric('quantity', '购买数量', false, 1), frozen('amount', '实付商品金额', true),
    includedCities, text('customer', '收货人'), text('address', '配送地址'),
    choice('delivery', '履约方式', ['快递', '同城配送']), frozen('channel', '付款方式'),
    frozen('refunded', '累计退款', true), frozen('skuSnapshot', '成交规格'),
    frozen('paidAt', '付款时间'), text('carrier', '承运方', false), text('tracking', '运单编号', false),
    frozen('deliveryNo', '配送单号'), frozen('signedAt', '首次有效签收时间'), notes('note', '订单备注')
  ],
  seed(i) {
    const p = product.seed!(i)
    const quantity = 1 + i % 4
    const status = pick(orderStatuses, i)
    return {
      title: 'LYSO-202612-' + String(i).padStart(5, '0'), product: 'mall-products-' + i, quantity,
      city: pick(cities, i), customer: pick(staffNames, i), address: pick(cities, i) + ' 澧水社区 ' + (10+i) + ' 号',
      delivery: i % 2 ? '快递' : '同城配送', amount: yuan(money(Number(p.price) * quantity)),
      refunded: 0, channel: status === '待支付' || status === '已取消' ? '' : pick(channels, i),
      skuSnapshot: value(p, 'spec'), paidAt: status === '待支付' || status === '已取消' ? '' : dates(i),
      carrier: status === '配送中' && i % 2 ? '顺丰速运' : '', tracking: status === '配送中' && i % 2 ? 'LY' + (50500000+i) : '',
      signedAt: ['已签收', '已完成'].includes(status) ? dates(i) + 'T14:20:00' : '', status
    }
  },
  validate(values, ctx) {
    const goods = ctx.find('mall-products', value(values, 'product'))
    if (!goods || goods.status !== '已上架') throw new Error('请选择已上架商品')
    const quantity = Number(values.quantity)
    if (!Number.isInteger(quantity) || quantity > Number(goods.available)) throw new Error('购买数量无效或库存不足')
    if (goods.city && goods.city !== values.city) throw new Error('商品仅支持设置的销售城市')
  },
  actions: [
    { label: '模拟收款', from: ['待支付'], fields: [{ ...choice('channel', '付款方式', channels), default: channels[0] }],
      run(row, input, ctx) {
        const goods = ctx.find('mall-products', value(row, 'product'))
        const quantity = Number(row.quantity)
        if (!goods || goods.status !== '已上架' || !Number.isInteger(quantity) || quantity < 1 || Number(goods.available) < quantity) throw new Error('商品不可售或库存不足')
        if (goods.city && goods.city !== row.city) throw new Error('当前城市超出商品销售范围')
        const total = yuan(money(Number(goods.price) * quantity))
        ctx.update('mall-products', goods.id, { available: Number(goods.available) - quantity })
        ctx.update('mall-orders', row.id, { status: '待发货', amount: total, skuSnapshot: goods.spec, channel: input.channel, paidAt: ctx.now })
        ctx.create('mall-payments', { title: '收款-' + row.title, order: row.id, channel: input.channel, amount: total, city: row.city, status: '支付成功', paidAt: ctx.now, reference: 'PAY-' + row.id })
      }
    },
    transfer('mall-orders', '取消订单', ['待支付'], '已取消', '取消后将关闭此笔待支付订单。'),
    { label: '录入快递单', from: ['待发货'], fields: [text('carrier', '承运方'), text('tracking', '运单编号')],
      run(row, input, ctx) {
        if (fullyRefunded(row)) throw new Error('已全额退款，不能发货')
        if (row.delivery !== '快递') throw new Error('此单需走同城配送')
        ctx.update('mall-orders', row.id, { status: '配送中', carrier: input.carrier, tracking: input.tracking })
      }
    },
    { label: '推送同城配送', from: ['待发货'], fields: [{ ...text('slot', '配送时段'), default: '09:00–12:00' }],
      run(row, input, ctx) {
        if (fullyRefunded(row)) throw new Error('已全额退款，不能推送配送')
        if (row.delivery !== '同城配送') throw new Error('此单办理快递发货')
        if (ctx.rows('delivery-jobs').some(job => job.orderId === row.id)) throw new Error('该订单已进入配送流程')
        const goods = ctx.find('mall-products', value(row, 'product'))
        const job = ctx.create('delivery-jobs', {
          title: '配送-' + row.title, orderId: row.id, city: row.city, product: goods?.title || value(row, 'product'),
          quantity: row.quantity, customer: row.customer, address: row.address, slot: input.slot,
          charge: '平台已支付', amount: row.amount, exceptionState: '无异常', status: '已下单'
        })
        ctx.update('mall-orders', row.id, { status: '配送中', deliveryNo: job.id })
      }
    },
    { label: '确认签收', from: ['配送中'], fields: [text('signedProof', '签收凭据编号')],
      run(row, input, ctx) {
        if (row.deliveryNo) {
          const job = ctx.find('delivery-jobs', value(row, 'deliveryNo'))
          if (!job || !/已完成|已签收|待结算|已结算|已归档/.test(job.status)) throw new Error('请先完成配送签收')
        }
        ctx.update('mall-orders', row.id, { status: '已签收', signedAt: row.signedAt || ctx.now, note: '签收凭据 ' + input.signedProof })
      }
    },
    transfer('mall-orders', '关闭履约', ['已签收'], '已完成')
  ]
}
const payments: Resource = {
  slug: 'mall-payments', title: '支付与回单', titleLabel: '支付流水', hideCreate: true, hideEdit: true, hideDelete: true, report: true,
  statuses: ['支付成功', '对账完成', '待复核', '已失败'],
  fields: [reference('order', '关联订单', 'mall-orders'), choice('channel', '支付方式', channels), numeric('amount', '金额', true), includedCities, text('reference', '通道回单'), text('paidAt', '付款时间'), notes('note', '异常说明')],
  seed: i => ({ title: 'LYPAY-202612-' + i, order: 'mall-orders-' + i, channel: pick(channels, i), amount: order.seed!(i).amount, city: pick(cities, i), reference: 'MCK-' + (800500+i), paidAt: dates(i) + ' 11:36', status: pick(['支付成功','对账完成','待复核','支付成功'], i) }),
  actions: [transfer('mall-payments', '确认对账', ['支付成功','待复核'], '对账完成'), { label: '提请复核', from: ['支付成功'], fields: [notes('note', '异常说明', true)], run(row, input, ctx) { ctx.update('mall-payments', row.id, { status: '待复核', note: input.note }) } }]
}
const refunds: Resource = {
  slug: 'mall-refunds', title: '退货退款与售后', titleLabel: '售后单号', description: '按订单实付余额核退款。仅退回验收合格的商品，并追踪仲裁和退款回单。',
  statuses: ['待审核', '待退货', '待退款', '已退款', '驳回', '平台仲裁', '待补发', '补发中', '已补发'], hideDelete: true, hideEdit: true, report: true,
  fields: [reference('order', '关联订单', 'mall-orders'), includedCities, choice('type', '售后类型', ['仅退款','退货退款','补发']), { ...numeric('amount', '退款金额（补发为零）', true), default: 0 }, numeric('quantity', '售后数量', false, 1), notes('reason', '客户说明', true), notes('decision', '审核记录'), frozen('refundNumber', '退款回单'),
    frozen('replacementCarrier', '补发承运方'), frozen('replacementTracking', '补发运单'), frozen('replacementReceipt', '补发签收凭证')],
  seed: i => ({ title: 'LYAF-202612-' + i, order:'mall-orders-' + i, city:pick(cities,i), type:pick(['仅退款','退货退款','补发'],i), amount: i % 3 === 0 ? 0 : Math.min(25, Number(order.seed!(i).amount)), quantity: 1, reason: pick(['包装破损，申请核实','规格与订单不符','商家协商退差价'],i), status:pick(['待审核','待退货','待补发','已退款','平台仲裁','驳回'],i) }),
  validate(values, ctx, before) {
    const sale = ctx.find('mall-orders', value(values, 'order'))
    if (!sale?.channel) throw new Error('仅已付款订单可申请售后')
    if (fullyRefunded(sale)) throw new Error('原订单已全额退款')
    if (values.type === '补发') values.amount = 0
    else if (money(Number(values.amount)) <= 0 || money(Number(values.amount)) > money(Number(sale.amount)) - money(Number(sale.refunded || 0)))
      throw new Error('请输入正数且不超过可退余额的退款金额')
    if (!Number.isInteger(Number(values.quantity)) || Number(values.quantity) > Number(sale.quantity)) throw new Error('售后数量超出原订单')
    if (ctx.rows('mall-refunds').some(row => row.id !== before?.id && row.order === sale.id && ['待审核','待退货','待退款','平台仲裁','待补发','补发中'].includes(row.status))) throw new Error('该订单已有进行中的售后单')
  },
  actions: [
    { label: '同意售后', from: ['待审核','平台仲裁'], fields: [notes('decision', '处理依据', true)], run(row, input, ctx) {
      ctx.update('mall-refunds', row.id, { status: row.type === '补发' ? '待补发' : row.type === '退货退款' ? '待退货' : '待退款', decision: input.decision })
    }},
    { label: '驳回申请', from: ['待审核','平台仲裁'], fields: [notes('decision', '驳回原因', true)], run(row, input, ctx) {
      ctx.update('mall-refunds', row.id, { status: '驳回', decision: input.decision })
    }},
    transfer('mall-refunds','提交仲裁',['待审核','驳回'],'平台仲裁'),
    { label: '验收退货', from: ['待退货'], fields:[{key:'reusable',label:'退回库存',type:'switch',default:false},notes('decision','验收结果',true)],
      run(row, input, ctx) {
        const sale = ctx.find('mall-orders', value(row,'order'))
        const goods = sale && ctx.find('mall-products', value(sale,'product'))
        if (input.reusable && goods && sale) {
          const total = ctx.rows('mall-refunds').filter(r => r.order === sale.id && r.restocked === true).reduce((n,r)=>n+Number(r.quantity),0)
          if (total + Number(row.quantity) > Number(sale.quantity)) throw new Error('累计退回库存数量超过购买量')
          ctx.update('mall-products', goods.id, { available: Number(goods.available) + Number(row.quantity) })
        }
        ctx.update('mall-refunds', row.id, { status:'待退款', decision:input.decision, restocked: Boolean(input.reusable) })
      }
    },
    { label: '登记补发', from: ['待补发', '待退款'], available: row => row.type === '补发', fields: [text('replacementCarrier', '补发承运方'), text('replacementTracking', '补发运单')],
      run(row, input, ctx) {
        const sale = ctx.find('mall-orders', value(row, 'order'))
        if (row.type !== '补发' || !sale?.channel || fullyRefunded(sale)) throw new Error('仅未全额退款的已付补发申请可登记补发')
        const goods = ctx.find('mall-products', value(sale, 'product'))
        const count = Number(row.quantity)
        if (!goods || !Number.isInteger(count) || count < 1 || count > Number(sale.quantity) || count > Number(goods.available))
          throw new Error('请核对补发数量和库存')
        ctx.update('mall-products', goods.id, { available: Number(goods.available) - count })
        ctx.update('mall-refunds', row.id, { status: '补发中', amount: 0, replacementCarrier: input.replacementCarrier,
          replacementTracking: input.replacementTracking })
      }
    },
    { label: '确认补发签收', from: ['补发中'], fields: [text('replacementReceipt', '补发签收凭证')],
      run(row, input, ctx) {
        ctx.update('mall-refunds', row.id, { status: '已补发', replacementReceipt: input.replacementReceipt })
      }
    },
    { label: '模拟退款', from: ['待退款'], available: row => row.type !== '补发', confirm:'将按订单支付方式登记模拟退款回单。', run(row, _, ctx) {
      const sale = ctx.find('mall-orders', value(row,'order'))
      if (row.type === '补发') throw new Error('补发单不能办理退款，请登记补发')
      const amount = money(Number(row.amount))
      if (!sale?.channel || amount <= 0 || money(Number(sale.refunded || 0)) + amount > money(Number(sale.amount))) throw new Error('原订单未支付或可退余额不足')
      const refunded = money(Number(sale.refunded || 0)) + amount
      const close = sale.status === '待发货' && refunded === money(Number(sale.amount))
      if (close) {
        const goods = ctx.find('mall-products', value(sale, 'product'))
        if (!goods) throw new Error('未找到原商品，请核对退款库存')
        const restored = ctx.rows('mall-refunds').filter(r => r.order === sale.id && r.restocked === true)
          .reduce((sum, r) => sum + Number(r.quantity), 0)
        ctx.update('mall-products', goods.id, { available: Number(goods.available) + Math.max(0, Number(sale.quantity) - restored) })
      }
      ctx.update('mall-orders', sale.id, { refunded: yuan(refunded), ...(close ? { status: '已退款' } : {}) })
      ctx.update('mall-refunds', row.id, { status:'已退款', refundNumber:'REF-' + row.id })
    }}
  ]
}

const editorial = (slug: string, title: string, names: string[], fields: Field[], seed: (i: number) => Values, report = false): Resource => ({
  slug, title, statuses: publishStates, fields: [...fields, notes('reason','处理记录')], report,
  seed: i => ({ title: pick(names,i) + ' · ' + String(i).padStart(3,'0'), ...seed(i), status: pick(publishStates,i) }),
  actions: launch(slug)
})
const categoryResource: Resource = {
  slug:'mall-categories', title:'类目与属性', titleLabel:'类目名称', statuses:['启用','停用'], fields:[text('parent','所属一级类目'),text('attribute','关键属性'),numeric('sort','排序'),notes('notes','商品审核要求')],
  seed:i=>({title:pick(categories,i)+' / '+pick(['原味','家庭装','礼盒','便携','特选'],i)+' '+i,parent:pick(categories,i),attribute:pick(['净含量','产地','容量','保质期'],i),sort:i,status:i%9?'启用':'停用'}),
  actions:[transfer('mall-categories','停用',['启用'],'停用'),transfer('mall-categories','启用',['停用'],'启用')]
}
const inventory: Resource = {
  slug:'mall-reviews', title:'商品评价与内容审核', titleLabel:'评价摘要', statuses:['待审核','已公开','已隐藏'], fields:[reference('product','商品','mall-products'),text('author','购买用户'),{...numeric('stars','评分',false,1),max:5},date('reviewed','评价日期'),notes('content','评价内容',true),notes('reply','商家回复')],
  seed:i=>({title:pick(['包装完整，发货及时','规格符合预期','送达前有电话通知','希望增加小包装'],i)+' '+i,product:'mall-products-'+i,author:pick(staffNames,i),stars:2+i%4,reviewed:dates(i),content:'商品收到，已核对规格和包装。',status:pick(['已公开','已公开','待审核','已隐藏'],i)}),
  actions:[
    transfer('mall-reviews','公开评价',['待审核','已隐藏'],'已公开'),
    transfer('mall-reviews','隐藏评价',['待审核','已公开'],'已隐藏'),
    { label:'回复评价',from:['已公开'],fields:[notes('reply','回复内容',true)],run(row,input,ctx){ctx.update('mall-reviews',row.id,{reply:input.reply})} }
  ]
}
const service: Resource = {
  slug:'mall-support',title:'客服与投诉',titleLabel:'工单主题',statuses:['待分配','处理中','待回访','已结案'],fields:[reference('order','关联订单','mall-orders'),includedCities,choice('kind','问题类别',['物流','票务','货品','支付','会员']),text('handler','负责人',false),date('opened','登记日期'),notes('content','问题说明',true),notes('reply','处理意见')],
  seed:i=>({title:pick(['配送改约','核销失败','包装破损','支付对账咨询'],i)+' '+i,order:'mall-orders-'+i,city:pick(cities,i),kind:pick(['物流','票务','货品','支付','会员'],i),handler:pick(staffNames,i),opened:dates(i),content:'回访客户确认订单及服务范围。',status:pick(['待分配','处理中','待回访','已结案'],i)}),
  actions:[{label:'分派工单',from:['待分配'],fields:[choice('handler','客服人员',[...staffNames])],run(r,v,c){c.update('mall-support',r.id,{handler:v.handler,status:'处理中'})}},{label:'回复并安排回访',from:['处理中'],fields:[notes('reply','处理意见',true)],run(r,v,c){c.update('mall-support',r.id,{reply:v.reply,status:'待回访'})}},transfer('mall-support','确认结案',['待回访'],'已结案')]
}
const members: Resource = {
  slug:'mall-members',title:'客户与会员',titleLabel:'会员昵称',statuses:['正常','冻结','注销'],fields:[text('phone','联系方式'),includedCities,choice('tier','会员等级',['普通','清泉','山泉','臻享']),numeric('points','积分'),numeric('growth','成长值'),date('joined','注册日期'),notes('note','备注')],
  seed:i=>({title:pick(staffNames,i)+' '+i,phone:'139****'+String(1000+i),city:pick(cities,i),tier:pick(['普通','清泉','山泉','臻享'],i),points:100+i*12,growth:200+i*9,joined:dates(i),status:i%17?'正常':'冻结'}),
  actions:[{label:'调整积分',from:['正常'],fields:[{...numeric('delta','变动积分'),min:-20000},notes('note','变更原因',true)],run(row,input,ctx){const delta=Number(input.delta),next=Number(row.points)+delta;if(!Number.isInteger(delta)||next<0||!delta)throw new Error('请填写非零整数，且积分不能为负数');ctx.update('mall-members',row.id,{points:next,note:input.note});ctx.create('mall-points',{title:'积分调整-'+row.title,member:row.id,delta,reason:input.note,status:'已入账'})}},transfer('mall-members','冻结会员',['正常'],'冻结'),transfer('mall-members','解除冻结',['冻结'],'正常')]
}
const points: Resource = {
  slug:'mall-points',title:'积分与成长流水',hideCreate:true,hideEdit:true,hideDelete:true,statuses:['已入账','已冲正'],fields:[reference('member','会员','mall-members'),{...numeric('delta','积分变化'),min:-20000},text('reason','来源'),date('eventAt','记账日期')],seed:i=>({title:'积分流水 '+i,member:'mall-members-'+i,delta:i%3?i*4:-i,reason:pick(['购物奖励','积分兑换','余额成长'],i),eventAt:dates(i),status:'已入账'}),
  actions:[{label:'冲正积分',from:['已入账'],fields:[text('reversal','冲正依据')],run(row,input,ctx){const member=ctx.find('mall-members',String(row.member));const points=Number(member?.points)-Number(row.delta);if(!member||points<0)throw new Error('该会员积分不足，不能冲正');ctx.update('mall-members',member.id,{points});ctx.update('mall-points',row.id,{status:'已冲正',reason:input.reversal})}}]
}
const coupons: Resource = {
  slug:'mall-coupons',title:'优惠券管理',titleLabel:'优惠券名称',statuses:['草稿','可领取','已停发','已到期'],fields:[numeric('discount','优惠金额',true,.01),numeric('minimum','满额门槛',true),numeric('quota','发放上限',false,1),frozen('issued','已发放张数'),date('start','开始日期'),date('expiry','结束日期'),includedCities],
  seed:i=>({title:'商城满额券 '+i,discount:5+i%20,minimum:49+i%8*10,quota:120+i,issued:i%43,start:'2026-11-01',expiry:'2027-01-31',city:pick(cities,i),status:pick(['草稿','可领取','已停发','可领取'],i)}),
  validate(v){if(String(v.start)>String(v.expiry))throw new Error('结束日期不能早于开始日期');if(Number(v.minimum)>0&&Number(v.discount)>=Number(v.minimum))throw new Error('优惠金额应小于满额门槛')},
  actions:[
    transfer('mall-coupons','开放领取',['草稿','已停发'],'可领取'),
    transfer('mall-coupons','停止发放',['可领取'],'已停发'),
    {label:'定向发券',from:['可领取'],fields:[reference('member','指定会员','mall-members')],run(row,input,ctx){
      const member=ctx.find('mall-members',String(input.member));const count=Number(row.issued || 0);
      if(!member||member.status!=='正常'||member.city!==row.city)throw new Error('请选择该城市的有效会员');
      if(count>=Number(row.quota)||ctx.now.slice(0,10)<String(row.start)||ctx.now.slice(0,10)>String(row.expiry))throw new Error('活动未生效、已到期或库存不足');
      if(ctx.rows('mall-coupon-records').some(r=>r.coupon===row.id&&r.member===member.id))throw new Error('该会员已领取此券');
      ctx.update('mall-coupons',row.id,{issued:count+1});
      ctx.create('mall-coupon-records',{title:row.title,member:member.id,coupon:row.id,city:row.city,expiry:row.expiry,status:'可使用'});
    }}
  ]
}
const couponRecords: Resource = {
  slug:'mall-coupon-records',title:'领券与使用记录',statuses:['可使用','已核销','已作废'],hideCreate:true,hideEdit:true,hideDelete:true,fields:[reference('coupon','活动优惠券','mall-coupons'),reference('member','领取会员','mall-members'),includedCities,date('expiry','有效期'),reference('order','使用订单','mall-orders')],seed:i=>({title:'领券记录 '+i,coupon:'mall-coupons-'+i,member:'mall-members-'+i,city:pick(cities,i),expiry:'2027-01-31',status:i%5?'可使用':'已核销'}),
  actions:[{label:'登记使用',from:['可使用'],fields:[reference('order','关联订单','mall-orders')],run(row,input,ctx){const sale=ctx.find('mall-orders',String(input.order));const coupon=ctx.find('mall-coupons',String(row.coupon));if(!sale?.channel||!coupon||sale.city!==row.city||Number(sale.amount)<Number(coupon.minimum)||ctx.now.slice(0,10)>String(row.expiry))throw new Error('此订单不满足优惠券条件');if(ctx.rows('mall-coupon-records').some(item=>item.order===sale.id&&item.status==='已核销'))throw new Error('此订单已登记优惠券');ctx.update('mall-coupon-records',row.id,{order:sale.id,status:'已核销'})}},transfer('mall-coupon-records','作废',['可使用'],'已作废')]
}
export const commerce: ModuleGroup[] = [
  { key:'catalog',title:'商品与内容',icon:'shop',resources:[
    product,categoryResource,inventory,
    editorial('mall-banners','首页轮播',['山里好茶','家庭便捷订水','张家界伴手礼'],[includedCities,text('placement','展示位置'),numeric('sort','排序'),text('target','跳转页面'),date('start','发布时间')],i=>({city:pick(cities,i),placement:'商城首页',sort:i,target:'/mall/category/'+i,start:dates(i)})),
    editorial('mall-news','商城资讯与公告',['新店入驻','供水服务通知','地方特产推荐'],[includedCities,text('editor','发布人'),choice('category','内容分类',['新闻','活动','公告']),date('start','发布日'),notes('content','正文',true)],i=>({city:pick(cities,i),editor:pick(staffNames,i),category:pick(['新闻','活动','公告'],i),start:dates(i),content:'服务门店、活动日期与履约安排详见本页。'}))
  ]},
  { key:'trade',title:'交易与售后',icon:'box',resources:[
    order,payments,refunds,service,
    {slug:'mall-trade-report',title:'经营统计',report:true,hideCreate:true,hideDelete:true,hideEdit:true,statuses:['正常','待对账'],fields:[includedCities,date('period','统计日'),numeric('sales','成交额',true),numeric('orders','有效订单'),numeric('members','活跃会员'),numeric('refunds','退款额',true)],seed:i=>({title:'城市经营日报 '+i,city:pick(cities,i),period:dates(i),sales:18900+i*740,orders:25+i*3,members:112+i*4,refunds:90+i*13,status:i%8?'正常':'待对账'})}
  ]},
  { key:'member',title:'会员与营销',icon:'user',resources:[
    members,points,coupons,couponRecords,
    editorial('mall-campaigns','营销活动',['土特产团购','水票满减','新客首单','会员月'],[includedCities,choice('type','活动类型',['团购','限时折扣','满减','积分兑换','新客券']),date('start','起始日期'),date('expiry','截止日期'),numeric('budget','活动预算',true),notes('rules','参与规则',true)],i=>({city:pick(cities,i),type:pick(['团购','限时折扣','满减','积分兑换','新客券'],i),start:dates(i),expiry:'2027-01-31',budget:6000+i*190,rules:'限对应城市，活动预算用完即停止。'}),true),
    editorial('mall-membership-rules','会员权益规则',['普通会员','清泉权益','山泉权益','臻享权益'],[numeric('threshold','成长值门槛'),numeric('multiplier','积分倍率',false,1),date('start','生效日'),notes('rules','权益说明',true)],i=>({threshold:i*100,multiplier:1+i%4,start:dates(i),rules:'有效订单签收后记积分，退款按原累计规则冲回。'}))
  ]}
]

