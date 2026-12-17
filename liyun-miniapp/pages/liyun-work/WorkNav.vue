<template>
  <view class="crew-pad">
    <view class="crew-dock">
      <button
        v-for="entry in entries"
        :key="entry.key"
        :class="['crew-link', { 'is-main': entry.main, 'crew-current': entry.key === current }]"
        :aria-label="entry.label"
        :aria-current="entry.key === current ? 'page' : ''"
        :disabled="busy"
        @tap="visit(entry)"
      >
        <view class="crew-mark">
          <uni-icons
            :type="entry.icon"
            :size="entry.main ? 26 : 23"
            :color="entry.main ? '#fff' : entry.key === current ? '#087765' : '#58706f'"
          />
          <text
            v-if="entry.key === 'pending' && pending > 0 && entry.key !== current"
            class="crew-count"
            >{{ pending > 99 ? '99+' : pending }}</text
          >
        </view>
        {{ entry.label }}
      </button>
    </view>
  </view>
</template>
<script setup>
  import { computed } from 'vue';
  import { workTabs } from './navigation.js';
  import { enter, openPage, root, preview } from './work.js';
  const props = defineProps({
    me: Object,
    current: String,
    busy: Boolean,
    pending: Number,
    guard: Function,
  });
  const entries = computed(() => workTabs(props.me));
  async function visit(entry) {
    if (props.busy || props.current === entry.key) return;
    if (props.guard && !(await props.guard())) return;
    if (preview() && ['store', 'merchant', 'manage', 'channel'].includes(entry.key)) {
      enter(entry.key, props.me, true);
      return;
    }
    // Keep repeated dock taps from pushing pages. An existing desk can just be revealed.
    const stack = getCurrentPages();
    if (
      entry.key === 'hub' &&
      stack.length > 1 &&
      stack[stack.length - 2].route === 'pages/liyun-work/index'
    ) {
      uni.navigateBack({ delta: 1 });
      return;
    }
    openPage(root + entry.target, props.current !== 'hub');
  }
</script>
<style scoped>
  .crew-pad {
    height: 86rpx;
  }
  .crew-dock {
    position: fixed;
    bottom: 0;
    left: 0;
    right: 0;
    z-index: 88;
    display: flex;
    background: #fff;
    padding: 6rpx 9rpx calc(8rpx + env(safe-area-inset-bottom));
    border-top: 1rpx solid #e6eee9;
    box-shadow: 0 -8rpx 36rpx rgba(23, 65, 58, 0.045);
    align-items: flex-end;
  }
  button.crew-link {
    color: #566f6e;
    position: relative;
    display: flex;
    align-items: center;
    justify-content: flex-end;
    flex: 1;
    flex-direction: column;
    gap: 2rpx;
    min-height: 94rpx;
    margin: 0;
    background: transparent;
    font-size: 22rpx;
    font-weight: 500;
    line-height: 34rpx;
    overflow: visible;
    border: 0;
    border-radius: 0;
    padding: 0 0 2rpx;
    letter-spacing: 0;
  }
  button.crew-link:after {
    border: 0;
  }
  button.crew-current {
    color: #05725f;
    font-weight: 700;
  }
  .crew-mark {
    height: 50rpx;
    min-width: 66rpx;
    display: flex;
    justify-content: center;
    align-items: center;
    border-radius: 38rpx;
    position: relative;
  }
  .crew-current .crew-mark {
    background: #dcf7ec;
  }
  .is-main .crew-mark {
    position: absolute;
    bottom: 41rpx;
    width: 88rpx;
    height: 88rpx;
    border: 7rpx solid white;
    border-radius: 100%;
    background: linear-gradient(145deg, #1cb896, #007864 85%);
    box-shadow: 0 6rpx 16rpx #02725424;
    box-sizing: border-box;
  }
  .crew-count {
    position: absolute;
    top: -8rpx;
    right: -10rpx;
    border-radius: 32rpx;
    padding: 0 9rpx;
    min-width: 12rpx;
    background: #dc5645;
    color: white;
    font-size: 20rpx;
    line-height: 29rpx;
    white-space: nowrap;
    border: 2rpx solid white;
  }
  button.crew-link:active {
    opacity: 0.66;
  }
  @media (max-width: 345px) {
    .crew-mark {
      height: 54rpx;
    }
    .is-main .crew-mark {
      width: 90rpx;
      height: 90rpx;
    }
    button.crew-link {
      font-size: 24rpx;
      min-height: 98rpx;
    }
  }
</style>
