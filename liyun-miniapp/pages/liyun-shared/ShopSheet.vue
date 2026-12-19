<template>
  <view class="work veil" @tap.self="dismiss">
    <view class="drawer">
      <view class="spread"
        ><text class="strong">{{ title }}</text
        ><text class="link" @tap="dismiss">关闭</text></view
      >
      <slot />
    </view>
  </view>
</template>
<script setup>
  const props = defineProps({ title: String, busy: Boolean });
  const emit = defineEmits(['close']);
  const dismiss = () => {
    if (!props.busy) emit('close');
  };
</script>
<style scoped lang="scss">
  $work-component: true;
  @import '../liyun-work/work.scss';
  .work.veil {
    position: fixed;
    inset: 0;
    min-height: auto;
    padding: 0;
    background: #06251f77;
    z-index: 1002;
    display: flex;
    align-items: flex-end;
  }
  .drawer {
    width: 100%;
    max-height: 82vh;
    overflow-y: auto;
    background: white;
    padding: 32rpx 32rpx calc(40rpx + env(safe-area-inset-bottom));
    border-radius: 32rpx 32rpx 0 0;
  }
</style>
