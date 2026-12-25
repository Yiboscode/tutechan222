import { dragon } from '../pages/brand.js';

export const WATER_CARD_VALID_DAYS = 365;

export const waterCardPrivacyNotice = [
  '确认后，本机保存当前模拟账户的授权状态、选定门店、订单和水票记录，用于购票、核销及查询。',
  '模拟付款只更新本机订单状态，不扣款。购买授权不调用微信登录，也不上传账户、订单或核销记录。',
  '微信分享由你主动触发，分享内容仅包含当前套餐入口，不包含个人订单与核销码。',
];

const consentKey = 'liyun:water-card-privacy-v1';

export function createWaterCardConsent(storage) {
  return {
    accepted(customer) {
      return Boolean(customer && storage.getStorageSync(consentKey) === customer);
    },
    accept(customer, acknowledged) {
      if (!customer || acknowledged !== true) throw new Error('请先阅读并勾选本机模拟隐私说明');
      storage.setStorageSync(consentKey, customer);
    },
  };
}

export const waterReferenceImage = (name) =>
  name === 'mascot' ? dragon : '/pages/liyun-water/static/reference-water/' + name + '.jpg';

const cardPhotos = [
  { id: 'card', caption: '电子水卡 · 套餐额度' },
  { id: 'table', src: waterReferenceImage('benefit'), caption: '电子水卡 · 按次送货' },
  { id: 'bottling', src: waterReferenceImage('seal'), caption: '桶装水密封包装展示' },
];

export function waterOfferDetails(offer) {
  const isCard = offer.category === 'card';
  const canCheckout = offer.category !== 'group';
  const offerPath = '/pages/liyun-water/tickets?offer=' + encodeURIComponent(offer.id);
  return {
    validDays: isCard ? WATER_CARD_VALID_DAYS : null,
    total: offer.paid + offer.bonus,
    gallery: isCard ? cardPhotos : [],
    activity: isCard
      ? '本机模拟购买'
      : canCheckout
      ? '活动筹备中 · 可体验本地票务'
      : '团单活动筹备中',
    canCheckout,
    sharePath: offerPath,
  };
}

export const waterUseSteps = [
  { title: '选择门店和套餐', text: '先选城市、小区和服务门店，核对该门店可兑换的规格与桶数。' },
  {
    title: '完成模拟付款',
    text: '从水票水卡或商城进入购买。付款后对应余额进入同一个「我的水票」。',
  },
  { title: '在交付时出示核销码', text: '选定门店或同城送水员在交水时扫码。核销码 10 分钟有效。' },
  { title: '按实际桶数核销', text: '按本次实际交付桶数扣减，剩余桶数可在有效期内继续使用。' },
];

export const waterPumpSteps = [
  { title: '放稳水桶', text: '将水桶放在平整且容易清洁的台面，按包装说明拆除封口。' },
  { title: '安装适用抽水器', text: '按抽水器说明清洁接口与导管，确认桶口和抽水器规格匹配。' },
  { title: '按需取水', text: '安装稳固后取水，使用结束保持出水口清洁。' },
];

export const waterSizeGuide = [
  { volume: '12.5 L', diameter: 20, height: 50, use: '家庭、小型办公室或便于搬运的场景' },
  { volume: '15 L', diameter: 23, height: 55, use: '会议、多人办公等饮水量较大的场景' },
];
