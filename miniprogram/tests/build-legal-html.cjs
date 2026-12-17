/* 生成 App 隐私弹窗要链接的网页（服务协议 + 隐私政策），内容与小程序内页面一致。
 * 用法（在 miniprogram 目录）：node tests/build-legal-html.cjs [输出文件]
 * 默认输出 tests/legal.html。先填好 data/operator.js 再生成。 */
const fs = require('node:fs');
const path = require('node:path');
const legal = require(path.resolve(__dirname, '../data/legal.js'));
const out = process.argv[2] || path.join(__dirname, 'legal.html');
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const section = (id, title, list) => `<section id="${id}"><h2>${title}</h2>` + list.map((c) =>
  `<h3>${esc(c.title)}</h3>` + (c.text ? `<p>${esc(c.text)}</p>` : '') + (c.items ? `<ul>${c.items.map((i) => `<li>${esc(i)}</li>`).join('')}</ul>` : '')).join('') + '</section>';
const html = `<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>澧沄臻品商城 · 服务协议与隐私政策</title><style>body{margin:0;padding:20px 18px 48px;font:15px/1.75 -apple-system,"PingFang SC","Microsoft YaHei",sans-serif;color:#1d2129;max-width:760px;margin:auto}h1{font-size:20px}h2{font-size:18px;margin-top:32px;border-top:1px solid #e5e6eb;padding-top:20px}h3{font-size:15px;margin:18px 0 4px}p,li{color:#4e5969}nav a{margin-right:16px}</style></head>
<body><h1>澧沄臻品商城</h1><nav><a href="#service">用户服务协议</a><a href="#privacy">隐私政策</a></nav>
${section('service', '用户服务协议', legal.service())}
${section('privacy', '隐私政策', legal.privacy())}
<section><h2>App 使用的第三方 SDK</h2><p>App 版本基于「小程序多端框架」构建，按所启用的功能集成以下腾讯提供的 SDK：</p><ul><li>微信 Open SDK（Android）/ WeAppOpenFuns（iOS）：用于在 App 内跳转微信小程序完成微信付款；会检测手机是否安装微信。</li><li>腾讯位置服务 SDK：用于在地图上选择收货位置和导航到配送地址，处理你的位置信息（经纬度），仅在使用对应功能时获取。</li><li>Scanner SDK（Android）/ Others SDK（iOS）：用于门店和送水员扫描水票核销码，处理摄像头画面，仅在主动扫码时使用。</li><li>Media SDK：用于从相册选择或拍摄售后凭证、执照照片，以及播放商品视频，处理你选择的照片和视频。</li><li>多端框架基础组件：包括崩溃日志上报和图片选择组件，用于保障运行稳定和选择图片。</li></ul><p>支付宝付款目前为沙箱或模拟环境；银行卡付款目前为模拟功能，未接入任何银行或支付机构 SDK。正式开通后将在此列明对应 SDK 与支付机构。各 SDK 处理的个人信息及规则见《小程序多端框架 SDK 个人信息保护规则》。</p></section>
</body></html>`;
fs.writeFileSync(out, html);
console.log('已生成：' + out);
