// Emit device-sized copies only at package time. Keep Figma's exported files intact.
const fs = require('node:fs');
const path = require('node:path');
const Jimp = require('jimp');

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

module.exports = { packBrand };
if (require.main === module) {
  const job = process.argv[2] === 'mp-weixin'
    ? packBrand(path.resolve(__dirname, '../dist/build/mp-weixin')) : tabIcon();
  job.catch((err) => { console.error(err); process.exitCode = 1; });
}
