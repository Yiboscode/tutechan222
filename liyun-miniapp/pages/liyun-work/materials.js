import { connection, preview } from './work.js';
import { createKey } from './model.js';

// Simulation keeps the picture only in this process. Persistent form state contains opaque IDs.
const temporary = new Map();
const limit = 5 * 1024 * 1024;
const valid = (id) => /^m_[0-9a-f]{32}$/.test(id);

export function choosePictures(count) {
  return new Promise((resolve, reject) =>
    uni.chooseImage({
      count,
      sizeType: ['compressed'],
      sourceType: ['camera', 'album'],
      success(res) {
        const list = res.tempFilePaths.map((src, i) => {
          const item = res.tempFiles?.[i];
          return { src, size: item?.size || 0, file: item };
        });
        if (list.length > count) return reject(new Error('请减少所选图片数量'));
        if (list.some((p) => !p.src || p.size > limit))
          return reject(new Error('单张图片不能超过 5 MB'));
        resolve(list);
      },
      fail: (error) =>
        String(error?.errMsg || '').includes('cancel')
          ? resolve([])
          : reject(new Error('无法选取图片，请检查相机或相册授权')),
    }),
  );
}

async function upload(item, kind) {
  if (preview()) {
    const id = 'local-' + createKey();
    if (temporary.size >= 24) temporary.delete(temporary.keys().next().value);
    temporary.set(id, item.src);
    return id;
  }
  const { base, token } = connection();
  const options = {};
  // #ifdef H5
  if (item.file instanceof Blob) options.file = item.file;
  if (item.src.startsWith('data:image/png;base64,')) {
    const bytes = Uint8Array.from(atob(item.src.split(',')[1]), (c) => c.charCodeAt(0));
    options.file = new Blob([bytes], { type: 'image/png' });
  }
  // #endif
  return new Promise((resolve, reject) =>
    uni.uploadFile({
      url: base + '/media',
      name: 'file',
      filePath: item.src,
      ...options,
      timeout: 30000,
      formData: { kind },
      header: { Authorization: 'Bearer ' + token },
      success(res) {
        let data;
        try {
          data = typeof res.data === 'string' ? JSON.parse(res.data) : res.data;
        } catch {}
        if (res.statusCode === 200 && valid(data?.data?.id) && data.data.kind === kind)
          return resolve(data.data.id);
        const error = new Error(data?.error?.message || '图片上传失败，请重新选择 JPEG 或 PNG');
        error.status = res.statusCode;
        reject(error);
      },
      fail: () => reject(new Error('上传凭证未成功，请检查连接后重试')),
    }),
  );
}

export async function submitPictures(list, kind) {
  const ids = [];
  for (const item of list) {
    if (!item.id) item.id = await upload(item, kind);
    if (!preview() && !valid(item.id)) throw new Error('请重新选择凭证');
    ids.push(item.id);
  }
  return ids;
}

export async function downloadPicture(id) {
  if (preview()) {
    if (temporary.has(id)) return temporary.get(id);
    throw new Error('模拟图片已过期');
  }
  if (!valid(id)) throw new Error('凭证编号无效');
  const { base, token } = connection();
  return new Promise((resolve, reject) =>
    uni.downloadFile({
      url: base + '/media/' + id,
      header: { Authorization: 'Bearer ' + token },
      timeout: 18000,
      success(res) {
        if (res.statusCode === 200 && res.tempFilePath) return resolve(res.tempFilePath);
        reject(new Error('无权查看或图片已失效'));
      },
      fail: () => reject(new Error('读取失败，点击重试')),
    }),
  );
}

export function releaseImage(src) {
  // #ifdef H5
  if (src?.startsWith('blob:')) URL.revokeObjectURL(src);
  // #endif
}
