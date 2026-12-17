import { ref } from 'vue';
import { onBackPress, onHide } from '@dcloudio/uni-app';

// A preview is local to one visible page. Never revive a previously selected customer's address.
export function useRidePreview() {
  const target = ref(null);
  onHide(() => {
    target.value = null;
  });
  // #ifdef H5
  onBackPress(() => {
    if (!target.value) return false;
    target.value = null;
    return true;
  });
  // #endif
  return target;
}
