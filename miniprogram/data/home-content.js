/**
 * Home page text and pictures under the videos — all editable copy for these sections lives here.
 *
 * Structure follows the reference home page (严选原料 · 全程质检 → 配送 → 常见问题 → 下单须知 → 店名),
 * filled with this platform's own facts:
 *  - quality: wording from the 天源森泉 promo video narration; pictures are frames of that video.
 *  - delivery / faq / notice: the rules this mall actually runs (see checkout, water and orders pages).
 * `{every}` is replaced with the configured 满 N 赠 1 number.
 *
 * Reserved: `home_content` in the /bootstrap config would override top-level keys, but the backend does
 * not send it yet — edit DEFAULTS here and release a new version.
 */
const DEFAULTS = {
  tag: '乡村振兴赋能行动',
  quality: {
    title: '严选水源 · 全程品控',
    sub: '从澧水源头，到每一瓶好水',
    items: [
      { title: '源头水源', text: '直取澧水源头自涌活泉，水源地在湖南八大公山国家级自然保护区。', image: 'https://example.com/mall-static/images/brand/brand-source.jpg' },
      { title: '全程品控', text: '恪守品质承诺，采用先进科学技术，严密监测水质。', image: 'https://example.com/mall-static/images/brand/brand-quality.jpg' },
      { title: '甘甜纯净', text: '秀水八百里，留住源头活水的甘甜与纯净。', image: 'https://example.com/mall-static/images/brand/brand-pure.jpg' },
    ],
  },
  delivery: {
    title: '社区配送 · 送水上门',
    sub: '门店就近交付，配送员接单送达',
    image: 'https://example.com/mall-static/images/banners/banner-water.jpg',
    caption: '社区门店就近交付',
    steps: [
      { title: '在线下单', text: '填真实收货地址' },
      { title: '门店交付', text: '门店核对出货' },
      { title: '送水上门', text: '配送员接单送达' },
      { title: '确认收货', text: '核对无误后确认' },
    ],
  },
  faq: [
    { k: '运费', v: '商品价格已包含商家承担的邮费。' },
    { k: '多个商家', v: '不同商家的商品会自动拆成多个订单，需逐单付款。' },
    { k: '配送范围', v: '按收货小区匹配门店与配送范围，请先添加真实收货地址。' },
    { k: '赠水规则', v: '每实付并完成 {every} 桶赠 1 桶；取消或退款会按规则回冲权益，赠水使用实际库存。' },
  ],
  notice: [
    '请填写真实的收货人、手机号码和详细地址，方便门店和配送员送达。',
    '收到商品请当面核对，确认无误后再点击“确认收货”。',
    '如有破损、错发等问题，可在“我的订单”中申请售后，并上传实拍凭证。',
    '退款和赔偿以平台审批及实际支付处理结果为准。',
  ],
  footer: '澧沄臻品商城',
  healthLead: '桶装水健康饮用知识：开封后建议7天内饮用完毕，放置在阴凉避光处，避免阳光直射；饮水机每1-2个月清洗一次，防止二次污染；水温建议40-60℃，过烫或过冷均不利于肠胃；孕妇、婴幼儿及老年人饮用前建议先煮沸。内容仅供参考，不能代替医生的诊断和建议。',
};

function fill(text, every) { return String(text).replace(/\{every\}/g, every); }

function resolve(config, every) {
  const over = (config && config.home_content && typeof config.home_content === 'object') ? config.home_content : {};
  const c = Object.assign({}, DEFAULTS, over);
  return Object.assign({}, c, {
    faq: (Array.isArray(c.faq) ? c.faq : []).filter(f => f && f.k && f.v).map(f => ({ k: String(f.k), v: fill(f.v, every) })),
    notice: (Array.isArray(c.notice) ? c.notice : []).map(n => fill(n, every)),
  });
}

module.exports = { DEFAULTS, resolve };
