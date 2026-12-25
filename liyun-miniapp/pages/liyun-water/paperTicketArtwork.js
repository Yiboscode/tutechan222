import { dragon } from '../brand.js';

const art = '/pages/liyun-water/static/paper-ticket/';
// Official 澧沄臻品 code from the WeChat promotion artwork. It opens the
// mini program independently of the two per-ticket redemption codes.
const miniProgramCode = '/pages/liyun-water/static/print/wechat-mini-code.png';
const waterPhoto = '/static/liyun/reference-shop/source-stream.jpg';
const white = '#ffffff';
const ice = '#e0f3fc';
const gold = '#ffd448';
const blue = 'linear-gradient(180deg, #58a2d5 0%, #267cb7 100%)';
const width = 900;
const sideHeight = 360;
const back = 380;
const frontSplit = 630;
const backSplit = width - frontSplit;
const scale = 2;

function position(left, top, width, height) {
  return {
    position: 'fixed',
    left: left * scale,
    top: top * scale,
    width: width * scale,
    ...(height === undefined ? {} : { height: height * scale }),
  };
}

function block(left, top, width, height, background) {
  return { type: 'view', css: { ...position(left, top, width, height), background } };
}

function picture(src, left, top, width, height) {
  return { type: 'image', src, css: { ...position(left, top, width, height), objectFit: 'cover' } };
}

function text(value, left, top, width, size, color = white, bold = false) {
  return {
    type: 'text',
    text: value,
    css: {
      ...position(left, top, width),
      fontSize: size * scale,
      color,
      fontWeight: bold ? 'bold' : 'normal',
      lineClamp: 1,
    },
  };
}

function tearLine(left, top) {
  return Array.from({ length: sideHeight / 12 }, (_, index) =>
    block(left, top + index * 12, 1, 6, ice),
  );
}

function qr(payload, left, top) {
  return [
    block(left, top, 108, 108, white),
    { type: 'qrcode', text: payload, css: { ...position(left + 10, top + 10, 88, 88), background: white } },
  ];
}

function miniProgramEntry() {
  const left = 728;
  const top = back + 13;
  const size = 144;
  const caption = text('微信扫码进入小程序', left - 8, top + size + 4, size + 16, 15, white, true);
  caption.css.textAlign = 'center';
  return [
    {
      type: 'image',
      src: miniProgramCode,
      css: { ...position(left, top, size, size), objectFit: 'contain', borderRadius: size * scale / 2 },
    },
    caption,
  ];
}

function mark(left, top, label, value) {
  return [
    text(label, left, top, 218, 16, ice, true),
    text(value, left, top + 23, 218, 17),
    block(left, top + 46, 210, 1, ice),
  ];
}

export function createPaperTicketArtwork({ ticket, product, store, verifier, redeemedOn, status }) {
  const volume = product.volume.replace(/\s/g, '');
  const valid = ticket.status === 'issued';
  const payload = 't=' + ticket.code;
  const operator = verifier?.name || ticket.redeemedBy || '';
  const fields = [
    ['送水员', verifier?.role === 'rider' ? operator : ''],
    ['门店核销员', ticket.redeemedBy && verifier?.role !== 'rider' ? operator : ''],
    ['核销日期', redeemedOn],
  ];

  return {
    css: { width: width * scale, height: (back + sideHeight) * scale, background: white },
    views: [
      block(0, 0, width, sideHeight, blue),
      picture(art + 'waves.png', 0, 310, width, 50),
      picture(dragon, 18, 8, 212, 318),
      ...tearLine(frontSplit, 0),
      text('天源森泉', 253, 20, 126, 28, white, true),
      block(397, 25, 1, 26, ice),
      text('澧沄臻品', 429, 20, 160, 28, white, true),
      text(store, 253, 59, 352, 17, ice),
      text('森林岩隙水', 250, 85, 362, 62, gold, true),
      text('客户联', 253, 167, 122, 20, ice),
      text('一票壹桶', 251, 192, 216, 48, white, true),
      text(volume, 470, 208, 140, 31, gold, true),
      text(product.name, 253, 251, 347, 16, ice),
      text(ticket.serial, 253, 277, 347, 22, white, true),
      text('天源森泉 · 纸质水票', 660, 24, 221, 19, white, true),
      text('核销联', 660, 58, 222, 21, ice),
      text('一票壹桶', 660, 102, 130, 31, white, true),
      text(volume, 794, 109, 102, 22, gold, true),
      ...(valid ? qr(payload, 711, 147) : [text(status, 660, 181, 221, 34, gold, true)]),
      text(ticket.serial, 660, 262, 222, 22, white, true),
      text('限绑定门店 · 模拟水票', 660, 290, 222, 16, ice),

      block(0, back, width, sideHeight, blue),
      picture(waterPhoto, backSplit, back, width - backSplit, sideHeight),
      block(backSplit, back, width - backSplit, sideHeight, 'rgba(7, 31, 43, 0.72)'),
      picture(art + 'waves.png', 0, back + 311, width, 49),
      ...tearLine(backSplit, back),
      text('核销记录', 23, back + 16, 218, 31, white, true),
      text(ticket.serial, 23, back + 63, 218, 19),
      ...fields.flatMap(([label, value], index) => mark(23, back + 103 + index * 61, label, value)),
      text('票据状态 · ' + status, 23, back + 282, 222, 18, status === '未使用' ? white : gold, true),

      text('天源森泉', 300, back + 20, 108, 23, white, true),
      block(418, back + 24, 1, 22, ice),
      text('澧沄臻品', 444, back + 20, 150, 23, white, true),
      text('源自张家界八大公山', 300, back + 52, 410, 39, white, true),
      text('原始森林岩隙水', 300, back + 103, 410, 21, ice),
      ...miniProgramEntry(),
      ...(valid ? qr(payload, 300, back + 138) : [text(status, 300, back + 171, 125, 23, gold, true)]),
      text('客户须知', 433, back + 136, 276, 20, white, true),
      text('每张票兑换指定规格桶装水一桶。', 433, back + 168, 276, 17, ice),
      text('请在票面绑定门店范围内使用，每张限核销一次。', 433, back + 195, 439, 16, ice),
      text('本票使用模拟数据，仅供本机核销。', 433, back + 222, 439, 16, ice),
      text(store, 300, back + 255, 362, 17, white, true),
      text(ticket.serial, 676, back + 254, 207, 20, white, true),
      text('来自张家界 · 森林源头岩隙', 300, back + 282, 597, 19, white, true),
    ],
  };
}

