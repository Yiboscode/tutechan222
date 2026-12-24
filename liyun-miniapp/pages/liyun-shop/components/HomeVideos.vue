<template>
  <view class="video-shelf">
    <view class="video-filters">
      <button v-for="group in categories" :key="group.id" class="video-filter"
        :class="{ active: filter === group.id }" :aria-pressed="filter === group.id"
        :aria-label="filter === group.id ? '取消筛选，显示全部视频' : group.label"
        @tap="choose(group.id)">
        <view class="diamond" />
        <text>{{ group.label }}</text>
        <text v-if="filter === group.id" class="reset-mark">×</text>
      </button>
    </view>

    <view v-for="clip in visible" :key="clip.id" class="video-card">
      <video v-if="playing === clip.id" class="home-video" :id="'clip-' + clip.id"
        :src="clip.src" :autoplay="true" controls playsinline object-fit="contain"
        @ended="stop(clip.id)" @error="unavailable(clip.id)" />
      <button v-else class="video-cover"
        :aria-label="'播放' + clip.label + '第' + clip.number + '条，' + clip.title"
        @tap="playing = clip.id">
        <image class="cover-art" :src="clip.poster" mode="aspectFill" />
        <view class="campaign">
          <text class="campaign-name">乡村振兴</text>
          <text class="campaign-subtitle">赋能行动</text>
        </view>
        <view class="play-button"><view class="play-icon" /></view>
        <text class="clip-number">{{ clip.label }} {{ clip.number }}</text>
        <text class="clip-duration">{{ clip.duration }}</text>
      </button>
    </view>
  </view>
</template>

<script setup>
import { computed, ref } from 'vue';
import { waterSource } from '@/mock/catalog.js';

const categories = [
  { id: 'company', label: '企业宣传' },
  { id: 'health', label: '健康视频' },
];
// Only the selected slot mounts a player. The ten entries currently share the supplied source film.
const film = {
  src: waterSource.video, title: waterSource.title,
  poster: '/static/ly-home/campaign.svg', duration: '00:12',
};
const clips = categories.flatMap(group => Array.from({ length: 5 }, (_, i) => ({
  ...film, id: group.id + '-' + i, category: group.id, label: group.label, number: i + 1,
})));
const filter = ref('');
const playing = ref('');
const visible = computed(() => filter.value ? clips.filter(c => c.category === filter.value) : clips);

function stop(id) {
  if (!id || playing.value === id) playing.value = '';
}
function unavailable(id) {
  if (playing.value !== id) return;
  stop(id);
  uni.showToast({ title: '暂时无法播放，请点击重试', icon: 'none' });
}
function choose(category) {
  stop();
  filter.value = filter.value === category ? '' : category;
}

defineExpose({ stop });
</script>

<style scoped lang="scss">
.video-shelf { margin-top: 26rpx; }
.video-filters, .video-shelf .video-filter, .play-button, .campaign {
  display: flex;
  align-items: center;
  justify-content: center;
}
.video-filters { gap: 102rpx; margin-bottom: 21rpx; }
.video-shelf .video-filter {
  position: relative;
  width: 246rpx;
  height: 60rpx;
  border-radius: 33rpx;
  color: #fff;
  background: linear-gradient(145deg, #10806e, #0b745f);
  padding: 0;
  margin: 0;
  font-size: 26rpx;
  font-weight: 650;
  line-height: 1.3;
}
.video-filter::after, .video-cover::after { border: 0; }
.video-shelf .video-filter.active { background: #045646; box-shadow: inset 0 0 0 3rpx #f3d092; }
.reset-mark { margin-left: 12rpx; font-size: 29rpx; font-weight: 400; }
.diamond {
  width: 15rpx;
  height: 15rpx;
  border: 2rpx solid #efc477;
  transform: rotate(45deg);
  margin-right: 24rpx;
  background: #ebce92;
  box-shadow: inset 0 0 0 4rpx #0a8268;
}
.video-card {
  position: relative;
  overflow: hidden;
  border-radius: 8rpx;
  background: #281b0d;
  width: 100%;
  height: 402rpx;
}
.video-card + .video-card { margin-top: 24rpx; }
.video-shelf .video-cover, .home-video, .cover-art, .campaign {
  display: flex;
  position: absolute;
  top: 0;
  left: 0;
  width: 100%;
  height: 100%;
  border: 0;
  padding: 0;
  margin: 0;
  background: transparent;
  border-radius: 0;
}
.campaign {
  flex-direction: column;
  color: #fff0b9;
  line-height: 1.08;
  font-weight: 800;
  text-shadow: 0 3rpx 5rpx #281905;
}
.campaign-name {
  font-family: STKaiti, KaiTi, 'Songti SC', serif;
  font-size: 49rpx;
  letter-spacing: 2rpx;
  transform: skew(-10deg);
}
.campaign-subtitle { font-size: 32rpx; letter-spacing: 4rpx; color: #edcd77; }
.play-button {
  position: absolute;
  top: 50%;
  left: 50%;
  width: 92rpx;
  height: 92rpx;
  border-radius: 50%;
  background: #0c0c0c8c;
  border: 2rpx solid #ffffffde;
  transform: translate(-50%,-50%);
}
.play-icon {
  width: 0;
  height: 0;
  margin-left: 8rpx;
  border: 17rpx solid transparent;
  border-right: none;
  border-left: 28rpx solid white;
}
.clip-number, .clip-duration {
  position: absolute;
  background: #060400a6;
  color: #fff;
  padding: 3rpx 10rpx;
  font-weight: 500;
  font-size: 22rpx;
  line-height: 1.4;
  border-radius: 6rpx;
}
.clip-number { top: 14rpx; left: 15rpx; font-size: 20rpx; }
.clip-duration { bottom: 12rpx; right: 14rpx; font-variant-numeric: tabular-nums; }
</style>
