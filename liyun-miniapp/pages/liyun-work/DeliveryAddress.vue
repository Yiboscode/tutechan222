<template>
  <ShopSheet :title="adding ? '新增地址' : '选择收货地址'" :busy="busy" @close="$emit('close')">
    <template v-if="!adding">
      <view v-for="addr in addresses" :key="addr.id" class="pair" @tap="$emit('select', addr)">
        <view class="grow"
          ><text class="strong">{{ addr.name }} · {{ addr.phone }}</text
          ><text class="sub">{{ addr.detail }}</text></view
        >
        <uni-icons
          :type="current === addr.id ? 'checkbox-filled' : 'circle'"
          size="20"
          color="#08786d"
        />
      </view>
      <button class="btn soft gap" @tap="adding = true">新增地址</button>
    </template>
    <template v-else>
      <input v-model="form.name" class="input" maxlength="100" placeholder="收货人" />
      <input v-model="form.phone" class="input" maxlength="30" placeholder="联系电话" />
      <picker
        v-if="communities.length"
        :range="communities"
        :value="index"
        range-key="name"
        @change="choose"
      >
        <view class="field"
          ><text class="work-key">配送社区</text><text>{{ communities[index].name }} ﹀</text></view
        >
      </picker>
      <text v-else class="notice">本城市暂无可配送社区</text>
      <input class="input" v-model="form.detail" maxlength="500" placeholder="楼栋、单元与门牌号" />
      <text class="link gap" @tap="locate">{{
        gps ? '已记录位置 · 点击移除' : '使用当前位置作为送达点（可选）'
      }}</text>
      <text class="mini">请在收货地点操作。位置用于骑手导航和到户签到。</text>
      <button class="btn gap" :disabled="busy || !communities.length" :class="{ 'is-busy': busy || !communities.length }" @tap="save"
        >保存并选用</button
      >
    </template>
  </ShopSheet>
</template>
<script setup>
  import { ref } from 'vue';
  import ShopSheet from '../liyun-shared/ShopSheet.vue';
  import { confirm, toast, preview } from './work.js';
  const props = defineProps({
    addresses: Array,
    communities: Array,
    current: String,
    busy: Boolean,
  });
  const emit = defineEmits(['select', 'add', 'close']);
  const adding = ref(!props.addresses.length),
    index = ref(0),
    gps = ref(null),
    form = ref({ name: '', phone: '', detail: '' });
  function choose(event) {
    index.value = Number(event.detail.value);
    gps.value = null;
  }
  async function locate() {
    if (gps.value) {
      gps.value = null;
      return;
    }
    if (
      !(await confirm(
        '记录送达位置',
        '确认当前位置是此次配送地址吗？保存后，接单骑手可查看该位置。',
      ))
    )
      return;
    if (preview()) { gps.value = { latitude: 29.12, longitude: 110.48, coord_system: 'wgs84' }; toast('已记录模拟位置'); return; }
    let type = 'gcj02';
    // #ifdef H5
    type = 'wgs84';
    // #endif
    uni.getLocation({
      type,
      success: (r) => {
        gps.value = { latitude: r.latitude, longitude: r.longitude, coord_system: type };
      },
      fail: () => toast('定位未成功，可以继续填写详细地址'),
    });
  }
  function save() {
    if (!form.value.name.trim() || !form.value.phone.trim() || !form.value.detail.trim()) {
      toast('请完整填写收货信息');
      return;
    }
    const area = props.communities[index.value];
    emit('add', {
      ...form.value,
      ...(gps.value || {}),
      community_id: area.id,
      city_id: area.city_id,
      is_default: !props.addresses.length,
    });
  }
</script>
<style scoped lang="scss">
  $work-component: true;
  @import './work.scss';
</style>
