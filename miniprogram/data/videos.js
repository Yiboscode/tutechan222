/**
 * Home videos: 公司宣传 / 健康知识.
 *
 * A mini program package may not exceed 2MB, so videos are played from your server. Upload the mp4
 * (for example through the web workbench's media upload, or object storage / CDN) and put its address
 * in `src` below: either https://... or a server path such as /mall/videos/... (resolved against apiOrigin).
 * The default promo video is served by the mall website on the configured origin.
 *
 * Reserved: the list could be replaced at runtime via `home_videos` in the /bootstrap config, but the
 * backend does not send that field yet — today, change DEFAULTS here and release a new version.
 * Entries without `src` are hidden in production and shown with a "待上传" reminder in the test environment.
 *
 * The text and pictures under the videos are in data/home-content.js.
 */
const api = require('../utils/api');

const CATEGORIES = [{ value: 'company', label: '公司宣传' }, { value: 'health', label: '健康知识' }];

const DEFAULTS = [
  { id: 'tianyuan-senquan', category: 'company', title: '天源森泉 · 原始森林 源头活水', desc: '桶装水源头直取张家界原始森林，天然弱碱性矿泉水，适合日常健康饮用。', poster: 'https://example.com/mall-static/images/videos/promo-poster.jpg', duration: '01:00', src: 'https://example.com/mall-static/videos/tianyuan-senquan.mp4' },
];

function resolveUrl(url) {
  if (!url) return '';
  if (/^https?:/.test(url) || url.indexOf('/images/') === 0) return url;
  try { return api.absolute(url); } catch (e) { return ''; }
}

function normalize(item, index) {
  const category = CATEGORIES.some(c => c.value === item.category) ? item.category : 'company';
  return {
    id: String(item.id || 'video-' + index), category, title: item.title || '', desc: item.desc || '', duration: item.duration || '',
    poster: resolveUrl(item.poster), src: resolveUrl(item.src),
  };
}

function resolve(config, sandbox) {
  const remote = Array.isArray(config && config.home_videos) ? config.home_videos.filter(v => v && typeof v === 'object') : [];
  return (remote.length ? remote : DEFAULTS).slice(0, 20).map(normalize)
    .filter(v => v.src || sandbox)
    .map(v => Object.assign({}, v, { pending: !v.src }));
}

module.exports = { CATEGORIES, DEFAULTS, resolve };
