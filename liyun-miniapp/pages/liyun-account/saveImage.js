export function saveImage(file, name) {
  if (!file) return;
  // #ifdef H5
  const link = document.createElement('a');
  link.href = file;
  link.download = name + '.png';
  document.body.appendChild(link);
  link.click();
  link.remove();
  // #endif
  // #ifndef H5
  uni.saveImageToPhotosAlbum({
    filePath: file,
    success: () => uni.showToast({ title: '已保存到相册', icon: 'success' }),
    fail: () => uni.showToast({ title: '保存失败，请检查相册权限后重试', icon: 'none' }),
  });
  // #endif
}
