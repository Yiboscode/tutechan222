<template>
  <view class="ly-page source-page">
    <view class="source-announcement ly-row">
      <uni-icons type="notification" size="18" color="#dc9029" />
      <text>热烈祝贺天源森泉登陆 CCTV 17！</text>
    </view>

    <view class="source-screen">
      <video v-if="source.video && !videoUnavailable" id="liyun-source-video" class="source-media" :src="source.video"
        :poster="reference + 'source-poster.jpg'" controls :autoplay="false" enable-progress-gesture object-fit="contain"
        @error="videoUnavailable = true" />
      <template v-if="!source.video || videoUnavailable">
        <image v-if="source.poster" class="source-media" :src="reference + 'source-poster.jpg'" mode="aspectFill" @tap="preview" />
        <view v-else class="source-media source-backdrop">
          <text>天源森泉</text><text>张家界森林与水源地</text>
        </view>
      </template>
    </view>
    <view v-if="videoUnavailable" class="source-video-note ly-muted">暂时无法播放，可继续浏览下方实景图集。</view>
    <view class="ly-row ly-gap source-more" @tap="more">
      <uni-icons type="sound" size="20" color="#0a7666" />
      <text>{{ canOpenChannel ? '观看更多水源地实景视频' : '浏览水源地实景图集' }}</text>
    </view>

    <view class="source-story">
      <view class="ly-title">187份追寻，一口本真的甜</view>
      <view class="source-story-copy">
        <text>从张家界的山间林地到清澈溪流，天源森泉记录了寻找水源、取水与品水的过程。</text>
        <text>团队在不同地点观察水源，用样本与试饮记录选点。从源头勘察到品质管理，各个环节都有可继续查看的实景画面。</text>
        <text>山泉水沿着山涧流经岩石和林地。循着影片里的取水场景，了解水源地与日常饮水之间的联系。</text>
      </view>
      <image class="source-story-landscape" src="/static/liyun/gallery/ridge.jpg" mode="aspectFill" @tap="openGallery" />
    </view>
    <view class="source-reference-content">
      <image class="source-reference-image" :src="reference + 'source-stream.jpg'" mode="widthFix" @tap="previewStory(reference + 'source-stream.jpg')" />
      <image class="source-reference-image source-intake-reference" :src="reference + 'source-intake.jpg'" mode="widthFix" @tap="previewStory(reference + 'source-intake.jpg')" />
      <view class="source-tasting">
        <text class="source-tasting-title">六人品水团，不甘甜，不生产</text>
        <text class="source-body">品水过程中，团队记录每一轮试饮的口感与变化，并对同批水源进行日常品质检查。</text>
        <image class="source-reference-image" :src="reference + 'source-tasting.jpg'" mode="widthFix" @tap="previewStory(reference + 'source-tasting.jpg')" />
      </view>
      <image class="source-reference-image" :src="reference + 'source-sweet.jpg'" mode="widthFix" @tap="previewStory(reference + 'source-sweet.jpg')" />
    </view>
    <view class="source-membership ly-between ly-gap">
      <view class="source-member-copy">
        <view class="source-member-brand">天源森泉</view>
        <view class="source-member-title"><text>福利多多</text><text>优惠多多</text></view>
        <button class="ly-button" @tap="go(paths.member)">立即开通会员 ›</button>
      </view>
      <image class="source-member-image" :src="reference + 'source-member.jpg'" mode="aspectFill" />
    </view>
    <view class="source-footer">
      <view class="source-footer-lines"><text>187 份追寻，一口本真的甜</text><text>一年只采 269 天，敬畏自然</text><text>6 人品水团，不甘甜不生产</text></view>
      <image class="source-footer-logo" :src="reference + 'source-logo.jpg'" mode="aspectFit" />
      <text class="source-footer-origin">来自张家界 · 森林源头岩隙</text>
      <button class="ly-button ly-button-outline" @tap="go(paths.home)">回到首页</button>
    </view>

    <view class="ly-float source-actions">
      <view class="ly-icon ly-icon-white" aria-label="客服" @tap="support"><uni-icons type="headphones" size="20" color="#0a7666" /></view>
      <view class="ly-icon ly-icon-white" aria-label="返回首页" @tap="go(paths.home)"><uni-icons type="home" size="20" color="#0a7666" /></view>
    </view>
    <SuPopup :show="galleryOpen" type="bottom" :round="20" background-color="#ffffff" @close="galleryOpen = false">
      <view class="ly-sheet source-gallery-sheet">
        <view class="ly-between ly-gap">
          <text class="ly-subtitle">水源地实景图集</text>
          <view class="ly-close" aria-label="关闭图集" @tap="galleryOpen = false"><uni-icons type="closeempty" size="22" color="#548478" /></view>
        </view>
        <view v-if="activeStory" class="source-gallery-preview">
          <image :src="activeStory.image" mode="aspectFill" class="source-gallery-image" @tap="previewStory(activeStory.image)" />
          <view class="source-gallery-caption">
            <view class="ly-subtitle">{{ activeStory.title }}</view>
            <text class="source-body">{{ activeStory.description }}</text>
          </view>
        </view>
        <scroll-view v-if="gallery.length" scroll-x class="source-gallery-thumbs" :show-scrollbar="false">
          <view v-for="(story, index) in gallery" :key="story.image" class="source-thumb" :class="{ 'source-thumb-active': index === activeStoryIndex }" @tap="activeStoryIndex = index">
            <image :src="story.image" mode="aspectFill" /><text>{{ story.title }}</text>
          </view>
        </scroll-view>
        <text v-else class="source-body">实景内容暂未收录。</text>
      </view>
    </SuPopup>
  </view>
