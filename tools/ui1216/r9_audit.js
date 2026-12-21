async (selector) => {
  const visible = el => {
    const rect = el.getBoundingClientRect();
    return rect.width > 0 && rect.height > 0 && getComputedStyle(el).visibility === 'visible';
  };
  const body = [...document.querySelectorAll('uni-page-body')].filter(visible).at(-1);
  if (!body) throw new Error('没有可见的 uni-page-body');
  // uni-app creates the CSS background of a lazy image asynchronously. Expose
  // lower rows, then restore the top before taking measurements and capturing.
  const emptyImage = el => !el.querySelector('img[src]') &&
      ![...el.children, el].some(child => getComputedStyle(child).backgroundImage.includes('url('));
  const missing = () => [...body.querySelectorAll('uni-image')].filter(el => visible(el) && emptyImage(el));
  const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
  if (missing().length) {
    const end = performance.now() + 6000;
    for (let y = innerHeight * 0.8; y < document.documentElement.scrollHeight &&
         performance.now() < end && missing().length; y += innerHeight * 0.8) {
      scrollTo(0, y);
      await wait(90);
    }
    scrollTo(0, 0);
    while (performance.now() < end && missing().length) await wait(120);
    await wait(160);
  }
  const label = el => el.localName + (el.classList.length ? '.' + [...el.classList].slice(0, 3).join('.') : '');
  const width = document.documentElement.clientWidth;
  const overflow = new Set(), urls = new Set(), broken = new Set();
  const bodyText = body.innerText.replace(/\s+/g, '');
  const content = [...body.querySelectorAll(selector)].filter(visible);
  // Check actual text and controls. Scrollable tracks, clipped decorations and swiper clones
  // may legitimately extend beyond the screen, and are excluded from edge checks.
  function clipped(el) {
    for (let p = el.parentElement; p && p !== body; p = p.parentElement) {
      const r = p.getBoundingClientRect();
      if (p.matches('uni-swiper,uni-scroll-view') ||
          (getComputedStyle(p).overflowX !== 'visible' && r.left >= -2 && r.right <= width + 2)) return true;
    }
    return false;
  }
  for (const el of document.querySelectorAll('uni-page-body *,uni-tabbar *')) {
    if (el instanceof HTMLImageElement) {
      const src = el.currentSrc || el.getAttribute('src');
      if (src) urls.add(new URL(src, document.baseURI).href);
      else if (visible(el)) broken.add(label(el) + ' (no src)');
    }
    if (!visible(el)) continue;
    const style = getComputedStyle(el);
    for (const m of style.backgroundImage.matchAll(/url\("([^"]+)"\)/g)) urls.add(m[1]);
    if (el.matches('uni-image') && emptyImage(el)) {
      broken.add(label(el) + ' (no image)');
    }
    const r = el.getBoundingClientRect();
    const text = [...el.childNodes].some(n => n.nodeType === Node.TEXT_NODE && n.nodeValue.trim());
    if (!text && !el.matches('input,textarea,uni-button,uni-image,uni-input')) continue;
    if (r.right <= 0 || r.left >= width || clipped(el)) continue;
    if (r.left < -2 || r.right > width + 2) {
      overflow.add(label(el) + ' [' + Math.floor(r.left) + ', ' + Math.ceil(r.right) + ']');
    }
    if (text && el.clientWidth && el.scrollWidth > el.clientWidth + 2 &&
        style.overflowX === 'visible' && style.textOverflow !== 'ellipsis' &&
        r.left + el.scrollWidth > width + 2) overflow.add(label(el) + ' (text)');
  }
  const pending = new Set(urls);
  const checked = Promise.all([...urls].map(async src => {
    const im = new Image();
    im.src = src;
    try {
      await im.decode();
      if (!im.naturalWidth || !im.naturalHeight) broken.add(src);
    } catch { broken.add(src); }
    pending.delete(src);
  }));
  await Promise.race([checked, new Promise(resolve => setTimeout(resolve, 6000))]);
  for (const src of pending) broken.add(src);
  const clean = src => src.startsWith('data:') ? 'data:image' : src.replace(location.origin, '').split('?')[0].slice(0, 128);
  return {
    viewport: width, scrollWidth: Math.max(document.documentElement.scrollWidth, document.body.scrollWidth),
    markers: content.length, text: bodyText, images: urls.size,
    broken: [...broken].map(clean), overflow: [...overflow].slice(0, 12),
  };
}
