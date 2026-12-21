import { ref } from 'vue';
import { liveMall } from '../mall-mode.js';

// A bookmarked demo page can return from the background with the server enabled.
// Recheck on show and before applying a change, including after a native dialog.
export function useDemoOrder() {
  const online = ref(liveMall());
  function inDemo() {
    online.value = liveMall();
    return !online.value;
  }
  return { online, inDemo };
}
