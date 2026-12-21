// Keep WeChat checkout, saved orders and the demo on the same platform allowlist.
// Android and web still need both wallets. The server further restricts each order.
export const wallets = [
  { id: 'wechat', name: '微信支付', mark: '微' },
  // #ifndef MP-WEIXIN
  { id: 'alipay', name: '支付宝支付', mark: '支' },
  // #endif
];

export const supportsWallet = (id) => wallets.some((wallet) => wallet.id === id);
export const walletName = (id) => wallets.find((wallet) => wallet.id === id)?.name || '其他支付方式';
export const demoWallets = wallets.map(({ id, name, mark }) => ({ id, mark, label: name + '（模拟）' }));
