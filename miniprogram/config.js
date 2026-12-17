// 当前服务器的 HTTPS origin。更换环境时只填协议与域名，API 前缀由请求模块添加。
// 微信公众平台需将此域名加入 request、uploadFile、downloadFile 合法域名。
module.exports = { apiOrigin: 'https://example.com', launchCityName: '张家界',
  // 仅多端 App 使用：小程序原始 ID（公众平台「设置 → 基本设置 → 原始 ID」，gh_ 开头）。App 内付款会跳转到该小程序。
  // 只做微信小程序时保持为空即可。
  miniProgramUserName: '' };
