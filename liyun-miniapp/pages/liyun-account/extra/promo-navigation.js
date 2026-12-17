import { ACCOUNT } from '../useAccount.js';

// When opening from the desk, return to its selected code instead of stacking another copy.
export function showDesk() {
  const stack = getCurrentPages();
  const path = ACCOUNT + 'promotion';
  for (let i = stack.length - 2; i >= 0; i--) {
    const page = stack[i];
    const options = page.options || page.$page?.options || {};
    if (page.route === path.slice(1) && !options.view && !options.role && !options.ref) {
      uni.navigateBack({ delta: stack.length - 1 - i });
      return;
    }
  }
  if (stack[stack.length - 1]?.route === path.slice(1)) uni.redirectTo({ url: path });
  else uni.navigateTo({ url: path });
}
