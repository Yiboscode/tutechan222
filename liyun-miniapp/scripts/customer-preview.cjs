// Pack an existing UniApp H5 build for offline customer review. No connection to a project or server is needed.
// Run from the miniapp directory after npm run build:h5. Nothing in dist is changed.
const fs = require('node:fs');
const path = require('node:path');
const esbuild = require('esbuild');
const root = path.resolve(__dirname, '..');
const dir = path.join(root, 'dist/build/h5');
const output = process.argv[2] ? path.resolve(process.argv[2]) : path.join(root, '..', '澧沄臻品-小程序交互预览.html');
const read = (file) => fs.readFileSync(file, 'utf8');
const index = read(path.join(dir, 'index.html'));
const entry = index.match(/<script type="module"[^>]*src="\/(assets\/index-[^"]+\.js)"/)?.[1];
if (!entry) throw new Error('请先执行 npm run build:h5');
const media = {};
const styles = {};
const mime = {
  jpg: 'image/jpeg',
  png: 'image/png',
  svg: 'image/svg+xml',
  ttf: 'font/ttf',
  mp4: 'video/mp4',
};
function collect(folder) {
  for (const item of fs.readdirSync(folder, { withFileTypes: true })) {
    const file = path.join(folder, item.name);
    if (item.isDirectory()) {
      collect(file);
      continue;
    }
    const name = path.relative(dir, file).split(path.sep).join('/');
    const ext = path.extname(name).slice(1);
    if (mime[ext])
      media['/' + name] =
        'data:' + mime[ext] + ';base64,' + fs.readFileSync(file).toString('base64');
    // App.vue uses the mascot filename to enlarge the middle tab, even in the offline copy.
    if (name.startsWith('static/liyun/tabs/') && mime[ext]) media['/' + name] += '#' + item.name;
    if (ext === 'css' && name.startsWith('assets/')) styles[name] = read(file);
  }
}
collect(dir);
for (const key of Object.keys(styles)) {
  styles[key] = styles[key]
    .replace(/url\(["']?(\/assets\/[^\s"')]+)["']?\)/g, (_, url) => {
      if (!media[url]) throw new Error('样式资源缺失 ' + url);
      return 'url("' + media[url] + '")';
    })
    .replace(/url\(["']?https?:\/\/[^)]+\)/g, 'none');
}
const initial = [...index.matchAll(/<link rel="stylesheet"[^>]*href="\/(assets\/[^"]+)"/g)].map(
  (match) => match[1],
);

// The pinned UniApp build uses Vue Router's web history, which also accepts a hash base.
// Keep the asset resolver and asynchronous stylesheet order identical to the running app.
// Fail explicitly if the pinned compiler changes any of these three integration points.
function one(source, pattern, replacement) {
  if ((source.match(pattern) || []).length !== 1)
    throw new Error('请重新核对 H5 编译格式 ' + pattern);
  return source.replace(pattern, replacement);
}
function packEntry(source) {
  source = one(
    source,
    /router:\{mode:"history",base:"\/",assets:"assets",routerBase:"\/"\}/g,
    'router:{mode:"hash",base:"/",assets:"assets",routerBase:"#"}',
  );
  source = one(
    source,
    /return indexes\.map\(\(i\) => __vite__mapDeps\.viteFileDeps\[i\]\)/g,
    'window.lyStyles(indexes.map(i=>__vite__mapDeps.viteFileDeps[i]));return []',
  );
  source = one(
    source,
    /(function \w+\((\w+)\)\{)(const\{base:\w+,assets:\w+\}=__uniConfig\.router;)/g,
    '$1if(window.lyMedia[$2])return window.lyMedia[$2];$3',
  );
  return source;
}
async function build() {
  const bundle = await esbuild.build({
    entryPoints: [path.join(dir, entry)],
    write: false,
    platform: 'browser',
    format: 'iife',
    bundle: true,
    minify: true,
    target: 'es2020',
    charset: 'utf8',
    legalComments: 'inline',
    plugins: [
      {
        name: 'offline-assets',
        setup(builder) {
          builder.onLoad({ filter: /index-[^/\\]*\.js$/ }, ({ path: file }) => {
            if (file !== path.join(dir, entry)) return;
            return {
              contents: packEntry(read(file)),
              loader: 'js',
              resolveDir: path.dirname(file),
            };
          });
        },
      },
    ],
  });
  const app = bundle.outputFiles[0].text;
  const shell = read(path.join(__dirname, 'customer-preview.html'));
  const credits = [
    'LICENSE',
    'static/liyun/asset-credits.json',
    'static/liyun/specialty/asset-credits.json',
  ]
    .map((name) => read(path.join(root, name)))
    .join('\n\n')
    .replace(/--/g, '—');
  const embed = (content) => content.replace(/<\/script/gi, '<\\/script');
  const payload =
    'window.lyMedia=' +
    JSON.stringify(media) +
    ';\nconst sheetData=' +
    JSON.stringify(styles) +
    ';\n' +
    'const seen=new Set();window.lyStyles=function(names){for(const name of names){if (!sheetData[name]||seen.has(name))continue;' +
    'seen.add(name);const style=document.createElement("style");style.textContent=sheetData[name];document.head.appendChild(style)}};\n' +
    'window.lyStyles(' +
    JSON.stringify(initial) +
    ');\n' +
    app;
  fs.writeFileSync(
    output,
    shell
      .replace('</head>', () => '<!--\n' + credits + '\n-->\n</head>')
      .replace('/* MINIAPP */', () => embed(payload)),
  );
  console.log(
    path.basename(output),
    fs.statSync(output).size,
    'bytes',
    Object.keys(media).length,
    'local media files',
  );
}
build().catch((error) => {
  console.error(error.message);
  process.exitCode = 1;
});
