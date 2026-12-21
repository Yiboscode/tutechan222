const { spawnSync } = require('node:child_process');
const path = require('node:path');

const root = path.resolve(__dirname, '..');
const platform = process.argv[2] || 'h5';
const build = process.argv[3] === 'build';
const executable = require.resolve('@dcloudio/vite-plugin-uni/bin/uni.js');
const args = [executable, ...(build ? ['build'] : []), '-p', platform];
const result = spawnSync(process.execPath, args, {
  cwd: root,
  env: { ...process.env, UNI_INPUT_DIR: root, UNI_OUTPUT_DIR: path.join(root, 'dist', build ? 'build' : 'dev', platform) },
  stdio: 'inherit',
});

if (result.error) {
  process.stderr.write(result.error.message + '\n');
}
if (result.status === 0 && build && platform === 'mp-weixin') {
  const pack = spawnSync(process.execPath, [path.join(__dirname, 'brand-assets.cjs'), 'mp-weixin'], {
    cwd: root, stdio: 'inherit',
  });
  if (pack.status !== 0) process.exit(pack.status || 1);
  require('./wechat-assets.cjs').finish(path.join(root, 'dist/build/mp-weixin'));
}
process.exit(result.status ?? 1);
