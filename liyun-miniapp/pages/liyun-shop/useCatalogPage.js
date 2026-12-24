import { ref } from 'vue';
import { onShow } from '@dcloudio/uni-app';
import { liveMall } from '../mall-mode.js';

// Register the page hooks on each route so cached tabs refresh after login or a city change.
export function useCatalogPage() {
  const online = ref(liveMall());
  const revision = ref(0);
  const scrollTop = ref(0);
  // The WeChat compiler only detects onPageScroll when registered in the page SFC.
  function trackScroll(event) { scrollTop.value = event.scrollTop; }
  onShow(() => {
    online.value = liveMall();
    revision.value = online.value ? revision.value + 1 : 0;
  });
  return { online, revision, scrollTop, trackScroll };
}
