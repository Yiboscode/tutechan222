<template>
  <view class="product-guide">
    <view v-for="item in sections" :key="item.id" class="guide-section">
      <button class="guide-toggle ly-between" :aria-expanded="expanded.includes(item.id)" @tap="toggle(item.id)">
        <view class="ly-row ly-gap"><uni-icons :type="item.icon" size="20" color="#0a7666" /><text>{{ item.title }}</text></view>
        <uni-icons :type="expanded.includes(item.id) ? 'up' : 'down'" size="16" color="#548478" />
      </button>

      <view v-if="expanded.includes(item.id)" class="guide-panel">
        <template v-if="item.id === 'purchase'">
          <text v-for="note in purchaseNotes" :key="note" class="guide-note">{{ note }}</text>
        </template>
        <template v-else-if="item.id === 'pump'">
          <view v-for="(step, index) in instructions" :key="step.title" class="guide-step">
            <text class="guide-number">{{ index + 1 }}</text>
            <view class="ly-grow"><view class="ly-strong">{{ step.title }}</view><text class="guide-copy">{{ step.copy }}</text>
              <image :src="reference + 'pump-' + (index + 1) + '.jpg'" mode="widthFix" class="guide-illustration" /></view>
          </view>
        </template>
        <template v-else-if="item.id === 'scenes'">
          <view class="guide-scenes">
            <view v-for="scene in scenes" :key="scene.title" class="guide-scene">
              <image :src="reference + scene.image" mode="aspectFill" class="guide-scene-photo" />
              <view class="guide-scene-copy"><text class="ly-strong">{{ scene.title }}</text><text class="guide-copy">{{ scene.copy }}</text></view>
            </view>
          </view>
        </template>
        <template v-else>
          <view class="guide-capacity ly-between">
            <view><text class="guide-copy">本款容量</text><view class="ly-title">{{ volumeLabel(capacity) }}</view></view>
            <view v-if="measuredSize"><text class="guide-copy">标注外部尺寸</text><text class="ly-strong">{{ measuredSize }}</text></view>
          </view>
          <text class="guide-note">选型时量出放置位置的宽度和高度，并给抽水器、换桶和接杯留出空间。外部尺寸以商品标注为准。</text>
          <text class="guide-note">饮用人数少时优先选择更容易搬动和更换的容量；集中饮水时比较单桶体积与补水频率。</text>
          <view v-if="capacity === 12500 || capacity === 15000" class="guide-size-illustration">
            <image class="guide-size-image" :src="reference + 'barrel-size.jpg'" mode="widthFix" /><text class="guide-copy">参考页面的 12.5 L / 15 L 包装尺寸示意。</text>
          </view>
        </template>
      </view>
    </view>
  </view>
</template>

<script setup>
import { computed, ref } from 'vue';
import { productType, productVolume, REFERENCE_MEDIA, volumeLabel } from '@/mock/shop.js';

const props = defineProps({ product: { type: Object, required: true } });
const expanded = ref(['purchase', 'pump', 'scenes', 'measure']);
const reference = REFERENCE_MEDIA;
const capacity = computed(() => productVolume(props.product));
const isBarrel = computed(() => props.product.category === '桶装水' && capacity.value >= 4000);
const type = computed(() => productType(props.product));
const sections = computed(() => [
  { id: 'purchase', title: '购买须知', icon: 'info' },
  ...(isBarrel.value ? [
    { id: 'pump', title: '抽水器使用步骤', icon: 'list' },
    { id: 'scenes', title: '使用场景', icon: 'home' },
    { id: 'measure', title: '容量与尺寸选型', icon: 'loop' },
  ] : []),
]);
const notes = {
  physical: ['先核对规格、件数和收货地址。可用配送范围以提交订单时的提示为准。', '确认外包装与商品信息后再签收。订单详情可查看配送进度及提交售后。'],
  water_card: ['付款前选择水卡核销门店。购买后进入「水票水卡」查看可用桶数和有效期。', '按所选门店的服务范围使用，电子水卡无需填写收货地址。'],
  digital: ['下单后查看订单中的使用说明和电子权益。'],
};
const purchaseNotes = computed(() => notes[type.value] || notes.digital);
const measuredSize = computed(() => {
  const size = props.product.dimensions;
  const height = Number(size?.heightCm);
  const width = Number(size?.widthCm);
  return height > 0 && width > 0 ? `高 ${height} cm × 宽 ${width} cm` : '';
});
const instructions = [
  { title: '摆稳水桶', copy: '选干净、平坦且承重充足的位置。打开封口前先清洁双手和桶口外侧。' },
  { title: '按说明安装', copy: '确认抽水器和桶口适配，按配件说明装好吸水管，再固定抽水器。' },
  { title: '接水并清洁', copy: '杯口放在出水口下方，按说明接水。使用后保持出水口干净，定期清洁配件。' },
];
const scenes = [
  { title: '小型办公室', copy: '集中摆放在茶水区，按使用频率补水。', image: 'scene-office.jpg' },
  { title: '会议招待', copy: '提前备水，用托盘分放水杯。', image: 'scene-meeting.jpg' },
  { title: '家庭日常', copy: '厨房或餐边柜，兼顾换桶和接水空间。', image: 'scene-home.jpg' },
  { title: '宿舍和租住', copy: '先核对柜面承重与空间，再选合适容量。', image: 'scene-dorm.jpg' },
];

function toggle(id) {
  expanded.value = expanded.value.includes(id) ? expanded.value.filter((value) => value !== id) : [...expanded.value, id];
}
</script>

<style scoped lang="scss">
.product-guide { margin-top: 24rpx; }
.guide-section { border-top: 1rpx solid #dce9e5; }
.guide-toggle { width: 100%; gap: 12rpx; margin: 0; padding: 20rpx 0; border-radius: 0; background: transparent; text-align: left; color: #183b37; font-weight: 690; font-size: 27rpx; line-height: 1.4; }
.guide-toggle::after { border: none; }
.guide-panel { padding: 0 0 20rpx; }
.guide-note, .guide-copy { color: #516e65; display: block; font-size: 24rpx; line-height: 1.6; }
.guide-note + .guide-note { margin-top: 12rpx; }
.guide-step { display: flex; align-items: flex-start; gap: 14rpx; margin-top: 16rpx; padding: 18rpx 0; border-top: 1rpx solid #efefef; }
.guide-number { flex: 0 0 40rpx; height: 40rpx; display: grid; place-items: center; border-radius: 50%; font-size: 22rpx; background: #d8eee4; color: #0a7666; font-weight: 720; }
.guide-illustration { width: 100%; margin-top: 13rpx; }
.guide-scene-photo { display: block; width: 100%; height: 240rpx; background: #fff; }
.guide-scenes { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: 6rpx; margin-top: 12rpx; }
.guide-scene { overflow: hidden; background: #f4f4f4; }
.guide-scene-copy { padding: 12rpx; }
.guide-capacity { margin-bottom: 14rpx; padding: 17rpx; background: #eff7f2; border-radius: 14rpx; gap: 15rpx; }
.guide-size-illustration { margin-top: 20rpx; }
.guide-size-illustration .guide-size-image { display: block; width: 100%; }
</style>
