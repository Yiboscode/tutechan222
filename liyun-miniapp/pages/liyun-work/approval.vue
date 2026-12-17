<template>
  <s-layout title="移动审批" :on-share-app-message="false">
    <view class="work">
      <WorkState v-if="!me" :error="error" @retry="retry" />
      <template v-else>
        <Identity :me="me" :local="local" job="approval" @change="changeIdentity" />
        <template v-if="!detail">
          <WorkHero
            compact
            :eyebrow="duty"
            :title="tabTitle + '  ' + rows.length + (more ? '+' : '')"
          >
            <button class="btn create" @tap="openPage(root + 'apply')">＋ 发起申请</button>
          </WorkHero>
          <view class="tabs">
            <view
              v-for="t in availableTabs"
              :key="t.id"
              :class="['tab', { active: t.id === tab }]"
              @tap="changeTab(t.id)"
              >{{ t.name }}</view
            >
          </view>
          <scroll-view scroll-x class="kinds" :show-scrollbar="false">
            <view class="kind-list">
              <button
                v-for="k in categories"
                :key="k.id || 'all'"
                :class="['kind-filter', { on: category === k.id }]"
                @tap="filter(k.id)"
                >{{ k.name }}</button
              >
            </view>
          </scroll-view>
          <view class="spread tools">
            <input
              class="grow search"
              v-model="search"
              placeholder="搜索标题、申请人或部门"
              maxlength="100"
              confirm-type="search"
              @confirm="lookup()"
            />
            <text class="mini clear" v-if="search || applied || category" @tap="lookup(true)"
              >清空</text
            >
            <text class="link" @tap="lookup()">{{ search.trim() ? '搜索' : '刷新' }}</text>
          </view>
          <text class="mini results" v-if="applied">当前列表中匹配「{{ applied }}」的申请</text>
          <view v-if="!rows.length" class="block empty">
            <uni-icons type="checkbox" color="#48a68d" size="42" />
            <text class="strong gap">{{
              applied || category
                ? '没有匹配的申请'
                : tab === 'pending'
                ? '暂时没有待办'
                : '暂无相关申请'
            }}</text>
            <text v-if="tab === 'pending' && !applied && !category" class="sub"
              >需要你办理的申请会在这里显示。</text
            >
          </view>
          <view class="block review-card" v-for="item in rows" :key="item.id" @tap="view(item)">
            <view class="spread"
              ><view class="line">
                <view :class="['symbol small', 'item-' + item.kind]"
                  ><uni-icons :type="forms[item.kind].icon" size="19" :color="formColor(item.kind)"
                /></view>
                <text>{{ forms[item.kind].name }}申请</text> </view
              ><text
                :class="['badge', item.status === 1 ? 'amber' : item.status === 2 ? '' : 'gray']"
                >{{ statusLabel(item) }}</text
              ></view
            >
            <text class="strong gap">{{ item.title }}</text>
            <text class="sub">{{ item.applicant }} · {{ item.department }}</text>
            <view class="spread summary" v-if="approvalSummary(item) || item.amount_cents">
              <text class="grow">{{ approvalSummary(item) }}</text>
              <text v-if="item.amount_cents" class="cost">{{ money(item.amount_cents) }}</text>
            </view>
            <view class="spread divider"
              ><text class="muted">{{ dateText(item.updated_at * 1000, true) }}</text
              ><text class="link">{{ item.can_review ? '去审批' : '查看进度' }} ›</text></view
            >
          </view>
          <button v-if="more" class="btn plain" :disabled="busy" @tap="loadMore">加载更多</button>
          <WorkNav :me="me" :current="navSection" :busy="busy" />
        </template>
        <template v-else>
          <view class="spread back-row">
            <text class="link" @tap="back">‹ 返回列表</text>
            <text class="mini">版本 {{ detail.version }} · {{ forms[detail.kind].name }}申请</text>
          </view>
          <view v-if="justReviewed" class="review-next spread">
            <text class="strong">已办理</text>
            <button class="btn sm" :disabled="busy" @tap="next">查看下一单 ›</button>
          </view>
          <view class="block review-detail">
            <view class="spread"
              ><text class="headline grow">{{ detail.title }}</text
              ><text class="badge">{{ statusLabel(detail) }}</text></view
            >
            <text class="sub"
              >{{ detail.applicant }} · {{ detail.department }} ·
              {{ dateText(detail.created_at * 1000, true) }}</text
            >
            <view v-if="detail.amount_cents" class="cost gap">{{
              money(detail.amount_cents)
            }}</view>
            <view class="pair" v-for="f in forms[detail.kind].fields" :key="f.key">
              <text>{{ f.label }}</text
              ><text>{{
                f.type === 'money' ? money(detail.form[f.key]) : detail.form[f.key]
              }}</text>
            </view>
            <text class="muted gap">申请说明</text
            ><text class="long">{{ detail.form.reason }}</text>
            <MaterialImages
              v-if="detail.form.attachments?.length"
              :key="detail.id"
              :ids="detail.form.attachments"
            />
            <view v-if="detail.budget" class="notice"
              >本月预算剩余
              {{
                money(
                  detail.budget.limit_cents - detail.budget.held_cents - detail.budget.used_cents,
                )
              }}</view
            >
          </view>
          <view class="block">
            <text class="strong">办理进度</text>
            <text class="muted gap">{{ stageList }}</text>
            <view class="timeline gap">
              <view v-for="h in detail.history" :key="h.version" class="entry">
                <view class="spread"
                  ><text class="actor">{{ h.actor }} · {{ actions[h.action] }}</text
                  ><text class="mini">{{
                    dateText(h.created_at * 1000, true).slice(5)
                  }}</text></view
                >
                <text class="muted">{{ stages[h.stage] }} · {{ h.note }}</text>
              </view>
              <view class="entry current"
                ><text class="actor">{{ statusLabel(detail) }}</text></view
              >
            </view>
          </view>
          <view
            v-if="detail.can_review || (detail.mine && detail.status === 1)"
            class="block opinions"
          >
            <text class="strong">{{ detail.can_review ? '审批意见' : '申请操作' }}</text>
            <view v-if="detail.can_review" class="quick-notes">
              <button
                v-for="word in phrases"
                :key="word"
                :disabled="busy"
                :class="['quick-note', { on: note === word }]"
                @tap="usePhrase(word)"
                >{{ word }}</button
              >
            </view>
            <textarea
              class="area"
              :disabled="busy"
              :cursor-spacing="92"
              maxlength="500"
              v-model="note"
              :placeholder="detail.can_review ? '填写意见，退回或驳回时必填' : '撤回时请说明原因'"
            />
            <view class="dock" v-if="detail.can_review">
              <button class="btn warn" :disabled="busy" @tap="handle('reject')">驳回</button>
              <button class="btn soft" :disabled="busy" @tap="handle('return')">退回补件</button>
              <button class="btn" :disabled="busy" @tap="handle('approve')">同意</button>
            </view>
            <view class="dock" v-else>
              <button class="btn warn" :disabled="busy" @tap="handle('withdraw')">撤回申请</button>
              <button
                v-if="detail.stage === 'revision'"
                class="btn"
                @tap="openPage(root + 'apply?revise=' + path(detail.id), true)"
                >补件重提</button
              >
            </view>
          </view>
          <button class="btn plain" :disabled="busy" @tap="back">返回列表</button>
          <view
            v-if="detail.can_review || (detail.mine && detail.status === 1)"
            class="decision-pad"
          ></view>
        </template>
      </template>
    </view>
  </s-layout>
