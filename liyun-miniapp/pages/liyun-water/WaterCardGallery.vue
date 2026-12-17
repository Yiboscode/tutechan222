<template>
  <view class="water-gallery">
    <swiper class="gallery-inline" :current="current" @change="current = $event.detail.current">
      <swiper-item v-for="(photo, index) in facts.gallery" :key="photo.id" @tap="open(index)">
        <WaterGallerySlide :photo="photo" :offer="offer" />
      </swiper-item>
    </swiper>
    <view class="gallery-controls">
      <view class="gallery-dots" aria-hidden="true">
        <view
          v-for="(photo, index) in facts.gallery"
          :key="photo.id"
          class="gallery-dot"
          :class="{ active: index === current }"
        />
      </view>
      <button class="gallery-badge" @tap="open(current)"
        >{{ current + 1 }} / {{ facts.gallery.length }} · 查看大图</button
      >
    </view>
    <su-popup
      :show="previewOpen"
      type="center"
      background-color="transparent"
      @close="previewOpen = false"
    >
      <view v-if="previewOpen" class="gallery-popup">
        <view class="popup-top">
          <text
            >{{ enlarged + 1 }} / {{ facts.gallery.length }} ·
            {{ facts.gallery[enlarged].caption }}</text
          >
          <button class="popup-close" @tap="previewOpen = false">关闭</button>
        </view>
        <swiper
          class="gallery-large"
          :current="enlarged"
          @change="enlarged = $event.detail.current"
        >
          <swiper-item v-for="photo in facts.gallery" :key="photo.id">
            <WaterGallerySlide :photo="photo" :offer="offer" />
          </swiper-item>
        </swiper>
        <button v-if="enlarged > 0" class="popup-original" @tap="openPhoto">打开原图</button>
      </view>
    </su-popup>
  </view>
</template>

<script setup>
  import { ref } from 'vue';
  import WaterGallerySlide from './WaterGallerySlide.vue';

  const props = defineProps({
    offer: { type: Object, required: true },
    facts: { type: Object, required: true },
  });
  const current = ref(0);
  const enlarged = ref(0);
  const previewOpen = ref(false);
  function open(index) {
    enlarged.value = index;
    previewOpen.value = true;
  }
  function openPhoto() {
    const urls = props.facts.gallery.slice(1).map((photo) => photo.src);
    uni.previewImage({ current: props.facts.gallery[enlarged.value].src, urls });
  }
</script>

<style scoped>
  .water-gallery {
    border-radius: 0;
    overflow: hidden;
    background: #efd48a;
    position: relative;
  }
  .gallery-inline {
    height: 740rpx;
  }
  .gallery-controls {
    position: absolute;
    right: 13rpx;
    bottom: 12rpx;
    left: 15rpx;
    display: flex;
    align-items: center;
    justify-content: space-between;
    pointer-events: none;
  }
  .gallery-dots {
    display: flex;
    gap: 9rpx;
  }
  .gallery-dot {
    width: 12rpx;
    height: 12rpx;
    border-radius: 999rpx;
    background: #dae9df;
    box-shadow: 0 0 0 1px #1c3d305c;
  }
  .gallery-dot.active {
    width: 29rpx;
    background: #e93220;
  }
  .gallery-badge,
  .popup-close,
  .popup-original {
    margin: 0;
    padding: 7rpx 14rpx;
    border-radius: 999rpx;
    color: #fff;
    background: #312708dd;
    text-align: center;
    line-height: 1.4;
    font-size: 22rpx;
  }
  .gallery-badge {
    pointer-events: auto;
  }
  .gallery-badge::after,
  .popup-close::after,
  .popup-original::after {
    border: 0;
  }
  .gallery-popup {
    width: 94vw;
    max-width: 690px;
    box-sizing: border-box;
    border-radius: 17rpx;
    padding: 12rpx 10rpx;
    background: #f4fbf7;
    color: #17473e;
  }
  .popup-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12rpx;
    margin-bottom: 10rpx;
    padding: 0 5rpx;
    font-weight: 650;
    font-size: 24rpx;
  }
  .gallery-large {
    height: 77vh;
    max-height: 1120rpx;
    border-radius: 13rpx;
    overflow: hidden;
  }
  .popup-original {
    margin: 12rpx auto 0;
    width: max-content;
  }
</style>
