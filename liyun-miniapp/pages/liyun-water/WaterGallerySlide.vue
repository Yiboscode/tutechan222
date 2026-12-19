<template>
  <view class="gallery-slide" :class="{ 'reference-cover': photo.id === 'card' }">
    <image
      v-if="photo.src"
      class="slide-photo"
      :src="photo.src"
      mode="aspectFit"
      :aria-label="photo.caption"
    />
    <template v-else>
      <view class="cover-paper"
        ><image class="cover-tile"
          v-for="index in 6"
          :key="index"
          :src="waterReferenceImage('gold-paper')"
          mode="scaleToFill"
      /></view>
      <view class="hero-pack"><WaterReferencePack :offer="offer" /></view>
    </template>
  </view>
</template>

<script setup>
  import { waterReferenceImage } from '@/mock/waterCardContent.js';
  import WaterReferencePack from './WaterReferencePack.vue';
  defineProps({ photo: { type: Object, required: true }, offer: { type: Object, required: true } });
</script>

<style scoped>
  .gallery-slide {
    position: relative;
    width: 100%;
    height: 100%;
    overflow: hidden;
    background: #faf4e5;
  }
  .gallery-slide.reference-cover {
    display: flex;
    align-items: center;
    justify-content: center;
    background: #e1bb62;
  }
  .slide-photo,
  .cover-paper {
    display: block;
    width: 100%;
    height: 100%;
  }
  .cover-paper {
    position: absolute;
    inset: 0;
    opacity: 0.77;
  }
  .cover-paper .cover-tile {
    display: block;
    width: 100%;
    height: 16.67%;
  }
  .hero-pack {
    position: relative;
    width: 65%;
    max-width: 430px;
  }
  .hero-pack :deep(.reference-pack) {
    border-radius: 4rpx;
  }
  .hero-pack :deep(.pack-footer) {
    min-height: 82rpx;
    padding: 7rpx 27rpx 11rpx;
    font-size: 19rpx;
  }
  .hero-pack :deep(.pack-price) {
    font-size: 44rpx;
  }
</style>
