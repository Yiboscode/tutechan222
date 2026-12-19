/* 本地检查在 miniprogram 目录运行 node tests/release-check.cjs，上传前加 --release
 * 有「必须处理」项时退出码为 1。只读检查，不修改任何文件。 */
const fs = require('node:fs');
const path = require('node:path');
const base = path.resolve(__dirname, '..');
const problems = [], warnings = [];
const release = process.argv.includes('--release');
const readiness = release ? problems : warnings;

const op = require(path.join(base, 'data/operator.js'));
for (const [key, value] of Object.entries(op)) {
  if (typeof value === 'string' && value.includes('【待')) problems.push(`data/operator.js 的 ${key} 仍是占位内容：${value.slice(0, 24)}…`);
}

const cfg = require(path.join(base, 'config.js'));
if (!/^https:\/\//.test(String(cfg.apiOrigin || ''))) problems.push('config.js 的 apiOrigin 不是 https 地址');
const project = JSON.parse(fs.readFileSync(path.join(base, 'project.config.json'), 'utf8'));
if (!/^wx[0-9a-f]{16}$/i.test(project.appid || '')) readiness.push('必须先为旧工程配置实际小程序 AppID');
try {
  const service = new URL(cfg.apiOrigin);
  if (service.origin !== cfg.apiOrigin || /(^|\.)(example\.(com|net|org)|invalid|test|localhost)$/i.test(service.hostname) || !service.hostname.includes('.'))
    readiness.push('必须先将 apiOrigin 配置为业务服务的 HTTPS origin，不能使用示例域名或路径');
} catch {
  problems.push('未设置有效的 apiOrigin');
}
if (!cfg.miniProgramUserName) warnings.push('config.js 的 miniProgramUserName 为空：只发布微信小程序可以忽略；打包 App 前必须填写小程序原始 ID（gh_ 开头）');

const app = JSON.parse(fs.readFileSync(path.join(base, 'app.json'), 'utf8'));
for (const item of (app.tabBar && app.tabBar.list) || []) {
  for (const key of ['iconPath', 'selectedIconPath']) {
    if (item[key] && !fs.existsSync(path.join(base, item[key]))) problems.push(`tabBar 图标缺失：${item[key]}（tabBar 图标必须放在代码包里，不能只放服务器）`);
  }
}

const files = [];
(function walk(dir) {
  for (const name of fs.readdirSync(dir)) {
    const full = path.join(dir, name), rel = path.relative(base, full);
    if (/^(tests|node_modules)(\/|$)/.test(rel) || name.startsWith('.')) continue;
    const stat = fs.statSync(full);
    if (stat.isDirectory()) walk(full); else files.push({ rel, size: stat.size, full });
  }
})(base);

const missing = new Set();
for (const f of files.filter((x) => /\.(wxml|js|json|wxss)$/.test(x.rel))) {
  const text = fs.readFileSync(f.full, 'utf8');
  for (const m of text.matchAll(/["'(]\/?(images\/[A-Za-z0-9_\-{}.]+\.(?:png|jpg|jpeg|gif|svg))/g)) {
    const ref = m[1];
    if (ref.includes('{{')) continue; // 动态图标名，在下面单独检查
    if (!fs.existsSync(path.join(base, ref))) missing.add(ref);
  }
}
for (const icon of ['pay', 'box', 'truck', 'refund', 'water', 'address', 'team', 'orders', 'store']) {
  const ref = `images/i-${icon}.png`;
  if (!fs.existsSync(path.join(base, ref))) missing.add(ref);
}
for (const ref of missing) problems.push(`图片缺失：${ref}`);

const ignored = new Set(['README.md', 'project.private.config.json']);
const total = files.filter((f) => !ignored.has(f.rel)).reduce((n, f) => n + f.size, 0);
if (total > 2 * 1024 * 1024) problems.push(`代码包约 ${(total / 1048576).toFixed(2)} MB，超过主包 2 MB 上限（未使用分包）`);
else warnings.push(`代码包约 ${(total / 1048576).toFixed(2)} MB（主包上限 2 MB），以开发者工具「详情 → 基本信息」显示为准`);

for (const w of warnings) console.log('提示：' + w);
if (problems.length) {
  for (const p of problems) console.log('必须处理：' + p);
  console.log(`\n未通过：${problems.length} 项必须处理。`);
  process.exitCode = 1;
} else {
  console.log(release ? '\n旧工程静态检查通过，仍需开发者工具和实际环境验收。' : '\n旧工程本地文件检查通过。未进行发布验收。');
}