</template>

<script setup>
import SuPopup from '@/sheep/ui/su-popup/su-popup.vue';
import { computed, ref } from 'vue';
import { onHide, onShareAppMessage, onShow } from '@dcloudio/uni-app';
import * as catalog from '@/mock/catalog.js';
import { REFERENCE_MEDIA } from '@/mock/shop.js';
import { go, paths, support } from './shop-ui.js';

const source = catalog.waterSource || {};
const reference = REFERENCE_MEDIA;
const fallback = [
  { title: '澧水源头的森林', description: '循着群山、林地与溪流，认识天源森泉的取水环境。' },
  { title: '从水源到取水', description: '记录源头勘察、取水过程与日常品质管理。' },
  { title: '六人品水团', description: '品牌团队记录每一轮品水的感受，关注水的口感与甘甜。' },
];
const stories = source.stories?.length ? source.stories : fallback;
const videoUnavailable = ref(false);
const galleryOpen = ref(false);
const activeStoryIndex = ref(0);
const gallery = stories.filter((story) => story.image);
const activeStory = computed(() => gallery[activeStoryIndex.value]);
const referencePictures = ['source-poster', 'source-stream', 'source-intake', 'source-tasting', 'source-sweet'].map((name) => reference + name + '.jpg');
const pictures = [...new Set([...referencePictures, source.poster, ...stories.map((item) => item.image)].filter(Boolean))];
let canOpenChannel = false;
// #ifdef MP-WEIXIN
canOpenChannel = Boolean(source.channelId && typeof wx !== 'undefined' && typeof wx.openChannelsUserProfile === 'function');
// #endif

function preview() { if (pictures.length) uni.previewImage({ current: pictures[0], urls: pictures }); }
function previewStory(photo) { if (photo) uni.previewImage({ current: photo, urls: pictures }); }
function openGallery() { galleryOpen.value = true; }
function more() {
  // #ifdef MP-WEIXIN
  if (canOpenChannel) {
    uni.showModal({
      title: '天源森泉视频号', content: '在微信视频号中查看品牌发布的水源地视频。', confirmText: '前往视频号',
      success(result) {
        if (result.confirm) wx.openChannelsUserProfile({ finderUserName: source.channelId, fail: () => { galleryOpen.value = true; } });
      },
    });
    return;
  }
  // #endif
  galleryOpen.value = true;
}
onHide(() => {
  galleryOpen.value = false;
  if (source.video && !videoUnavailable.value) uni.createVideoContext('liyun-source-video').pause();
});
onShow(() => uni.setNavigationBarTitle({ title: source.title || '探秘天源森泉' }));
onShareAppMessage(() => ({ title: '探秘天源森泉', path: paths.source }));
</script>

