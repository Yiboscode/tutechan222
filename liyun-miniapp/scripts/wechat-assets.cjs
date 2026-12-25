// Export public media already served by the H5 site. UI icons and empty states
// stay available offline. Only the compiler's output directory is touched.
const fs = require('node:fs');
const path = require('node:path');
const { createHash } = require('node:crypto');
const root = path.resolve(__dirname, '..');
const production = 'https://liyunzp.ltd';
// Keep print codes in the water subpackage, unmodified and available offline.
const publicMedia = /static\/liyun\/(?!(?:tabs|figma)\/)|pages\/liyun-(?:account\/extra|shop\/flow)\/static\/|pages\/liyun-water\/static\/(?!print\/)/;
const asset = new RegExp('^(?:' + publicMedia.source + ')');
const link = new RegExp('(["\'`(])/(' + publicMedia.source + ')', 'g');
const media = /\.(?:png|jpe?g|gif|webp|avif|mp4|mp3|ogg|wav|m4a|webm|pdf)$/i;

function appId() {
  const old = path.resolve(root, '../miniprogram/project.config.json');
  const id = process.env.LIYUN_WX_APPID ||
    (fs.existsSync(old) && JSON.parse(fs.readFileSync(old, 'utf8').replace(/^\uFEFF/, '')).appid) ||
    'touristappid';
  if (!/^(?:wx[a-f\d]{16}|touristappid)$/.test(id)) throw Error('Invalid LIYUN_WX_APPID');
  return id;
}

function remoteText(text, origin) {
  if (origin !== production && !/^https:\/\/127\.0\.0\.1:\d{4,5}$/.test(origin))
    throw Error('Invalid media origin');
  return text.replace(link, (_, quote, prefix) => quote + origin + '/' + prefix);
}

function finish(dir, origin = production) {
  const folder = fs.realpathSync(dir);
  const project = path.join(folder, 'project.config.json');
  const config = JSON.parse(fs.readFileSync(project, 'utf8'));
  if (!fs.existsSync(path.join(folder, 'app.json')) || !fs.existsSync(path.join(folder, 'app.js')))
    throw Error('Not a compiled WeChat project');
  const local = origin !== production;
  if (local && (config.appid !== 'touristappid' || config.setting?.urlCheck !== false))
    throw Error('Use a disposable tourist project for loopback tests');
  // A fresh checkout may not have a dist directory yet. Resolve only the root,
  // and reject a build redirected to another directory by a symlink or junction.
  if (!local && folder !== path.resolve(fs.realpathSync(root), 'dist/build/mp-weixin'))
    throw Error('Unexpected WeChat output folder');
  const list = [];
  let rewrites = 0;
  const updates = [];
  function visit(base) {
    for (const entry of fs.readdirSync(base, { withFileTypes: true })) {
      const file = path.join(base, entry.name);
      if (entry.isSymbolicLink()) throw Error('Unexpected symlink in build');
      if (entry.isDirectory()) { visit(file); continue; }
      const name = path.relative(folder, file).split(path.sep).join('/');
      if (asset.test(name) && media.test(name)) {
        const bytes = fs.readFileSync(file);
        const source = path.join(root, name);
        if (!bytes.length || !fs.existsSync(source) || !fs.readFileSync(source).equals(bytes))
          throw Error('Public asset does not match its source: ' + name);
        list.push({ path: name, bytes: bytes.length, sha256: createHash('sha256').update(bytes).digest('hex') });
      } else if (/\.(?:js|wxml|wxss|wxs)$/.test(name)) {
        const src = fs.readFileSync(file, 'utf8');
        const next = remoteText(src, origin);
        if (src !== next) {
          rewrites += 1;
          updates.push([file, next]);
        }
      }
    }
  }
  visit(folder);
  if (!rewrites || !list.some(x => x.path === 'static/liyun/water-source.mp4'))
    throw Error('Missing WeChat media or already processed output');
  config.appid = local ? 'touristappid' : appId();
  config.setting.urlCheck = !local;
  config.projectname = '澧沄臻品';
  for (const [file, next] of updates) fs.writeFileSync(file, next);
  fs.writeFileSync(project, JSON.stringify(config, null, 2) + '\n');
  const summary = { origin, bytes: list.reduce((n, x) => n + x.bytes, 0), files: list.sort((a,b) => a.path.localeCompare(b.path, 'en')) };
  fs.writeFileSync(path.join(folder, '../mp-media.json'), JSON.stringify(summary, null, 2) + '\n');
  for (const item of list) fs.unlinkSync(path.join(folder, item.path));
  console.log('WeChat public media:', list.length, 'files,', summary.bytes, 'bytes at', origin,
    config.appid === 'touristappid' ? '(tourist)' : '(configured AppID)');
}
module.exports = { appId, finish, remoteText };
if (require.main === module) {
  if (!/^https:\/\/127\.0\.0\.1:\d{4,5}$/.test(process.argv[3])) throw Error('Expected local test host');
  finish(process.argv[2], process.argv[3]);
}
