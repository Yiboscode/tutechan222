<template>
  <view class="card-story">
    <view class="story-guide-hero">
      <image
        class="story-banner"
        :src="waterReferenceImage('tutorial-title')"
        mode="widthFix"
        aria-label="购买电子水卡后如何使用"
      />
      <view class="story-panel project-guide">
        <text class="story-title">从购买到交水</text>
        <view v-for="(step, index) in waterUseSteps" :key="step.title" class="story-step">
          <text class="step-mark">{{ index + 1 }}</text>
          <view
            ><text class="step-title">{{ step.title }}</text
            ><text class="story-body">{{ step.text }}</text></view
          >
        </view>
        <button class="story-action" @tap="$emit('wallet')">打开我的水票</button>
      </view>
    </view>
    <image
      class="story-banner"
      :src="waterReferenceImage('benefit')"
      mode="widthFix"
      lazy-load
      aria-label="按次送货，无需囤货"
      @tap="preview('benefit')"
    />
    <view class="story-panel story-intro">
      <text class="story-title">{{ offer.name }}</text>
      <text class="story-body"
        >购买一套，水票钱包增加 {{ facts.total }} 桶额度，其中实购 {{ offer.paid }} 桶、赠
        {{ offer.bonus }} 桶。一次购买，按实际用水逐次核销。</text
      >
      <view class="story-benefits"
        ><text class="benefit">门店履约</text><text class="benefit">分次核销</text><text class="benefit">{{ facts.validDays }} 天有效</text></view
      >
      <image
        class="story-mascot"
        :src="waterReferenceImage('mascot')"
        mode="widthFix"
        lazy-load
        aria-label="澧沄臻品白龙，点击查看大图"
        @tap="preview('mascot')"
      />
    </view>
    <view class="story-panel">
      <text class="story-title">水源与品质</text>
      <text class="story-body">以下为品牌参考资料，商品和检测凭证以实际在售公示为准。</text>
      <image
        class="story-image"
        :src="waterReferenceImage('source')"
        mode="widthFix"
        lazy-load
        aria-label="山林溪谷与水源资料"
        @tap="preview('source')"
      />
      <image
        class="story-image"
        :src="waterReferenceImage('quality')"
        mode="widthFix"
        lazy-load
        aria-label="水源与产品品质宣传片段"
        @tap="preview('quality')"
      />
      <button class="story-action" @tap="$emit('source')">进入探秘水源</button>
    </view>
    <view class="story-panel">
      <text class="story-title">桶装规格、包装和交付</text>
      <image
        class="story-image"
        :src="waterReferenceImage('packaging')"
        mode="widthFix"
        lazy-load
        aria-label="产品系列和包装"
        @tap="preview('packaging')"
      />
      <image
        class="story-image"
        :src="waterReferenceImage('seal')"
        mode="widthFix"
        lazy-load
        aria-label="桶盖及密封包装"
        @tap="preview('seal')"
      />
      <text class="story-body"
        >交付时核对桶装规格、标签、封口和外包装。请按实际桶型选配抽水器，需要兑票帮助时可联系所选门店。</text
      >
    </view>
    <view class="story-panel">
      <text class="story-title">放稳、安装、按需取水</text>
      <view v-for="(step, index) in waterPumpSteps" :key="step.title" class="story-pump">
        <view class="story-step">
          <text class="step-mark">{{ index + 1 }}</text>
          <view
            ><text class="step-title">{{ step.title }}</text
            ><text class="story-body">{{ step.text }}</text></view
          >
        </view>
        <image
          class="story-image"
          :src="waterReferenceImage('pump-' + (index + 1))"
          mode="widthFix"
          lazy-load
          :aria-label="step.title"
          @tap="preview('pump-' + (index + 1))"
        />
      </view>
    </view>
    <view class="story-panel">
      <text class="story-title">家庭、办公和会议饮水</text>
      <image
        class="story-image"
        :src="waterReferenceImage('scenes')"
        mode="widthFix"
        lazy-load
        aria-label="办公、家庭与租房饮水场景"
        @tap="preview('scenes')"
      />
      <image
        class="story-image"
        :src="waterReferenceImage('sizes')"
        mode="widthFix"
        lazy-load
        aria-label="12.5L 和 15L 规格尺寸对照"
        @tap="preview('sizes')"
      />
      <view class="story-size-grid">
        <view v-for="size in waterSizeGuide" :key="size.volume" class="story-size">
          <text class="step-title">{{ size.volume }}</text>
          <text class="story-body">约 Φ{{ size.diameter }} × 高 {{ size.height }} cm</text>
          <text class="story-body">{{ size.use }}</text>
        </view>
      </view>
      <text class="story-body">尺寸为参考桶型示意，选配和摆放时请以实际到货包装为准。</text>
    </view>
    <view class="story-panel story-end">
      <view
        ><text class="story-title">会员中心</text
        ><text class="story-body">会员等级、积分和账户权益</text></view
      >
      <button class="story-action" @tap="$emit('member')">查看会员权益</button>
    </view>
  </view>
