<template>
  <view class="identity">
    <view class="person"
      ><text class="dot"></text
      ><text>{{ me.name }} · {{ me.department || roles[me.role] }}</text></view
    >
    <picker
      v-if="local && options.length > 1"
      :value="index"
      :range="options"
      range-key="label"
      @change="change"
    >
      <view class="switch">模拟身份 ﹀</view>
    </picker>
    <text v-else class="switch">{{ local ? '模拟数据' : '业务后台' }}</text>
  </view>
</template>
<script setup>
  import { computed } from 'vue';
  import { actors } from './preview.js';
  import { chooseActor } from './work.js';
  import { access, roles } from './model.js';
  const props = defineProps({ me: Object, local: Boolean, job: String });
  const emit = defineEmits(['change']);
  const options = computed(() => actors.filter((a) => access(a, props.job)));
  const index = computed(() =>
    Math.max(
      0,
      options.value.findIndex((a) => a.id === props.me.id),
    ),
  );
  function change(e) {
    const a = options.value[Number(e.detail.value)];
    if (a && a.id !== props.me.id) {
      chooseActor(a.id);
      emit('change');
    }
  }
</script>
<style scoped>
  .identity,
  .person {
    display: flex;
    align-items: center;
    gap: 12rpx;
  }
  .identity {
    justify-content: space-between;
    margin: 0 5rpx 16rpx 6rpx;
    font-size: 24rpx;
    color: #42675d;
  }
  .person {
    flex: 1;
    min-width: 0;
    overflow-wrap: anywhere;
  }
  .dot {
    width: 12rpx;
    height: 12rpx;
    flex-shrink: 0;
    border-radius: 50%;
    background: #159b7a;
  }
  .switch {
    color: #08786d;
    font-weight: 600;
    font-size: 24rpx;
    display: block;
    padding: 8rpx 0;
  }
</style>
