<template>
  <s-layout :title="station ? '调度仓储' : '骑手配送'" :on-share-app-message="false">
    <view class="work ride-screen">
      <WorkState v-if="!me" :error="error" @retry="refresh" />
      <template v-else>
        <Identity
          :local="local"
          :me="me"
          :job="station ? 'station' : 'rider'"
          @change="changeIdentity"
        />
        <WorkHero
          rider
          :compact="station"
          :eyebrow="(station ? '同城配送' : '社区送水') + ' · ' + (local ? '模拟数据' : '业务订单')"
          :title="
            station
              ? canDispatch
                ? '调度中心'
                : '仓库交接'
              : tab === 'pool'
              ? '接单大厅'
              : tab === 'mine'
              ? '在途任务'
              : '送达记录'
          "
          :caption="station ? (canDispatch ? '分派任务，跟进异常' : '核对件数，交接装车') : ''"
        >
          <button v-if="!station" class="ride-scan" @tap="openPage(root + 'counter')"
            ><uni-icons type="scan" color="#244c3b" size="18" />核销水票</button
          >
        </WorkHero>
        <view v-if="!station" class="ride-stats">
          <view
            v-for="stat in metrics"
            :key="stat.key"
            class="ride-metric"
            @tap="changeTab(stat.tab)"
          >
            <text class="ride-value">{{ counts[stat.key] ?? '–' }}</text>
            <text class="ride-label">{{ stat.label }}</text>
          </view>
        </view>
        <view v-if="!station" class="tabs">
          <view
            v-for="item in tabs"
            :key="item.key"
            :class="['tab', { active: tab === item.key }]"
            @tap="changeTab(item.key)"
            >{{ item.label }}</view
          >
        </view>
        <view v-else class="tabs">
          <view
            v-for="f in filters"
            :key="f"
            :class="['tab', { active: filter === f }]"
            @tap="changeFilter(f)"
            >{{ f }}</view
          >
        </view>
        <view v-if="focus" class="spread scoped-stop">
          <text>{{ rows.length ? '来自配送路线' : '订单状态已变化' }}</text
          ><text class="link" @tap="clearFocus">查看全部在送订单 ›</text>
        </view>
        <view class="spread list-label">
          <text class="muted">{{
            station
              ? '同城任务'
              : tab === 'pool'
              ? '接单后显示详细收货地址'
              : tab === 'mine'
              ? '仅显示本人接取的订单'
              : '已送达及已完成订单'
          }}</text>
          <view class="line">
            <text v-if="!station && tab === 'mine'" class="link" @tap="openPage(root + 'route')"
              >配送路线</text
            >
            <text class="link ride-refresh" @tap="refresh"
              ><uni-icons type="refreshempty" size="15" color="#08786d" />刷新</text
            >
          </view>
        </view>
        <view v-if="!rows.length" class="block empty">
          <uni-icons type="checkbox" size="36" color="#5aa494" />
          <text class="strong gap">{{
            station
              ? '暂无符合条件的任务'
              : tab === 'mine'
              ? focus
                ? '该任务已完成或转派'
                : '当前没有配送中的任务'
              : tab === 'pool'
              ? '当前没有待接订单'
              : '还没有送达记录'
          }}</text>
          <button v-if="!station && tab !== 'pool'" class="btn soft gap" @tap="changeTab('pool')"
            >查看待接单</button
          >
        </view>
        <view
          :class="['block task', { 'ride-alert': !!row.exception_note }]"
          v-for="row in rows"
          :key="row.id"
        >
          <view class="spread">
            <text class="mini mono"
              >#{{ row.number.slice(-9) }} ·
              {{ dateText(row.created_at * 1000, true).slice(5) }}</text
            >
            <text :class="['badge', { amber: !!row.exception_note }]">{{
              row.exception_note ? '异常暂停' : deliveryLabels[row.phase]
            }}</text>
          </view>
          <view class="journey">
            <view class="stop"
              ><text class="pin">取</text><text class="from grow">{{ row.store }}</text></view
            >
            <view class="stop"
              ><text class="pin to">送</text
              ><view class="grow"
                ><text class="strong">{{ row.community }}</text>
                <text v-if="row.address" class="sub" selectable>{{ row.address.detail }}</text>
                <text v-if="row.address?.name" class="muted"
                  >{{ row.address.name }} · {{ row.address.phone }}</text
                ></view
              >
            </view>
          </view>
          <view class="parcel">
            <view class="parcel-img">
              <uni-icons
                :type="row.kind === 'goods' ? 'shop-filled' : 'gift-filled'"
                color="#1d8a78"
                size="19"
              />
            </view>
            <view class="grow">
              <view class="spread" v-for="line in row.items" :key="line.name"
                ><text class="grow">{{ line.name }}</text
                ><text class="amount">× {{ line.quantity }}</text></view
              >
            </view>
          </view>
          <StopActions v-if="row.address" :row="row" @preview="previewStop = row" />
          <view v-if="!station && tab === 'mine' && !row.exception_note" class="ride-steps">
            <view
              v-for="(step, n) in steps"
              :key="step[0]"
              :class="['ride-step', { done: stepIndex(row) > n, now: stepIndex(row) === n }]"
            >
              <view class="ride-track"><view class="ride-ball"></view></view
              ><text>{{ step[1] }}</text>
            </view>
          </view>
          <text class="muted gap" v-if="station && row.rider_name"
            >骑手 · {{ row.rider_name }}</text
          >
          <text v-if="row.checked_at" class="sub"
            >到户签到 ·
            {{
              row.distance_m == null
                ? '地址无可比坐标'
                : (local ? '模拟距离 ' : '距离 ') + row.distance_m + ' 米'
            }}</text
          >
          <text v-if="row.returned_buckets != null && row.kind !== 'goods'" class="muted"
            >已收回空桶 {{ row.returned_buckets }} 个</text
          >
          <view class="notice" v-if="row.exception_note">{{ row.exception_note }}</view>
          <ReceiptDetails v-if="row.phase === 'signed' && !station" :row="row" :local="local" />
          <view class="dock" v-if="row.phase !== 'signed'">
            <template v-if="row.exception_note">
              <button class="btn soft" v-if="canDispatch" @tap="edit(row, 'release')"
                >退回任务池</button
              >
              <button class="btn" v-if="!station || canDispatch" @tap="act(row, 'resume')"
                >恢复配送</button
              >
            </template>
            <template v-else-if="station">
              <button
                class="btn"
                v-if="row.phase === 'pool' && canDispatch"
                @tap="edit(row, 'assign')"
                >指派骑手</button
              >
              <button
                class="btn soft"
                v-if="row.phase === 'accepted' && canDispatch"
                @tap="edit(row, 'release')"
                >撤销指派</button
              >
              <button
                class="btn"
                v-if="row.phase === 'accepted' && canLoad"
                @tap="edit(row, 'load')"
                >清点装车</button
              >
              <text v-if="row.phase === 'pool' && !canDispatch" class="muted"
                >等待调度指派或骑手接单</text
              >
            </template>
            <button
              v-else-if="row.phase === 'pool'"
              class="btn"
              :disabled="busy"
              @tap="act(row, 'accept')"
              >立即接单</button
            >
            <template v-else>
              <button
                v-if="row.phase === 'accepted'"
                class="btn plain sm"
                @tap="edit(row, 'release')"
                >退单</button
              >
              <button class="btn warn sm" @tap="edit(row, 'issue')">上报异常</button>
              <button v-if="row.phase === 'accepted'" class="btn" @tap="edit(row, 'load')"
                >清点装车</button
              >
              <button v-if="row.phase === 'loaded'" class="btn" @tap="act(row, 'depart')"
                >出发配送</button
              >
              <button v-if="row.phase === 'departed'" class="btn" @tap="act(row, 'checkin')"
                >到户签到</button
              >
              <button v-if="row.phase === 'checked'" class="btn" @tap="edit(row, 'sign')"
                >签收回单</button
              >
            </template>
          </view>
        </view>
        <button v-if="more" :disabled="busy" class="btn plain" @tap="loadMore">加载更多</button>
        <WorkNav
          v-if="!selected && !previewStop"
          :me="me"
          :current="station ? 'station' : 'rider'"
          :busy="busy"
        />
        <view v-if="selected" class="shade" @tap.self="close">
          <view class="sheet">
            <view class="spread"
              ><text class="strong">{{ titles[op] }}</text
              ><text class="link" @tap="close">取消</text></view
            >
            <text class="muted">#{{ selected.number.slice(-9) }} · {{ selected.community }}</text>
            <template v-if="op === 'assign'">
              <view class="pair" v-for="p in riders" :key="p.id" @tap="driver = p.id">
                <view
                  ><text>{{ p.name }}</text
                  ><text class="muted">配送中 {{ p.active_count }} 单</text></view
                >
                <uni-icons
                  :type="driver === p.id ? 'checkbox-filled' : 'circle'"
                  size="22"
                  color="#08786d"
                />
              </view>
              <view class="notice" v-if="!riders.length">本城暂无可选骑手</view>
            </template>
            <template v-if="op === 'load'">
              <text class="sub gap">订单应装 {{ selected.units }} 件，请清点实物后输入数量。</text>
              <input
                v-model="quantity"
                class="input"
                type="number"
                maxlength="7"
                placeholder="实际装车数量"
              />
            </template>
            <template v-if="op === 'sign'">
              <input
                v-model="note"
                class="input"
                maxlength="120"
                placeholder="请填写签收人或回单编号"
              />
              <view class="field" v-if="selected.kind !== 'goods'"
                ><text>本次回收空桶</text
                ><input v-model="quantity" type="number" maxlength="3" placeholder="请输入回桶数"
              /></view>
              <MaterialImages
                title="现场照片"
                v-model="pictures"
                :limit="1"
                editable
                :disabled="busy"
              />
              <SignaturePad ref="signature" :disabled="busy" />
              <text class="muted gap">确认客户已收到货物，提交后等待客户确认收货。</text>
            </template>
            <textarea
              v-if="op === 'release' || op === 'issue'"
              class="area"
              v-model="note"
              maxlength="300"
              placeholder="请说明具体原因，如客户改约、地址错误"
            />
            <button class="btn gap" :disabled="busy" @tap="submit">确认{{ titles[op] }}</button>
          </view>
        </view>
        <RidePreview
          v-if="previewStop"
          :key="previewStop.id"
          :row="previewStop"
          @close="previewStop = null"
        />
      </template>
    </view>
  </s-layout>
