<template>
  <SuPopup :show="open" type="bottom" :round="9" background-color="#ffffff" mask-background-color="rgba(0,0,0,.69)" @close="$emit('close')">
    <view class="ly-sheet auth-sheet">
      <template v-if="privacyOpen">
        <view class="ly-subtitle auth-privacy-title">本机隐私说明</view>
        <view class="auth-privacy-copy">授权状态、购物车和订单记录保存在当前设备。模拟登录不会获取微信账号资料，模拟支付不会扣款。</view>
        <button class="ly-button auth-button" @tap="privacyOpen = false">确定</button>
      </template>
      <template v-else>
      <view class="ly-between ly-sheet-head">
        <view class="ly-row ly-gap"><image class="auth-mark" src="/static/liyun/reference-shop/login-mark.jpg" mode="aspectFit" /><text class="ly-subtitle">天源森泉官方商城 登录</text></view>
        <view class="ly-close" aria-label="关闭" @tap="$emit('close')"><uni-icons type="closeempty" size="21" color="#627976" /></view>
      </view>
      <button class="ly-button auth-button" @tap="authorize">授权登录</button>
      <view class="ly-row ly-gap auth-consent" @tap="consent = !consent">
        <view class="ly-check" :class="{ 'ly-checked': consent }"><text v-if="consent">✓</text></view>
        <text class="ly-muted">我已阅读并同意<text class="auth-privacy" @tap.stop="privacyOpen = true">本机隐私说明</text></text>
      </view>
      <text v-if="consentRequired && !consent" class="auth-error" role="alert">请先阅读并同意隐私说明</text>
      </template>
    </view>
  </SuPopup>
</template>

<script setup>
import SuPopup from '@/sheep/ui/su-popup/su-popup.vue';
import { ref, watch } from 'vue';

const props = defineProps({ open: Boolean });
const emit = defineEmits(['confirm', 'close']);
const consent = ref(false);
const privacyOpen = ref(false);
const consentRequired = ref(false);
watch(() => props.open, (open) => {
  if (open) return;
  consent.value = false;
  privacyOpen.value = false;
  consentRequired.value = false;
});
function authorize() {
  if (!consent.value) { consentRequired.value = true; return; }
  emit('confirm');
}
</script>

<style lang="scss" scoped>
.auth-sheet { padding: 28rpx 27rpx 55rpx; border-radius: 15rpx 15rpx 0 0; color: #222; }
.auth-sheet .ly-sheet-head { margin-bottom: 52rpx; }
.auth-sheet .ly-subtitle { color: #222; }
.auth-mark { height: 41rpx; width: 41rpx; }
.auth-button { width: 100%; background: #08be63; min-height: 78rpx; border-radius: 7rpx; font-size: 27rpx; }
.auth-consent { margin-top: 24rpx; gap: 11rpx; }
.auth-consent .ly-check { flex-basis: 26rpx; width: 26rpx; height: 26rpx; border-color: #d7d7d7; color: #fff; }
.auth-consent .ly-checked { background: #08be63; border-color: #08be63; }
.auth-privacy { color: #5988b6; }
.auth-privacy-title { margin: 0 0 22rpx; }
.auth-privacy-copy { margin-bottom: 28rpx; line-height: 1.7; }
.auth-error { display: block; color: #da2919; font-size: 22rpx; margin-top: 14rpx; }
</style>
