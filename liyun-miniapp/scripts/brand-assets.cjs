// Emit device-sized copies only at package time. Keep Figma's exported files intact.
const fs = require('node:fs');
const path = require('node:path');
const Jimp = require('jimp');
const { createHash } = require('node:crypto');

const source = path.resolve(__dirname, '../static');
const sizes = {
  'liyun/figma/member-wave.jpg': 900, 'liyun/figma/spring-mascot.jpg': 216, 'liyun/figma/hello.png': 240,
  'liyun/figma/tea-leaves.jpg': 800, 'liyun/figma/ticket-water.jpg': 760,
  'liyun/figma/water-card.jpg': 800, 'liyun/figma/water-guide.png': 222,
  'ly-home/dragon.png': 400,
};

async function encode(name, width, mime) {
  const image = await Jimp.read(path.join(source, name));
  if (image.bitmap.width > width) image.resize(width, Jimp.AUTO);
  image.quality(88);
  return new Promise((resolve, reject) => image.getBuffer(mime, (err, bytes) => err ? reject(err) : resolve(bytes)));
}

async function packBrand(output) {
  const folder = path.join(output, 'static');
  let total = 0;
  for (const [name, width] of Object.entries(sizes)) {
    const dest = path.join(folder, name);
    const original = fs.readFileSync(path.join(source, name));
    if (!fs.readFileSync(dest).equals(original)) throw Error('Brand asset mismatch: ' + name);
    const encoded = await encode(name, width, name.endsWith('.jpg') ? Jimp.MIME_JPEG : Jimp.MIME_PNG);
    if (encoded.length < original.length) fs.writeFileSync(dest, encoded);
    total += Math.min(encoded.length, original.length);
  }
  console.log('Local WeChat brand assets:', total, 'bytes');
}

async function tabIcon() {
  const icon = await encode('liyun/figma/spring-mascot.jpg', 90, Jimp.MIME_PNG);
  if (icon.length > 40 * 1024) throw Error('Tab icon exceeds 40 KiB');
  fs.writeFileSync(path.join(source, 'liyun/tabs/discover-mascot.png'), icon);
}

// Render the WeChat print layer once for all canvases. Derive ink coverage
// from the official 720px artwork, never resample or regenerate its code.
async function ticketInk() {
  const folder = path.resolve(__dirname, '../pages/liyun-water/static/print');
  const original = fs.readFileSync(path.join(folder, 'wechat-mini-code.png'));
  if (createHash('sha256').update(original).digest('hex') !==
      'c6556092c9348321a8474f758f505aec5c01103e6c916b3a9ce72d9fc722acd3')
    throw Error('Check the new WeChat logo and mark bounds before rendering');
  const image = await Jimp.read(original);
  const { width, height, data } = image.bitmap;
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      const i = (y * width + x) * 4;
      const radius = Math.hypot(x - 359.5, y - 359.5);
      if (radius <= 142) continue; // Full-color center, including its lettering.
      // Ink is black for the spokes and #07c160 for the WeChat glyph.
      // Keep the negative space in the glyph clear like the rest of the paper.
      const coverage = data[i + 1] > data[i] ? 248 : 255;
      const alpha = radius < 334 ? Math.round((255 - data[i]) * 255 / coverage) : 0;
      data[i] = data[i + 1] = data[i + 2] = 255;
      data[i + 3] = Math.min(255, alpha);
    }
  }
  const bytes = await new Promise((resolve, reject) =>
    image.getBuffer(Jimp.MIME_PNG, (err, png) => err ? reject(err) : resolve(png)));
  const admin = path.resolve(__dirname, '../../liyun-admin-web/src/liyun/assets');
  for (const dir of [folder, admin]) {
    if (fs.existsSync(dir)) fs.writeFileSync(path.join(dir, 'wechat-mini-code-white.png'), bytes);
  }
}

module.exports = { packBrand };
if (require.main === module) {
  const job = process.argv[2] === 'ticket-ink' ? ticketInk() : process.argv[2] === 'mp-weixin'
    ? packBrand(path.resolve(__dirname, '../dist/build/mp-weixin')) : tabIcon();
  job.catch((err) => { console.error(err); process.exitCode = 1; });
}
