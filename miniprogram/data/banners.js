/**
 * Home carousel slides.
 *
 * The three default slides are included in the mini program package,
 * so the carousel works without any backend change. Operators can replace them at runtime
 * by returning `home_banners` in the /bootstrap config, for example:
 *
 *   "home_banners": [
 *     { "image": "/mall-api/media/xxx", "link": "/pages/product/index?id=..." },
 *     { "image": "https://.../b.jpg", "title": "可选标题", "sub": "可选副标题", "cta": "去看看", "link": "/pages/water/index" }
 *   ]
 *
 * `image` is required; relative paths are resolved against apiOrigin. `link` must be an
 * in-app page path starting with /pages/ — anything else is ignored rather than opened.
 */
const api = require('../utils/api');

function defaults(every) {
  return [
    { id: 'peaks', theme: 'peaks', image: 'https://example.com/mall-static/images/banners/banner-peaks.jpg', title: '山里的好物', sub: '张家界土特产 · 商家承担邮费', cta: '去逛逛', action: 'products' },
    { id: 'water', theme: 'water', image: 'https://example.com/mall-static/images/banners/banner-water.jpg', title: '桶装水送上门', sub: '每完成 ' + every + ' 桶，赠送 1 桶', cta: '去订水', action: 'water' },
    { id: 'share', theme: 'share', image: 'https://example.com/mall-static/images/banners/banner-share.jpg', title: '分享山里好味道', sub: '把商城推荐给家人朋友', cta: '分享好友', action: 'share' },
  ];
}

function fromConfig(list) {
  if (!Array.isArray(list)) return [];
  return list.filter(b => b && typeof b.image === 'string' && b.image).slice(0, 8).map((b, i) => {
    const link = typeof b.link === 'string' && b.link.indexOf('/pages/') === 0 ? b.link : '';
    let image = b.image;
    try { image = api.absolute(b.image); } catch (e) { /* unconfigured origin: keep as given */ }
    return { id: 'remote-' + i, theme: b.title ? 'remote' : 'plain', image, title: b.title || '', sub: b.sub || '', cta: b.cta || '', action: link ? 'link' : '', link };
  });
}

/** Configured slides win when there is at least one valid entry; otherwise the bundled defaults. */
function resolve(config, every) {
  const remote = fromConfig(config && config.home_banners);
  return remote.length ? remote : defaults(every);
}

module.exports = { defaults, fromConfig, resolve };
