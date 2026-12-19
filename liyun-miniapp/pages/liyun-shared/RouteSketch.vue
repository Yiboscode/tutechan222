<template>
  <view class="sketch" aria-label="模拟街区路线图">
    <image
      class="map-base"
      mode="scaleToFill"
      aria-hidden="true"
      src="/static/ly-map/neighborhood.svg"
    />
    <view class="map-flag"><view class="map-dot"></view>模拟地图</view>
    <view class="map-north" aria-hidden="true"><view class="compass"></view></view>
    <text class="place garden">青云公园</text>
    <text class="place river">云溪</text>
    <text class="place blocks">栖云里</text>
    <view
      v-for="(part, i) in streets"
      :key="i"
      :class="['course', part.direction]"
      :style="part.style"
      ><view class="course-arrow"></view
    ></view>
    <view class="map-pin origin" :style="startAt"><text>起</text></view>
    <view class="map-pin destination" :style="endAt"><text class="destination-label">终</text></view>
    <image
      v-if="position && !position.arrived"
      :style="riderAt"
      class="moving-courier"
      src="/static/ly-map/courier.svg"
      mode="aspectFit"
      aria-label="模拟骑手位置"
    />
  </view>
</template>
<script setup>
  import { computed } from 'vue';
  const props = defineProps({
    trip: { type: Object, required: true },
    position: { type: Object, default: null },
  });
  function at({ x, y }) {
    return 'left:' + x / 3.6 + '%;top:' + y / 1.8 + '%;';
  }
  const startAt = computed(() => at(props.trip.legs[0]));
  const endAt = computed(() => at(props.trip.end));
  const riderAt = computed(() => (props.position ? at(props.position) : ''));
  const streets = computed(() =>
    props.trip.legs.map((leg) => {
      const first = at({ x: leg.x, y: Math.min(leg.y, leg.y + leg.dy) });
      const size = leg.dx ? 'width:' + leg.length / 3.6 + '%' : 'height:' + leg.length / 1.8 + '%';
      return { style: first + size, direction: leg.direction };
    }),
  );
</script>
<style scoped>
  .sketch {
    width: 100%;
    height: 0;
    padding-bottom: 50%;
    overflow: hidden;
    position: relative;
    background: #edf1ee;
    isolation: isolate;
    box-sizing: content-box;
    font-weight: 600;
    line-height: 1;
  }
  .map-base {
    position: absolute;
    top: 0;
    left: 0;
    width: 100%;
    height: 100%;
  }
  .map-flag,
  .map-north {
    position: absolute;
    top: 18rpx;
    z-index: 3;
    display: flex;
    align-items: center;
    justify-content: center;
    background: #fffe;
    box-shadow: 0 3rpx 10rpx #164d4221;
    border-radius: 50rpx;
    height: 44rpx;
  }
  .map-flag {
    left: 18rpx;
    padding: 0 16rpx;
    font-size: 22rpx;
    color: #155849;
    gap: 9rpx;
  }
  .map-dot {
    width: 12rpx;
    height: 12rpx;
    border-radius: 100%;
    background: #0aa881;
    box-shadow: 0 0 0 5rpx #d9f7ed;
  }
  .map-north {
    right: 18rpx;
    width: 44rpx;
  }
  .compass {
    border: 9rpx solid transparent;
    border-top: 0;
    border-bottom: 16rpx solid #ef6849;
    transform: translateY(-7rpx) rotate(12deg);
    position: relative;
  }
  .compass:after {
    content: '';
    position: absolute;
    top: 16rpx;
    left: -9rpx;
    border: 9rpx solid transparent;
    border-bottom: 0;
    border-top: 15rpx solid #17574d;
  }
  .place {
    position: absolute;
    transform: translate(-50%, -50%);
    letter-spacing: 1rpx;
    font-size: 19rpx;
    color: #56766f;
    text-shadow: 0 1rpx 4rpx white, 1rpx 0 4rpx white;
  }
  .garden {
    left: 24%;
    top: 62%;
    color: #438260;
  }
  .river {
    left: 52%;
    top: 13%;
    color: #407c9f;
  }
  .blocks {
    left: 75%;
    top: 62%;
    color: #468366;
  }
  .course {
    position: absolute;
    height: 12rpx;
    width: 12rpx;
    display: flex;
    align-items: center;
    justify-content: center;
    background: #038b70;
    transform: translateX(-50%);
  }
  .course.east {
    transform: translateY(-50%);
  }
  .course:before,
  .course:after {
    content: '';
    position: absolute;
    background: #038b70;
    width: 12rpx;
    height: 12rpx;
    border-radius: 100%;
    left: 0;
    transform: translateY(-50%);
    top: 0;
  }
  .course:after {
    top: 100%;
  }
  .course.east:before,
  .course.east:after {
    top: 0;
    transform: translateX(-50%);
  }
  .course.east:after {
    left: 100%;
  }
  .course-arrow {
    height: 6rpx;
    width: 6rpx;
    border-right: 3rpx solid white;
    border-top: 3rpx solid white;
    box-sizing: content-box;
    transform: rotate(45deg);
  }
  .course.north .course-arrow {
    transform: rotate(-45deg);
  }
  .course.south .course-arrow {
    transform: rotate(135deg);
  }
  .map-pin {
    position: absolute;
    display: flex;
    align-items: center;
    justify-content: center;
    transform: translate(-50%, -50%);
    box-sizing: border-box;
    color: #fff;
    font-size: 23rpx;
    font-weight: 700;
    border: 4rpx solid white;
    width: 50rpx;
    height: 50rpx;
    background: #086754;
    border-radius: 100%;
    box-shadow: 0 3rpx 10rpx #163e3c36;
  }
  .destination {
    transform: translate(-50%, -90%) rotate(45deg);
    border-radius: 50% 50% 8rpx 50%;
    background: #ed7036;
  }
  .destination .destination-label {
    transform: rotate(-45deg);
  }
  .moving-courier {
    position: absolute;
    z-index: 4;
    transform: translate(-50%, -50%);
    height: 74rpx;
    width: 74rpx;
    border-radius: 50%;
    box-shadow: 0 0 0 8rpx #00906b2e, 0 6rpx 14rpx #034c3940;
    transition: left 0.1s linear, top 0.1s linear;
  }
</style>
