<template>
  <s-layout title="商家入驻" :on-share-app-message="false">
    <view class="work">
      <WorkState v-if="!me" :error="error" @retry="refresh" />
      <template v-else>
        <view class="block hero">
          <text class="muted">{{ me.name }} · 会员服务</text>
          <text class="headline">{{ editing ? (previous ? '补充申请材料' : '填写入驻资料') : '我的入驻申请' }}</text>
          <text class="sub">资料提交后可在任一设备登录同一账号查看进度。</text>
        </view>
        <template v-if="editing">
          <view v-if="previous" class="notice">{{ correction }}</view>
          <view class="block">
            <text class="caption">商家全称</text>
            <input class="input" v-model="form.name" :disabled="busy" maxlength="200" placeholder="与营业执照一致" />
            <text class="caption">统一社会信用代码</text>
            <input class="input" v-model="form.registration_no" :disabled="busy" maxlength="18" placeholder="18 位英文字母或数字" />
            <text class="caption">法定代表人</text>
            <input class="input" v-model="form.legal_name" :disabled="busy" maxlength="100" placeholder="填写姓名" />
            <text class="caption">联系电话</text>
            <input class="input" v-model="form.phone" :disabled="busy" maxlength="11" type="number" placeholder="11 位手机号" />
            <picker :range="cities" range-key="name" :value="cityIndex" :disabled="busy || !cities.length" @change="chooseCity">
              <view class="field"><text>经营城市</text><text>{{ cityName }} ﹀</text></view>
            </picker>
            <text class="caption">经营地址</text>
            <textarea class="area" v-model="form.address" :disabled="busy" maxlength="500" placeholder="区县、街道及门牌号" />
            <MaterialImages v-model="images" title="营业执照" button-text="上传执照" :limit="1" editable
              hint="必填，请上传一张清晰的 JPEG 或 PNG 图片，大小不超过 5 MB。" :disabled="busy" />
          </view>
          <view class="dock">
            <button class="btn plain" :disabled="busy" @tap="cancel">取消</button>
            <button class="btn" :disabled="busy || !cities.length" :loading="busy" @tap="submit">
              {{ previous ? '提交补件' : '提交入驻' }}
            </button>
          </view>
        </template>
        <template v-else>
          <view class="spread gap">
            <text class="link" @tap="reload">刷新进度</text>
            <button class="btn sm" :disabled="busy" @tap="begin()">新建申请</button>
          </view>
          <view v-if="!rows.length" class="block empty">尚无入驻申请。请准备营业执照和商户联系方式。</view>
          <view class="block" v-for="row in rows" :key="row.id">
            <view class="spread"><text class="strong grow">{{ row.name }}</text>
              <text class="badge">{{ applicationStates[row.status] || row.status }}</text></view>
            <text class="sub" selectable>{{ row.registration_no }}</text>
            <text class="mini" selectable>申请编号 {{ row.id }}</text>
            <text v-if="row.merchant_id" class="mini" selectable>商户编号 {{ row.merchant_id }}</text>
            <view class="divider" v-for="event in row.history" :key="event.version">
              <view class="spread"><text>{{ applicationActions[event.action] || event.action }}</text>
                <text class="mini">{{ dateText(event.created_at * 1000, true) }}</text></view>
              <text v-if="event.note" class="sub">{{ event.note }}</text>
            </view>
            <button v-if="row.status === 'revision'" class="btn soft gap" :disabled="busy" @tap="revise(row)">补交材料</button>
          </view>
        </template>
      </template>
    </view>
  </s-layout>
</template>
<script setup>
  import { computed, ref } from 'vue';
  import { createKey, dateText } from './model.js';
  import { useWork, confirm, preview, request, path, toast } from './work.js';
  import { submitPictures } from './materials.js';
  import { applicationActions, applicationStates, merchantFields, merchantSubmission } from './merchant-application.js';
  import MaterialImages from './MaterialImages.vue';
  import WorkState from './WorkState.vue';

  const rows = ref([]), cities = ref([]), images = ref([]), form = ref({});
  const previous = ref(null), editing = ref(false);
  const cityIndex = computed(() => cities.value.findIndex((city) => city.id === form.value.city_id));
  const cityName = computed(() => cities.value[cityIndex.value]?.name || '请选择');
  const correction = computed(() => previous.value?.history?.slice(-1)[0]?.note || '请按审核意见补充材料');
  let key = '', lastRequest = '';
  function clear() {
    editing.value = false;
    previous.value = null;
    images.value = [];
    form.value = {};
    key = lastRequest = '';
  }
  const { me, busy, error, refresh, run } = useWork('customer', async (person) => {
    clear();
    rows.value = [];
    if (preview() || !person.online) throw new Error('请先连接业务后台并登录会员账号');
    const [applications, locations] = await Promise.all([request('/merchant-applications/mine'), request('/cities')]);
    rows.value = applications;
    cities.value = locations.items;
  }, () => editing.value);
  function reload() {
    if (!busy.value) refresh();
  }
  function begin(row = null) {
    if (!cities.value.length) return toast('暂无可入驻的经营城市');
    previous.value = row;
    form.value = row ? { ...row } : { name: '', legal_name: '', registration_no: '', address: '', phone: '', city_id: me.value.city_id };
    images.value = row?.license_id ? [{ id: row.license_id }] : [];
    if (cityIndex.value < 0) form.value.city_id = '';
    key = createKey();
    lastRequest = '';
    editing.value = true;
  }
  function chooseCity(event) {
    form.value.city_id = cities.value[Number(event.detail.value)]?.id || '';
  }
  function revise(row) {
    run(async () => {
      const current = await request('/merchant-applications/' + path(row.id));
      if (current.status !== 'revision') {
        await refresh();
        return toast('申请状态已更新');
      }
      begin(current);
    });
  }
  async function cancel() {
    if (!busy.value && await confirm('取消填写', '尚未提交的修改将丢失。', '确认取消')) clear();
  }
  function submit() {
    run(async () => {
      if (preview()) throw new Error('请先连接业务后台');
      const values = merchantFields(form.value);
      if (images.value.length !== 1) throw new Error('请上传营业执照');
      if (!(await confirm(previous.value ? '提交补件' : '确认入驻申请', values.name + ' · ' + values.registration_no, '提交'))) return;
      const [license] = await submitPictures(images.value, 'license');
      const fingerprint = JSON.stringify([values, license]);
      if (lastRequest && lastRequest !== fingerprint) key = createKey();
      lastRequest = fingerprint;
      const { url, body } = merchantSubmission(values, license, key, previous.value);
      const saved = await request(url, body);
      rows.value = [saved, ...rows.value.filter((item) => item.id !== saved.id)];
      clear();
      toast('申请已提交，请留意审核进度');
    });
  }
</script>
<style lang="scss">
  @import './work.scss';
</style>
<style scoped>
  .caption { display: block; font-size: 26rpx; margin: 18rpx 0 8rpx; }
  .caption:first-child { margin-top: 0; }
  .spread.gap { margin-bottom: 18rpx; }
</style>