</template>
<script setup>
  import { ref, computed } from 'vue';
  import { onLoad } from '@dcloudio/uni-app';
  import {
    dateText,
    forms,
    actions,
    stages,
    statusLabel,
    dutyLabels,
    reviewer,
    money,
  } from './model.js';
  import {
    useWork,
    listApplications,
    application,
    decide,
    toast,
    confirm,
    openPage,
    root,
    path,
  } from './work.js';
  import { approvalSummary, workTabs } from './navigation.js';
  import WorkNav from './WorkNav.vue';
  import WorkHero from './WorkHero.vue';
  import Identity from './Identity.vue';
  import WorkState from './WorkState.vue';
  import MaterialImages from './MaterialImages.vue';
  const tabs = [
    { id: 'pending', name: '待我审批' },
    { id: 'done', name: '我已办理' },
    { id: 'mine', name: '我的申请' },
    { id: 'revision', name: '待补件' },
  ];
  const tab = ref(''),
    rows = ref([]),
    detail = ref(null),
    note = ref(''),
    search = ref(''),
    applied = ref(''),
    justReviewed = ref(false),
    category = ref(''),
    page = ref(1),
    more = ref(false);
  const categories = [
    { id: '', name: '全部' },
    ...Object.keys(forms).map((id) => ({ id, name: forms[id].name })),
  ];
  const formColor = (kind) =>
    ['expenses', 'purchase'].includes(kind)
      ? '#a85c10'
      : ['leave', 'outing', 'trip'].includes(kind)
      ? '#2965a8'
      : '#08786d';
  const phrases = computed(() => {
    const specific = {
      leave: '交接已确认',
      outing: '外出安排已确认',
      trip: '行程已核对',
      expenses: '票据已核对',
      purchase: '数量已核对',
      contracts: '条款已核对',
      seal: '用印文件已核对',
    };
    return ['已核对，情况属实', specific[detail.value.kind], '请补充相关凭证'];
  });
  async function usePhrase(word) {
    const id = current;
    if (busy.value) return;
    if (
      note.value.trim() &&
      !phrases.value.includes(note.value) &&
      !(await confirm('替换已有意见？', word, '替换'))
    )
      return;
    if (current === id && !busy.value) note.value = note.value === word ? '' : word;
  }
  const stageList = computed(() => {
    const row = detail.value;
    if (!row) return '';
    const ordered =
      (row.stage === 'budget' || row.history?.some((h) => h.stage === 'budget')) &&
      !row.route.includes('budget')
        ? ['budget', ...row.route]
        : row.route;
    return ordered.map((s) => stages[s]).join(' → ');
  });
  const tabTitle = computed(() => tabs.find((t) => t.id === tab.value)?.name || '移动审批');
  let current = '',
    owner = '';
  onLoad((q) => {
    if (tabs.some((t) => t.id === q?.tab)) tab.value = q.tab;
    current = q?.id || '';
  });
  const { me, busy, error, local, run, refresh } = useWork('approval', async (person) => {
    const newOwner = (local.value ? 'local:' : 'online:') + person.id;
    if (owner && owner !== newOwner) {
      current = '';
      category.value = '';
      search.value = '';
      applied.value = '';
      tab.value = '';
      note.value = '';
      justReviewed.value = false;
    }
    owner = newOwner;
    if (!tab.value || (!reviewer(person) && ['pending', 'done'].includes(tab.value)))
      tab.value = reviewer(person) ? 'pending' : 'mine';
    if (current) {
      detail.value = await application(person, current);
      return;
    }
    detail.value = null;
    page.value = 1;
    const data = await listApplications(person, tab.value, 1, applied.value, category.value);
    rows.value = data;
    more.value = data.length === 30;
  });
  const availableTabs = computed(() => (reviewer(me.value) ? tabs : tabs.slice(2)));
  const navSection = computed(() => {
    if (tab.value === 'revision' && workTabs(me.value).some((entry) => entry.key === 'revision'))
      return 'revision';
    return ['mine', 'revision'].includes(tab.value) ? 'applied' : 'pending';
  });
  const duty = computed(() => me.value?.duties.map((key) => dutyLabels[key]).join(' · '));
  const top = () => uni.pageScrollTo({ scrollTop: 0, duration: 0 });
  function filter(kind) {
    if (busy.value || kind === category.value) return;
    category.value = kind;
    lookup();
  }
  function lookup(clear = false) {
    if (busy.value) return;
    if (clear) category.value = '';
    search.value = clear ? '' : search.value.trim();
    applied.value = search.value;
    refresh();
  }
  function changeIdentity() {
    category.value = '';
    tab.value = '';
    applied.value = '';
    back();
  }
  function retry() {
    note.value = '';
    justReviewed.value = false;
    current = '';
    refresh();
  }
  function back() {
    if (busy.value) return;
    justReviewed.value = false;
    note.value = '';
    current = '';
    search.value = applied.value;
    top();
    refresh();
  }
  function changeTab(key) {
    if (key !== tab.value && !busy.value) {
      tab.value = key;
      search.value = '';
      applied.value = '';
      refresh();
    }
  }
  function loadMore() {
    run(async (person) => {
      const batch = await listApplications(
        person,
        tab.value,
        page.value + 1,
        applied.value,
        category.value,
      );
      page.value++;
      more.value = batch.length === 30;
      rows.value.push(...batch.filter((item) => !rows.value.some((r) => r.id === item.id)));
    });
  }
  function view(row) {
    run(async (person) => {
      detail.value = await application(person, row.id);
      note.value = '';
      current = row.id;
      top();
    });
  }
  function next() {
    run(async (person) => {
      const batch = await listApplications(person, 'pending', 1, applied.value, category.value);
      const row = batch.find((r) => r.id !== current && r.can_review);
      if (!row) {
        toast('当前筛选下没有其他待办');
        return;
      }
      const fresh = await application(person, row.id);
      if (!fresh.can_review) throw new Error('待办已更新，请返回列表刷新');
      detail.value = fresh;
      current = row.id;
      justReviewed.value = false;
      note.value = '';
      top();
    });
  }
  function handle(action) {
    run(async (person) => {
      const row = detail.value,
        opinion = note.value.trim();
      if (!opinion && action !== 'approve') {
        uni.pageScrollTo({ selector: '.opinions', duration: 180 });
        throw new Error('请先填写办理意见或原因');
      }
      const info = row.amount_cents ? money(row.amount_cents) : approvalSummary(row);
      if (
        !(await confirm(
          '确认' + actions[action],
          [row.applicant + ' · ' + row.title, info, opinion || '同意本次申请']
            .filter(Boolean)
            .join('\n'),
          actions[action],
        ))
      )
        return;
      if (row.id !== current || row !== detail.value) throw new Error('申请已变更，请重新核对');
      const updated = await decide(person, row.id, { action, note: opinion, version: row.version });
      note.value = '';
      justReviewed.value = tab.value === 'pending' && row.can_review;
      detail.value = updated;
      top();
      toast('已办理，' + statusLabel(updated));
    });
  }
