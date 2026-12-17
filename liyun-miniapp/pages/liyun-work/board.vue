<template>
  <s-layout title="部门概览" :on-share-app-message="false">
    <view class="work">
      <WorkState v-if="!me" :error="error" @retry="refresh" />
      <template v-else>
        <Identity job="board" :me="me" :local="local" @change="refresh" />
        <WorkHero
          :eyebrow="report.period + ' · ' + report.department"
          :title="'本月 ' + total.total + ' 件'"
          caption="按申请发起月份统计"
        />
        <view class="block">
          <view class="spread"
            ><text class="strong">审批进度</text><text @tap="refresh" class="link">刷新</text></view
          >
          <view v-if="total.total" class="stack gap">
            <view
              v-for="step in stages"
              :key="step.key"
              :style="{ width: percent(total[step.key], total.total), backgroundColor: step.color }"
            ></view>
          </view>
          <view class="breakdown">
            <view v-for="step in stages" :key="step.key" class="figure">
              <text class="muted"
                ><text class="dot" :style="{ backgroundColor: step.color }"></text
                >{{ step.label }}</text
              ><text class="strong">{{ total[step.key] }}</text>
            </view>
          </view>
        </view>
        <view class="block">
          <text class="strong">各类申请</text>
          <text v-if="!report.rows.length" class="sub gap">本部门当月还没有收到申请。</text>
          <view v-for="row in report.rows" :key="row.kind" class="divider">
            <view class="spread">
              <uni-icons :type="forms[row.kind]?.icon || 'compose'" size="22" color="#087665" />
              <text class="grow kind">{{ forms[row.kind]?.name || '其他' }}</text
              ><text class="strong">{{ row.total }} 件</text>
            </view>
            <view class="track"
              ><view class="approved" :style="{ width: percent(row.approved, row.total) }"></view
            ></view>
            <text class="muted">{{ summarize(row) }}</text>
          </view>
        </view>
        <text class="muted hint"
          >仅含所属城市、本部门的汇总件数。个人信息、金额与附件不在此展示。</text
        >
        <WorkNav :me="me" current="board" />
      </template>
    </view>
  </s-layout>
</template>
<script setup>
  import { computed, ref } from 'vue';
  import { forms } from './model.js';
  import { reportTotals } from './navigation.js';
  import { useWork, queueCounts } from './work.js';
  import WorkState from './WorkState.vue';
  import Identity from './Identity.vue';
  import WorkNav from './WorkNav.vue';
  import WorkHero from './WorkHero.vue';
  const report = ref({ rows: [] });
  const { me, local, error, refresh } = useWork('board', async (person) => {
    const { department_report: next } = await queueCounts(person);
    if (!next || next.department !== person.department || !Array.isArray(next.rows))
      throw new Error('当前无权查阅本部门数据，请刷新岗位。');
    report.value = next;
  });
  const total = computed(() => reportTotals(report.value.rows));
  const stages = [
    { key: 'running', label: '待审批', color: '#eba239' },
    { key: 'approved', label: '已通过', color: '#0d997a' },
    { key: 'revision', label: '待补件', color: '#5999c8' },
    { key: 'rejected', label: '已驳回', color: '#cf5d50' },
    { key: 'withdrawn', label: '已撤回', color: '#8aa49c' },
  ];
  const percent = (n, sum) => (sum ? (n * 100) / sum + '%' : '0%');
  const summarize = (row) =>
    stages
      .filter((s) => row[s.key] > 0)
      .map((s) => s.label + ' ' + row[s.key])
      .join('　');
</script>
<style lang="scss">
  @import './work.scss';
</style>
<style scoped>
  .stack,
  .track {
    display: flex;
    height: 18rpx;
    border-radius: 24rpx;
    overflow: hidden;
    background: #e5efeb;
  }
  .track {
    height: 11rpx;
    margin: 18rpx 0 13rpx;
  }
  .approved {
    background: #0d997a;
    border-radius: 24rpx;
  }
  .breakdown {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 18rpx 12rpx;
    margin-top: 26rpx;
  }
  .dot {
    display: inline-block;
    width: 14rpx;
    height: 14rpx;
    border-radius: 50%;
    margin-right: 8rpx;
  }
  .figure .strong {
    padding-left: 23rpx;
    font-size: 36rpx;
  }
  .kind {
    font-weight: 600;
  }
  .hint {
    padding: 0 10rpx 23rpx;
  }
</style>
