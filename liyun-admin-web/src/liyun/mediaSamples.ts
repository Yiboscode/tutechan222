import type { Row } from './model.ts'

export interface SampleMedia {
  id: string
  name: string
  kind: 'image' | 'file'
  url: string
  mime: string
}

type FileSample = readonly [file: string, label: string]

const approval: FileSample = ['oa-approval', '审批申请与办理附件']
const batch: FileSample = ['quality-batch', '批次质检与验收附件']
const signature: FileSample = ['delivery-receipt', '配送签收回单']
const reconciliation: FileSample = ['finance-reconciliation', '结算对账单']
const payment: FileSample = ['payment-voucher', '模拟收付凭证']
const contract: FileSample = ['merchant-contract', '商家入驻合同']
const supplement: FileSample = ['merchant-supplement', '商家合作补充协议']
const mail: FileSample = ['mail-attachment', '企业邮件随附的材料清单']
const document: FileSample = ['oa-document', 'OA 档案文件']

const filesByResource: Readonly<Record<string, readonly FileSample[]>> = {
  'mall-payments': [payment],
  'mall-refunds': [['refund-evidence', '售后申请与退款凭据']],
  'mall-support': [['refund-evidence', '售后受理与回访附件']],
  'wh-receipts': [['purchase-receiving', '采购到货与入库验收单']],
  'wh-picks': [['warehouse-handoff', '拣货出库与装车交接单']],
  'wh-transfers': [['warehouse-handoff', '库间调拨与交接附件']],
  'wh-counts': [['inventory-count', '库存盘点差异复核单']],
  'delivery-jobs': [signature],
  'delivery-exceptions': [['delivery-incident', '配送异常现场回执']],
  'delivery-receivables': [['receivable-approval', '货到付款应收授权单']],
  'delivery-containers': [['container-deposit', '空桶押金对账单']],
  'delivery-fees': [reconciliation],
  'water-paper-batches': [['water-ticket-batch', '纸质水票印发批次单']],
  'merchant-onboarding': [['merchant-onboarding', '商家入驻材料及资质核验页']],
  'merchant-licenses': [['merchant-license', '商家经营资质备案样张']],
  'merchant-contracts': [contract, supplement],
  'merchant-skus': [['sku-pricing', '供应商品规格及价目附件']],
  'merchant-brands': [['brand-authorization', '品牌素材授权确认书']],
  'merchant-notices': [['service-notice', '书面通知与送达记录']],
  'merchant-fulfillment': [signature],
  'quality-lots': [batch],
  'quality-recalls': [['quality-recall', '产品召回记录与返仓清单']],
  'merchant-signatures': [signature],
  'merchant-settlements': [reconciliation],
  'merchant-deposits': [['merchant-guarantee', '质量保证金缴存凭证']],
  'merchant-disputes': [reconciliation],
  'merchant-recovery': [['refund-evidence', '先赔与追偿附件']],
  'merchant-settlement-adjustments': [['refund-evidence', '退款冲回与财务凭证']],
  'merchant-withdrawals': [payment],
  'city-grants': [['city-authorization', '城市独家经销授权文件']],
  'city-pledges': [['city-pledge', '城市履约金缴存凭证']],
  'city-quarterly-reviews': [['city-review', '城市季度考核与整改材料']],
  'channel-codes': [['city-authorization', '经营区域及渠道授权凭据']],
  'channel-payouts': [['channel-payout', '渠道月结分成对账单']],
  'channel-appeals': [['channel-appeal', '渠道申诉受理及复核回执']],
  'oa-announcements': [document],
  'oa-reports': [document],
  'oa-meetings': [['oa-meeting', '会议纪要及行动项附件']],
  'oa-documents': [document],
  'oa-doc-versions': [document],
  'oa-borrows': [document],
  'oa-tasks': [approval],
  'oa-leave': [approval],
  'oa-expenses': [['oa-expense', '报销清单与凭证']],
  'oa-seal': [approval],
  'oa-purchase': [['purchase-receiving', '采购申请与验收附件']],
  'oa-contracts': [contract, supplement],
  'oa-trip': [approval],
  'oa-outing': [approval],
  'hr-labor-contracts': [['oa-hr-contract', '劳动合同样张']],
  'hr-training': [document],
  'fin-budget-adjustments': [approval],
  'fin-receivables': [reconciliation],
  'fin-payables': [reconciliation],
  'fin-invoices': [['invoice-verification', '发票登记与核验样张']],
  'fin-payments': [payment],
  'fin-receipts': [payment],
  'fin-loans': [payment],
  'fin-supplier-reconciliation': [reconciliation],
  'fin-vouchers': [payment],
  'fin-reports': [reconciliation],
  'mail-messages': [mail],
  'mail-archive': [mail],
}

