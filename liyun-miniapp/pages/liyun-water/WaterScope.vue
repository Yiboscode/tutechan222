<template>
  <view class="scope">
    <picker class="scope-item"
      :range="cities"
      range-key="name"
      :value="cityIndex"
      @change="$emit('city', Number($event.detail.value))"
    >
      <view
        ><text class="scope-copy">城市</text
        ><text class="scope-copy">{{ city?.name || '请选择' }} <text class="arrow">⌄</text></text></view
      >
    </picker>
    <picker class="scope-item"
      :range="communities"
      :disabled="!communities.length"
      range-key="name"
      :value="communityIndex"
      @change="$emit('community', Number($event.detail.value))"
    >
      <view
        ><text class="scope-copy">小区</text
        ><text class="scope-copy">{{ community?.name || '请选择' }} <text class="arrow">⌄</text></text></view
      >
    </picker>
    <picker class="scope-item"
      :range="stores"
      :disabled="!stores.length"
      range-key="name"
      :value="storeIndex"
      @change="$emit('store', Number($event.detail.value))"
    >
      <view
        ><text class="scope-copy">服务门店</text
        ><text class="scope-copy">{{ store?.name || '请选择' }} <text class="arrow">⌄</text></text></view
      >
    </picker>
  </view>
</template>

<script setup>
  import { computed } from 'vue';
  const props = defineProps({
    cities: Array,
    communities: Array,
    stores: Array,
    city: Object,
    community: Object,
    store: Object,
  });
  defineEmits(['city', 'community', 'store']);
  const cityIndex = computed(() =>
    Math.max(
      0,
      props.cities.findIndex((item) => item.id === props.city?.id),
    ),
  );
  const communityIndex = computed(() =>
    Math.max(
      0,
      props.communities.findIndex((item) => item.id === props.community?.id),
    ),
  );
  const storeIndex = computed(() =>
    Math.max(
      0,
      props.stores.findIndex((item) => item.id === props.store?.id),
    ),
  );
</script>

<style scoped>
  .scope {
    display: flex;
    align-items: stretch;
    flex-wrap: wrap;
    margin: 2rpx 0;
  }
  .scope .scope-item {
    flex: 1;
    min-width: 150rpx;
    padding: 11rpx 12rpx;
    border-radius: 12rpx;
    background: #eff6f2;
    color: #193d37;
    text-align: center;
  }
  .scope .scope-item + .scope-item {
    margin-left: 8rpx;
  }
  .scope .scope-copy {
    display: block;
    font-size: 24rpx;
    font-weight: 650;
  }
  .scope .scope-copy:first-child {
    color: #586d65;
    font-size: 22rpx;
    font-weight: 400;
    margin-bottom: 4rpx;
  }
  .arrow {
    color: #087d70;
  }
</style>