</template>

<script setup>
  import {
    waterReferenceImage,
    waterPumpSteps,
    waterSizeGuide,
    waterUseSteps,
  } from '@/mock/waterCardContent.js';
  const images = [
    'benefit',
    'mascot',
    'source',
    'quality',
    'packaging',
    'seal',
    'pump-1',
    'pump-2',
    'pump-3',
    'scenes',
    'sizes',
  ];
  defineProps({ offer: { type: Object, required: true }, facts: { type: Object, required: true } });
  defineEmits(['wallet', 'source', 'member']);
  function preview(name) {
    uni.previewImage({ current: waterReferenceImage(name), urls: images.map(waterReferenceImage) });
  }
</script>

<style scoped>
  .card-story {
    --story-ink: #233e36;
    --story-mute: #4a645d;
    color: var(--story-ink);
  }
  .story-panel {
    margin: 13rpx 0;
    padding: 22rpx 24rpx;
    background: #fff;
  }
  .story-panel.story-intro {
    text-align: center;
  }
  .story-guide-hero {
    background: #eed38a;
  }
  .story-panel.project-guide {
    background: #fff1cb;
    margin: 0;
  }
  .story-banner {
    display: block;
    width: 100%;
  }
  .story-mascot {
    display: block;
    width: 240rpx;
    margin: 26rpx auto 0;
  }
  .story-title,
  .story-body,
  .step-title {
    display: block;
  }
  .story-title {
    font-size: 34rpx;
    font-weight: 740;
    line-height: 1.29;
  }
  .story-body {
    color: var(--story-mute);
    font-size: 24rpx;
    line-height: 1.55;
    margin-top: 8rpx;
  }
  .story-benefits {
    display: flex;
    justify-content: center;
    flex-wrap: wrap;
    gap: 10rpx;
    margin-top: 17rpx;
  }
  .story-benefits .benefit {
    padding: 4rpx 13rpx;
    border-radius: 99rpx;
    color: #246350;
    background: #e7f6ed;
    font-size: 23rpx;
    font-weight: 650;
  }
  .story-step {
    display: flex;
    gap: 14rpx;
    padding: 11rpx 0;
    margin-top: 8rpx;
    border-bottom: 1px solid #d6c18c50;
  }
  .step-mark {
    flex: none;
    display: flex;
    width: 40rpx;
    height: 40rpx;
    align-items: center;
    justify-content: center;
    color: #1f6d58;
    font-size: 23rpx;
    border-radius: 100rpx;
    background: #e0f1e8;
  }
  .step-title {
    font-size: 28rpx;
    font-weight: 690;
    line-height: 1.32;
  }
  .story-image {
    display: block;
    width: 100%;
    margin: 15rpx 0;
    overflow: hidden;
  }
  .story-action {
    flex: none;
    width: max-content;
    max-width: 100%;
    margin: 15rpx 0 0;
    padding: 9rpx 15rpx;
    color: #126f60;
    background: #e0f2ea;
    line-height: 1.5;
    border-radius: 99rpx;
    font-size: 23rpx;
  }
  .story-action::after {
    border: 0;
  }
  .story-size-grid {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 9rpx;
  }
  .story-size {
    display: flex;
    flex-direction: column;
    align-items: center;
    text-align: center;
    background: #edf6f0;
    border-radius: 12rpx;
    padding: 15rpx 12rpx;
  }
  .story-end {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 13rpx;
  }
  .story-end .story-title {
    font-size: 28rpx;
  }
  .story-end .story-action {
    margin-top: 0;
  }
</style>
