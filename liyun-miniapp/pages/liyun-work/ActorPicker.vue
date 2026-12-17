<template>
  <view class="role-overlay" @tap.self="dismiss">
    <view class="role-menu">
      <view class="spread">
        <text class="strong">选择模拟身份</text>
        <button class="role-cancel" aria-label="关闭身份选择" @tap="dismiss"
          ><uni-icons type="closeempty" size="22" color="#415c58"
        /></button>
      </view>
      <text class="muted">仅切换本机模拟数据。业务账号的岗位由后台授权。</text>
      <view class="role-groups">
        <button
          v-for="t in clients"
          :key="t[0]"
          :class="['role-filter', { selected: group === t[0] }]"
          @tap="group = t[0]"
          >{{ t[1] }}</button
        >
      </view>
      <scroll-view scroll-y class="role-items">
        <view
          role="button"
          v-for="a in options"
          :key="a.id"
          :class="['role-item', { picked: me?.id === a.id }]"
          @tap="change(a)"
        >
          <view class="role-face">{{ a.name.slice(0, 1) }}</view>
          <view class="grow"
            ><text class="role-title">{{ personTitle(a) }}</text
            ><text class="muted">{{ a.name }}</text></view
          >
          <uni-icons
            :type="me?.id === a.id ? 'checkbox-filled' : 'arrow-right'"
            :color="me?.id === a.id ? '#027564' : '#69837c'"
            size="21"
          />
        </view>
      </scroll-view>
    </view>
  </view>
</template>
<script setup>
  import { computed, ref } from 'vue';
  import { actors } from './preview.js';
  import { chooseActor, preview } from './work.js';
  import { clients, personTitle, family } from './navigation.js';
  const props = defineProps({ me: Object, initial: String });
  const emit = defineEmits(['close', 'change']);
  const group = ref(props.initial || family(props.me));
  const options = computed(() => actors.filter((a) => family(a) === group.value));
  const dismiss = () => emit('close');
  function change(actor) {
    if (!preview()) return dismiss();
    chooseActor(actor.id);
    emit('change');
  }
</script>
<style scoped>
  .role-overlay {
    position: fixed;
    inset: 0;
    background: #0a27286b;
    display: flex;
    align-items: flex-end;
    z-index: 991;
  }
  .role-menu {
    width: 100%;
    padding: 27rpx 26rpx calc(24rpx + env(safe-area-inset-bottom));
    border-radius: 36rpx 36rpx 0 0;
    background: white;
    max-height: 89vh;
    box-sizing: border-box;
  }
  .role-menu .spread {
    display: flex;
    align-items: center;
    justify-content: space-between;
  }
  .role-menu .strong {
    font-size: 34rpx;
    font-weight: 700;
    color: #153e3a;
  }
  .role-menu .muted {
    font-size: 24rpx;
    color: #56736e;
    line-height: 1.6;
  }
  .role-menu .role-item {
    box-sizing: border-box;
  }
  .role-cancel,
  .role-filter,
  .role-item {
    font-size: 25rpx;
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 16rpx;
    color: #304e4c;
    margin: 0;
    padding: 0;
    background: none;
    line-height: 1.5;
    border: none;
  }
  .role-cancel:after,
  .role-filter:after,
  .role-item:after {
    border: 0;
  }
  .role-cancel {
    width: 72rpx;
    height: 70rpx;
  }
  .role-groups {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 10rpx;
    margin: 24rpx 0 14rpx;
  }
  .role-filter {
    padding: 16rpx 5rpx;
    background: #f2f6f5;
    font-weight: 600;
    border-radius: 17rpx;
  }
  .role-filter.selected {
    background: #076f60;
    color: white;
  }
  .role-items {
    height: 49vh;
  }
  .role-item {
    display: flex;
    justify-content: flex-start;
    width: 100%;
    text-align: left;
    padding: 20rpx 14rpx;
    border-bottom: 1rpx solid #edf3f1;
    border-radius: 0;
  }
  .role-item.picked {
    background: #eaf9f3;
    border-radius: 20rpx;
  }
  .role-item .grow {
    flex: 1;
  }
  .role-face {
    width: 70rpx;
    line-height: 70rpx;
    border-radius: 50%;
    background: #ccf0e0;
    color: #075948;
    text-align: center;
    font-weight: 700;
    font-size: 28rpx;
  }
  .role-title {
    font-size: 28rpx;
    font-weight: 650;
    color: #163936;
    display: block;
  }
  .role-item .muted {
    display: block;
    font-size: 24rpx;
    color: #526e69;
  }
</style>