const mediaImages = new Set([
  'mall-products', 'mall-banners', 'merchant-skus', 'wh-bins', 'water-catalog',
])

const photos = {
  berry: ['berry-tea.jpg', '莓茶干叶参考照片'],
  green: ['green-tea.jpg', '绿茶茶叶与茶汤参考照片'],
  honey: ['mountain-honey.jpg', '蜂蜜瓶参考照片'],
  pork: ['smoked-pork.jpg', '腊肉外观参考照片'],
  mushroom: ['dried-shiitake.jpg', '干香菇参考照片'],
  water15: ['water-15l.jpg', '15L 桶装水产品图'],
  water125: ['water-125l.jpg', '12.5L 桶装水产品图'],
  water4: ['water-4l.jpg', '4L 家庭饮水装产品图'],
  water520: ['water-520ml.jpg', '520mL 瓶装水产品图'],
  water500: ['water-500ml.jpg', '500mL 瓶装水产品图'],
  water330: ['water-330ml.jpg', '330mL 瓶装水产品图'],
  refill: ['water-refill.jpg', '大桶水桶型参考照片'],
  mountain: ['mountain-landscape.jpg', '本地山林风景参考照片'],
  stream: ['forest-stream.jpg', '山泉水流水景参考照片'],
} as const

function productPhoto(row: Row) {
  const name = [row.title, row.productName, row.product, row.skuName, row.sku, row.volume].map(item => String(item ?? '')).join(' ')
  if (/葛粉/.test(name)) return undefined
  if (/莓茶/.test(name)) return photos.berry
  if (/绿茶/.test(name)) return photos.green
  if (/蜂蜜/.test(name)) return photos.honey
  if (/腊味|腊肉/.test(name)) return photos.pork
  if (/干(香)?菇|香菇/.test(name)) return photos.mushroom
  if (!/水/.test(name)) return undefined

  const size = [name, row.spec].join(' ').toLowerCase().replace(/\s/g, '')
  if (/\b18(?:\.9)?l\b/.test(size)) return photos.refill
  if (/\b12\.5l\b/.test(size)) return photos.water125
  if (/\b15l\b/.test(size)) return photos.water15
  if (/\b4l\b/.test(size)) return photos.water4
  if (/\b520ml\b/.test(size)) return photos.water520
  if (/\b500ml\b/.test(size)) return photos.water500
  if (/\b330ml\b/.test(size)) return photos.water330
  return undefined
}

function bannerPhoto(title: string) {
  if (/好茶|莓茶/.test(title)) return photos.berry
  if (/社区|订水/.test(title)) return photos.water15
  if (/水源|山泉/.test(title)) return photos.stream
  if (/张家界|伴手礼|山里/.test(title)) return photos.mountain
  return undefined
}

export function supportsRecordMedia(slug: string): boolean {
  return mediaImages.has(slug) || Object.hasOwn(filesByResource, slug)
}

function isSeedRecord(slug: string, row: Row) {
  const prefix = slug + '-'
  const sequence = row.id.startsWith(prefix) ? row.id.slice(prefix.length) : ''
  return /^(?:[1-9][0-9]?|100)$/.test(sequence) || row.createdAt === '2026-12-09T09:00:00+08:00'
}

export function sampleMedia(slug: string, row: Row): SampleMedia[] {
  if (!supportsRecordMedia(slug) || !isSeedRecord(slug, row)) return []
  const items: SampleMedia[] = []
  if (mediaImages.has(slug)) {
    const picture = slug === 'mall-banners' ? bannerPhoto(row.title) : productPhoto(row)
    if (picture) {
      const [filename, name] = picture
      items.push({ id: row.id + ':' + filename, name, kind: 'image', url: './media/images/' + filename, mime: 'image/jpeg' })
    }
  }
  const documents = Object.hasOwn(filesByResource, slug) ? filesByResource[slug]! : []
  for (const [filename, label] of documents) {
    items.push({
      id: row.id + ':' + filename,
      name: label + '（模拟样张）.pdf',
      kind: 'file',
      url: './media/files/' + filename + '.pdf',
      mime: 'application/pdf',
    })
  }
  return items
}