<style lang="scss" scoped>
.source-page { background: #fff; padding-bottom: 0; }
.source-announcement { background: #fdf3df; padding: 17rpx 28rpx; gap: 12rpx; color: #cf882b; font-size: 25rpx; }
.source-screen { margin: 12rpx 0 0; border-radius: 13rpx; overflow: hidden; background: #142320; }
.source-media { display: block; width: 100%; height: 421rpx; }
.source-backdrop { display: grid; align-content: center; justify-items: center; gap: 17rpx; color: #f1fff8; background: linear-gradient(130deg,#15534d,#279c81); }
.source-backdrop text:first-child { font-size: 52rpx; font-weight: 760; letter-spacing: 5rpx; }
.source-video-note { padding: 13rpx 27rpx 0; }
.source-more { padding: 18rpx 28rpx; color: #0a7666; font-size: 25rpx; }
.source-more text { flex: 1; }
.source-story { text-align: center; padding-top: 29rpx; overflow: hidden; }
.source-story .ly-title { color: #303030; font-size: 30rpx; margin: 0 25rpx 55rpx; }
.source-story-copy { position: relative; z-index: 1; width: 76%; margin: auto; color: #464646; font-size: 20rpx; line-height: 1.77; }
.source-story-copy text { display: block; margin-bottom: 16rpx; }
.source-story-landscape { display: block; width: 100%; height: 289rpx; }
.source-body { display: block; color: #4a6b62; font-size: 25rpx; line-height: 1.85; word-break: break-word; }
.source-reference-image { display: block; width: 100%; }
.source-intake-reference { margin-top: 14rpx; }
.source-tasting { background: #efefeb; text-align: center; }
.source-tasting-title { display: block; padding: 47rpx 26rpx 24rpx; color: #068577; font-weight: 740; font-size: 32rpx; }
.source-tasting .source-body { max-width: 64%; margin: 0 auto 21rpx; font-size: 20rpx; color: #60645d; }
.source-membership { min-height: 360rpx; background: linear-gradient(135deg,#70c5c2,#d8f6f5); padding: 23rpx 0 0 31rpx; overflow: hidden; }
.source-member-copy { flex: 1; min-width: 0; }
.source-member-brand { color: #fff; font-size: 39rpx; font-weight: 780; letter-spacing: 2rpx; }
.source-member-title { margin: 13rpx 0 20rpx; color: #fff; font-weight: 760; font-size: 42rpx; line-height: 1.12; }
.source-member-title text { display: block; }
.source-member-image { width: 49%; align-self: stretch; min-height: 330rpx; }
.source-member-copy button { display: inline-flex; min-height: 47rpx; font-size: 20rpx; }
.source-footer { display: flex; flex-direction: column; align-items: center; background: linear-gradient(180deg,#fafafa 27%,#c1e2da 65%,#7ac2b7); padding: 140rpx 20rpx 49rpx; }
.source-footer-lines { color: #088f7e; font-size: 32rpx; font-weight: 730; line-height: 1.85; }
.source-footer-lines text { display: block; }
.source-footer-logo { width: 340rpx; height: 105rpx; margin: 130rpx 0 50rpx; mix-blend-mode: multiply; }
.source-footer-origin { font-size: 23rpx; color: #fff; }
.source-footer button { margin-top: 68rpx; min-height: 53rpx; }
.source-actions { bottom: 130rpx; }
.source-actions .ly-icon { height: 87rpx; width: 87rpx; border-radius: 50%; }
.source-gallery-sheet { padding-bottom: calc(21rpx + env(safe-area-inset-bottom)); }
.source-gallery-preview { background: #eff7f3; overflow: hidden; border-radius: 16rpx; margin: 14rpx 0; }
.source-gallery-image { display: block; width: 100%; height: 300rpx; }
.source-gallery-caption { padding: 16rpx; }
.source-gallery-thumbs { white-space: nowrap; }
.source-thumb { display: inline-flex; flex-direction: column; width: 135rpx; border: 2rpx solid transparent; overflow: hidden; border-radius: 11rpx; margin-right: 9rpx; background: #eff7f3; }
.source-thumb-active { border-color: #0a7666; }
.source-thumb image { width: 100%; height: 75rpx; }
.source-thumb text { padding: 7rpx; color: #255f52; font-size: 19rpx; white-space: nowrap; }
</style>