</script>
<style lang="scss">
  @import './work.scss';
</style>
<style scoped>
  .work .create {
    margin: 18rpx 0 0;
    background: #ffe49b;
    color: #113d36;
    font-size: 25rpx;
    border-radius: 50rpx;
    min-height: 66rpx;
    padding: 10rpx 18rpx;
  }
  .work .tabs {
    background: #e2efea;
    margin-bottom: 16rpx;
  }
  .work .tab.active {
    background: #067565;
    color: white;
  }
  .kinds {
    margin-bottom: 18rpx;
    white-space: nowrap;
    width: 100%;
  }
  .kind-list,
  .quick-notes {
    display: flex;
    gap: 10rpx;
  }
  .kind-filter,
  .quick-note {
    margin: 0;
    padding: 13rpx 22rpx;
    flex-shrink: 0;
    border-radius: 88rpx;
    color: #40645d;
    font-size: 25rpx;
    line-height: 1.45;
    background: white;
  }
  .kind-filter {
    font-size: 24rpx;
    flex: 1;
    min-width: 0;
    padding: 14rpx 4rpx;
  }
  .kind-list {
    gap: 6rpx;
  }
  .kind-filter.on,
  .quick-note.on {
    color: #026959;
    font-weight: 700;
    background: #d3f4e8;
    box-shadow: inset 0 0 0 2rpx #89d8bf;
  }
  .quick-notes {
    flex-wrap: wrap;
    margin: 18rpx 0;
  }
  .quick-note {
    background: #f1f6f4;
    font-size: 24rpx;
    min-height: 62rpx;
  }
  .work .review-card .gap {
    margin-top: 14rpx;
  }
  .review-card .item-expenses,
  .review-card .item-purchase {
    background: #fff1d9;
  }
  .review-card .item-leave,
  .review-card .item-trip,
  .review-card .item-outing {
    background: #e7f1ff;
  }
  .review-card .summary {
    padding: 16rpx 20rpx;
    margin-top: 18rpx;
    background: #f3f8f6;
    color: #395a54;
    font-size: 25rpx;
    border-radius: 16rpx;
    overflow-wrap: anywhere;
    flex-wrap: wrap;
  }
  .review-card .cost {
    font-size: 32rpx;
    color: #0b6256;
  }
  .work .review-card .divider {
    border-top: 0;
    margin-top: 14rpx;
    padding: 0;
  }
  .work .review-card {
    padding-bottom: 15rpx;
  }
  .review-next {
    background: #d8f4e7;
    margin-bottom: 20rpx;
    border-radius: 22rpx;
    padding: 16rpx 20rpx;
    color: #057463;
  }
  .review-detail .headline {
    font-size: 38rpx;
    overflow-wrap: anywhere;
  }
  .review-detail .pair {
    padding: 16rpx 0;
  }
  .work .opinions .dock {
    position: fixed;
    z-index: 83;
    bottom: 0;
    left: 0;
    right: 0;
    box-shadow: 0 -6rpx 28rpx #163c3710;
    padding: 16rpx 24rpx calc(16rpx + env(safe-area-inset-bottom));
    background: white;
  }
  .opinions .dock .btn {
    padding-left: 10rpx;
    padding-right: 10rpx;
  }
  .decision-pad {
    height: 116rpx;
  }
  .tools,
  .back-row {
    margin: 0 3rpx 20rpx;
  }
  .search {
    background: white;
    border-radius: 19rpx;
    font-size: 26rpx;
    line-height: 76rpx;
    height: 76rpx;
    padding: 0 20rpx;
  }
  .results {
    margin: 0 6rpx 20rpx;
    overflow-wrap: anywhere;
  }
  .clear {
    padding: 12rpx 2rpx;
  }
  .small {
    width: 57rpx !important;
    height: 57rpx !important;
    border-radius: 17rpx !important;
  }
  .entry {
    border-left: 2rpx solid #cfe8dd;
    padding: 0 0 24rpx 30rpx;
    margin-left: 12rpx;
    position: relative;
  }
  .entry:before {
    content: '';
    position: absolute;
    top: 11rpx;
    left: -10rpx;
    width: 18rpx;
    height: 18rpx;
    border-radius: 50%;
    background: #2c9983;
    box-shadow: 0 0 0 5rpx #e2f6ef;
  }
  .current {
    border-color: transparent;
    padding-bottom: 0;
    color: #08786d;
  }
  .actor {
    font-weight: 650;
    font-size: 27rpx;
  }
</style>
