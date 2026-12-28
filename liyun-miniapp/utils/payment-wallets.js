// Checkout, recovery and demo orders must agree on the wallets compiled for this client.
export const wallets = [
  // #ifdef APP-PLUS || MP-WEIXIN || LIYUN_ANDROID_REVIEW
  { id: 'wechat', name: '微信支付', mark: '微' },
  // #endif
  // #ifndef MP-WEIXIN
  { id: 'alipay', name: '支付宝支付', mark: '支' },
  // #endif
];

export const supportsWallet = (id) => wallets.some((wallet) => wallet.id === id);
export const walletName = (id) => wallets.find((wallet) => wallet.id === id)?.name || '其他支付方式';
export const demoWallets = wallets.map(({ id, name, mark }) => ({ id, mark, label: name + '（模拟）' }));
