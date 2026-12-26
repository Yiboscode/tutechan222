import jsQR from 'jsqr';
import { scanTicket } from './model.js';

// H5 only. Decode the camera or photo picker output locally, without uploading the image.
export async function readTicketPhoto(file, url) {
  if (!file || file.size > 16 * 1024 * 1024 || !url?.startsWith('blob:'))
    throw new Error('请选择 16 MB 以内的水票照片');
  const image = new Image();
  await new Promise((resolve, reject) => {
    image.onload = resolve;
    image.onerror = () => reject(new Error('无法读取照片，请重新拍照或输入票码'));
    image.src = url;
  });
  const canvas = document.createElement('canvas');
  const ratio = Math.min(1, 1600 / Math.max(image.naturalWidth, image.naturalHeight));
  canvas.width = Math.max(1, Math.round(image.naturalWidth * ratio));
  canvas.height = Math.max(1, Math.round(image.naturalHeight * ratio));
  const context = canvas.getContext('2d');
  context.drawImage(image, 0, 0, canvas.width, canvas.height);
  const pixels = context.getImageData(0, 0, canvas.width, canvas.height);
  const raw = jsQR(pixels.data, pixels.width, pixels.height)?.data;
  if (!raw || raw.length > 512 || /^[A-Za-z0-9_-]+$/.test(raw))
    throw new Error('未识别到水票二维码，请对准单个核销码重拍');
  return scanTicket(raw);
}