</template>
<script setup>
  import { ref, computed } from 'vue';
  import { onLoad } from '@dcloudio/uni-app';
  import { dateText, deliveryLabels, stationFilters } from './model.js';
  import {
    useWork,
    listTasks,
    listRiders,
    deliver,
    toast,
    confirm,
    root,
    openPage,
  } from './work.js';
  import Identity from './Identity.vue';
  import WorkNav from './WorkNav.vue';
  import WorkHero from './WorkHero.vue';
  import StopActions from './StopActions.vue';
  import RidePreview from './RidePreview.vue';
  import { useRidePreview } from './useRidePreview.js';
  import { queueCounts } from './work.js';
  import WorkState from './WorkState.vue';
  import SignaturePad from './SignaturePad.vue';
  import ReceiptDetails from './ReceiptDetails.vue';
  import MaterialImages from './MaterialImages.vue';
  import { submitPictures } from './materials.js';
  const previewStop = useRidePreview();
  const pictures = ref([]),
    signature = ref(null);
  const station = ref(false),
    tab = ref('pool'),
    filter = ref('全部'),
    rows = ref([]),
    page = ref(1),
    more = ref(false);
  const tabs = [
    { key: 'pool', label: '待接单' },
    { key: 'mine', label: '配送中' },
    { key: 'done', label: '已送达' },
  ];
  const focus = ref('');
  const counts = ref({});
  const metrics = [
    { key: 'pool', label: '可接订单', tab: 'pool' },
    { key: 'mine', label: '在途订单', tab: 'mine' },
    { key: 'delivered_today', label: '今日送达', tab: 'done' },
    { key: 'returned_today', label: '回收空桶', tab: 'done' },
  ];
  const steps = [
    ['accepted', '装车'],
    ['loaded', '出发'],
    ['departed', '签到'],
    ['checked', '签收'],
  ];
  const stepIndex = (row) => steps.findIndex(([key]) => key === row.phase);
  const filters = Object.keys(stationFilters);
  const titles = {
    assign: '指派骑手',
    load: '清点装车',
    sign: '签收回单',
    issue: '上报异常',
    release: '退回任务',
  };
  const selected = ref(null),
    op = ref(''),
    quantity = ref(''),
    note = ref(''),
    driver = ref(''),
    riders = ref([]);
  onLoad((q) => {
    station.value = q?.station === '1';
    if (station.value) {
      tab.value = 'station';
      filter.value = filters.find((key) => stationFilters[key] === q?.filter) || '全部';
    } else if (tabs.some((t) => t.key === q?.tab)) tab.value = q.tab;
    if (tab.value === 'mine' && q?.focus) focus.value = q.focus;
  });
  const { me, busy, error, local, run, refresh } = useWork(
    () => (station.value ? 'station' : 'rider'),
    async (person) => {
      previewStop.value = null;
      page.value = 1;
      selected.value = null;
      const [list, overview] = await Promise.all([
        listTasks(person, tab.value, 1, stationFilters[filter.value], focus.value),
        station.value
          ? {}
          : queueCounts(person).catch((err) => {
              if (err.status === 401) throw err;
              return {};
            }),
      ]);
      counts.value = overview;
      rows.value = list;
      more.value = list.length === 30;
    },
    () => !!selected.value && op.value === 'sign',
  );
  const canLoad = computed(() => me.value?.duties.includes('warehouse'));
  const canDispatch = computed(() => me.value?.duties.includes('dispatcher'));
  function changeFilter(key) {
    if (busy.value || key === filter.value) return;
    filter.value = key;
    refresh();
  }
  function clearFocus() {
    if (busy.value) return;
    focus.value = '';
    refresh();
  }
  function changeIdentity() {
    focus.value = '';
    filter.value = '全部';
    refresh();
  }
  function changeTab(key) {
    if ((key !== tab.value || focus.value) && !busy.value) {
      focus.value = '';
      tab.value = key;
      refresh();
    }
  }
  function loadMore() {
    run(async (person) => {
      const list = await listTasks(person, tab.value, page.value + 1, stationFilters[filter.value]);
      page.value++;
      more.value = list.length === 30;
      rows.value.push(...list.filter((item) => !rows.value.some((r) => r.id === item.id)));
    });
  }
  function close() {
    if (!busy.value) selected.value = null;
  }
  function edit(row, key) {
    run(async (person) => {
      if (key === 'assign') riders.value = await listRiders(person);
      driver.value = '';
      pictures.value = [];
      note.value = '';
      quantity.value = key === 'sign' ? '0' : '';
      op.value = key;
      selected.value = row;
    });
  }
  function submit() {
    const key = op.value;
    const payload = {};
    if (key === 'assign') {
      if (!driver.value) return toast('请先选择骑手');
      payload.rider_id = driver.value;
    }
    if (key === 'load' || key === 'sign') {
      if (!/^\d+$/.test(quantity.value)) return toast('请输入整数数量');
      if (key === 'load') payload.units = Number(quantity.value);
      else payload.returned_buckets = Number(quantity.value);
    }
    if (['issue', 'release', 'sign'].includes(key)) {
      if (!note.value.trim())
        return toast(key === 'sign' ? '请输入签收人或回单编号' : '请填写原因');
      payload[key === 'sign' ? 'receipt' : 'note'] = note.value.trim();
    }
    act(selected.value, key, payload);
  }
  function here(row) {
    const type = row.address?.coord_system === 'wgs84' ? 'wgs84' : 'gcj02';
    if (local.value)
      return Promise.resolve({
        latitude: row.address?.latitude ?? 29.117,
        longitude: row.address?.longitude ?? 110.479,
        coord_system: type,
      });
    return new Promise((resolve, reject) =>
      uni.getLocation({
        type,
        success: (r) =>
          resolve({ latitude: r.latitude, longitude: r.longitude, coord_system: type }),
        fail: () => reject(new Error('定位未成功，请检查授权或上报异常')),
      }),
    );
  }
  function act(row, key, extra = {}) {
    run(async (person) => {
      const prompts = {
        accept: ['确认接单', '接取后可查看详细收货地址，请按时完成配送。'],
        depart: ['出发配送', '请确认已带齐商品和回单。'],
        resume: ['恢复配送', '确认异常已处理，继续原任务。'],
        checkin: [
          '到户签到',
          local.value ? '将按模拟位置签到，不读取设备定位。' : '将读取本次位置用于核对送达地点。',
        ],
      };
      if (prompts[key] && !(await confirm(...prompts[key]))) return;
      const input = { action: key, ...extra };
      if (!['assign', 'accept'].includes(key)) input.version = row.version;
      if (key === 'checkin') Object.assign(input, await here(row));
      if (key === 'sign') {
        if (!signature.value?.save) throw new Error('回单正在加载，请稍后再试');
        const signatureId = await signature.value.save();
        if (signatureId) input.signature_id = signatureId;
        if (pictures.value.length)
          [input.photo_id] = await submitPictures(pictures.value, 'work_photo');
      }
      await deliver(person, row, input, station.value);
      selected.value = null;
      if (!station.value && ['accept', 'sign', 'release'].includes(key)) {
        focus.value = '';
        tab.value = { accept: 'mine', sign: 'done', release: 'pool' }[key];
      }
      await refresh();
      toast(
        {
          accept: '已接单',
          assign: '已安排骑手',
          load: '装车数量已核对',
          depart: '已出发',
          checkin: '签到成功',
          sign: '签收回单已保存',
          release: '已退回待接单',
          issue: '异常已上报',
          resume: '配送已恢复',
        }[key],
      );
    });
  }
</script>
<style lang="scss">
  @import './work.scss';
</style>
<style scoped>
  .ride-screen {
    background: linear-gradient(#d6f1e7 0, #edf4f1 540rpx, #f2f6f4 100%);
  }
  .ride-scan {
    display: flex;
    justify-content: center;
    align-items: center;
    gap: 9rpx;
    line-height: 1.3;
    padding: 15rpx 24rpx;
    background: #ffe395;
    color: #163f34;
    min-height: 65rpx;
    font-weight: 700;
    font-size: 26rpx;
    border: 0;
    border-radius: 40rpx;
    margin: 19rpx 0 1rpx;
  }
  .ride-scan:after {
    border: 0;
  }
  .ride-stats {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    padding: 22rpx 0;
    background: white;
    border-radius: 25rpx;
    box-shadow: 0 7rpx 17rpx #133e3206;
    margin: 0 0 22rpx;
  }
  .ride-metric {
    text-align: center;
    border-right: 1rpx solid #e2ece7;
  }
  .ride-metric:last-child {
    border: 0;
  }
  .ride-value {
    display: block;
    color: #053e38;
    font-size: 39rpx;
    font-variant-numeric: tabular-nums;
    font-weight: 750;
    line-height: 1.12;
  }
  .ride-label {
    display: block;
    color: #53706b;
    font-size: 23rpx;
    margin-top: 7rpx;
  }
  .ride-screen .tabs {
    padding: 0;
    background: transparent;
    gap: 12rpx;
    margin-bottom: 13rpx;
  }
  .ride-screen .tab {
    color: #51706b;
    font-weight: 600;
    padding: 15rpx 0;
    font-size: 28rpx;
    border-radius: 40rpx;
  }
  .ride-screen .tab.active {
    background: #066f61;
    color: white;
    box-shadow: 0 5rpx 14rpx #09655320;
  }
  .ride-screen .task {
    padding: 24rpx 26rpx;
    border: 1rpx solid #e0eee8;
    box-shadow: 0 6rpx 20rpx #193d2c05;
  }
  .ride-screen .task.ride-alert {
    border-color: #ffdaae;
  }
  .ride-screen .task .strong {
    font-weight: 700;
    font-size: 34rpx;
  }
  .ride-refresh {
    display: flex;
    align-items: center;
    gap: 6rpx;
  }
  .scoped-stop {
    padding: 10rpx 20rpx;
    background: #d8f5ec;
    color: #096854;
    font-size: 25rpx;
    border-radius: 16rpx;
    margin-bottom: 15rpx;
  }
  .ride-steps {
    display: flex;
    align-items: flex-start;
    padding: 22rpx 0 0;
  }
  .ride-step {
    position: relative;
    flex: 1;
    text-align: center;
    color: #738680;
    font-size: 23rpx;
    line-height: 1.45;
  }
  .ride-track {
    display: flex;
    align-items: center;
    justify-content: center;
    height: 29rpx;
  }
  .ride-track:before,
  .ride-track:after {
    content: '';
    display: block;
    flex: 1;
    height: 4rpx;
    background: #e6efeb;
  }
  .ride-ball {
    border-radius: 100%;
    width: 15rpx;
    height: 15rpx;
    background: #c3d6cd;
  }
  .done .ride-track:before,
  .done .ride-track:after,
  .now .ride-track:before,
  .done .ride-ball {
    background: #23ad8b;
  }
  .ride-step:first-child .ride-track:before,
  .ride-step:last-child .ride-track:after {
    background: transparent;
  }
  .now .ride-ball {
    background: #fca42a;
    box-shadow: 0 0 0 7rpx #fff0d6;
  }
  .ride-step.now {
    color: #9d610c;
    font-weight: 700;
  }
  .ride-step.done {
    color: #08745f;
  }
  .list-label {
    padding: 0 5rpx 13rpx;
  }
  .journey {
    padding: 22rpx 0;
    position: relative;
  }
  .journey:before {
    content: '';
    width: 1rpx;
    height: 62rpx;
    position: absolute;
    left: 20rpx;
    top: 47rpx;
    border-left: 2rpx dashed #bad8ce;
  }
  .stop {
    position: relative;
    display: flex;
    align-items: flex-start;
    gap: 18rpx;
    margin-bottom: 20rpx;
  }
  .stop:last-child {
    margin: 0;
  }
  .pin {
    border-radius: 14rpx;
    flex-shrink: 0;
    width: 40rpx;
    height: 40rpx;
    background: #def1e9;
    color: #0e7969;
    font-weight: 700;
    line-height: 40rpx;
    text-align: center;
    font-size: 23rpx;
  }
  .to {
    background: #ffedce;
    color: #ad6517;
  }
  .from {
    color: #48645f;
    font-size: 27rpx;
  }
  .parcel {
    font-size: 26rpx;
    display: flex;
    align-items: center;
    gap: 14rpx;
    background: #f1f7f4;
    color: #3d5f57;
    padding: 18rpx 21rpx;
    border-radius: 16rpx;
  }
  .amount {
    color: #0a6154;
    font-weight: 700;
    font-size: 29rpx;
  }
  .shade {
    position: fixed;
    inset: 0;
    background: #071f1e66;
    display: flex;
    align-items: flex-end;
    z-index: 995;
  }
  .sheet {
    width: 100%;
    max-height: 82vh;
    overflow-y: auto;
    background: white;
    border-radius: 32rpx 32rpx 0 0;
    padding: 32rpx 32rpx calc(40rpx + env(safe-area-inset-bottom));
  }
</style>
