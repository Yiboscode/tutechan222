<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowRight, Box, Coin, DataAnalysis, Document, OfficeBuilding, ShoppingBag, Tickets, Van } from '@element-plus/icons-vue'
import { init, use } from 'echarts/core'
import { LineChart } from 'echarts/charts'
import { GridComponent, TooltipComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import { availableGroups, linkFor, revision, scoped, store } from '../runtime.ts'
import { cities } from '../model.ts'
import type { Row } from '../model.ts'
import ContentWrap from '../template/ContentWrap.vue'

use([LineChart, GridComponent, TooltipComponent, CanvasRenderer])
const router = useRouter()
const chartElement = ref<HTMLElement>()
const timeSpan = ref('近 7 日')
const chartLabel = ref('近 7 日')
const currency = new Intl.NumberFormat('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
let chart: ReturnType<typeof init> | undefined
let resize: ResizeObserver | undefined
const records = (slug: string) => {
  revision.value
  return store.registry.has(slug) ? scoped(store.rows(slug)) : []
}
const routes = computed(() => availableGroups.value.flatMap(group => group.resources))
const sell = computed(() => records('mall-orders').filter(row => !!row.channel && row.status !== '已取消'))
const citySales = computed(() => cities.map(city => ({
  label: city, value: sell.value.filter(row => row.city === city).reduce((sum, row) => sum + Number(row.amount || 0) - Number(row.refunded || 0), 0)
})).sort((a,b) => b.value - a.value).filter(item => item.value > 0).slice(0, 5))
const maxCity = computed(() => citySales.value[0]?.value || 1)
const approvals = computed(() => routes.value.filter(resource => /入驻|合同|审批|待办|质检|售后/.test(resource.title))
  .flatMap(resource => records(resource.slug).filter(row => /^待(审核|审批|处理|补件)/.test(row.status)).slice(0, 1).map(row => ({ row, resource }))))
const metrics = computed(() => [
  { label: '模拟实付净额', value: '¥' + currency.format(sell.value.reduce((sum, row) => sum + Number(row.amount || 0) - Number(row.refunded || 0), 0)), icon: Coin, tone: 'mint', slug: 'mall-payments', detail: '已付款订单 · 扣除退款' },
  { label: '商城订单', value: records('mall-orders').length, icon: ShoppingBag, tone: 'blue', slug: 'mall-orders', detail: sell.value.length + ' 笔已付款' },
  { label: '履约配送', value: records('delivery-jobs').length, icon: Van, tone: 'amber', slug: 'delivery-jobs', detail: records('delivery-jobs').filter(row => /已完成|已归档|已结算/.test(row.status)).length + ' 笔已进入结案阶段' },
  { label: '可用功能页面', value: routes.value.length, icon: DataAnalysis, tone: 'lavender', slug: '', detail: availableGroups.value.length + ' 个业务分组' }
])
const quick = computed(() => [
  { slug: 'merchant-onboarding', label: '商家入驻', icon: OfficeBuilding },
  { slug: 'mall-orders', label: '处理订单', icon: Box },
  { slug: 'delivery-jobs', label: '配送调度', icon: Van },
  { slug: routes.value.find(resource => /纸票|纸质水票/.test(resource.title))?.slug || '', label: '纸质水票', icon: Tickets },
  { slug: 'merchant-settlements', label: '签收结算', icon: Coin },
  { slug: 'oa-tasks', label: '待办审批', icon: Document }
].filter(item => routes.value.some(resource => resource.slug === item.slug)))

function open(slug: string, id?: string) {
  if (slug && routes.value.some(resource => resource.slug === slug)) void router.push({ path: linkFor(slug), query: id ? { record: id } : {} })
}

const displayDay = (day: string) => day.slice(5).replace('-', '/')
function chartData(rows: Row[], days: number) {
  const now = '2026-12-09'
  const latest = new Date(Math.max(Date.parse(now), ...rows.map(row => Date.parse(String(row.paidAt).slice(0,10)) || 0)))
  return Array.from({length:days}, (_, i) => {
    const day = new Date(latest.getTime() - (days-1-i)*86400000).toISOString().slice(0,10)
    return { day:displayDay(day), amount:rows.filter(row => String(row.paidAt).slice(0,10) === day).reduce((sum,row)=> sum+Number(row.amount || 0)-Number(row.refunded || 0),0) }
  })
}

function draw() {
  if (!chart) return
  const series = chartData(sell.value, timeSpan.value === '近 7 日' ? 7 : 30)
  chartLabel.value = timeSpan.value
  chart.setOption({
    animationDuration: 380,
    grid: { top: 23, bottom: 32, left: 60, right: 20 },
    tooltip: { trigger: 'axis', valueFormatter: (value: unknown) => '¥ ' + currency.format(Number(value)) },
    xAxis: { type: 'category', data: series.map(point => point.day), axisLine: { lineStyle: { color: '#dce7e3' } }, axisTick: { show: false }, axisLabel: { color:'#667976', hideOverlap:true } },
    yAxis: { type:'value', axisLabel:{color:'#667976'}, splitLine:{lineStyle:{color:'#edf1ef',type:'dashed'}} },
    series: [{ name:'实付净额', type:'line', smooth:true, symbol:'circle', symbolSize:6, data:series.map(point => Number(point.amount.toFixed(2))),
      itemStyle:{color:'#137d6f'}, lineStyle:{width:3}, areaStyle:{color:{type:'linear',x:0,y:0,x2:0,y2:1,colorStops:[{offset:0,color:'rgba(45,155,134,.24)'},{offset:1,color:'rgba(45,155,134,.02)'}]}}}]
  })
}

onMounted(async () => {
  await nextTick()
  if (!chartElement.value) return
  chart=init(chartElement.value)
  draw()
  resize=new ResizeObserver(() => { chart?.resize() })
  resize.observe(chartElement.value)
})
watch([timeSpan, sell], draw)
onUnmounted(() => { resize?.disconnect(); chart?.dispose() })
</script>

<template>
  <section class="dashboard">
    <header class="dashboard-banner">
      <div><p class="date-label">经营管理后台</p><h1>经营工作台</h1><p>查看订单、商家、配送和办公审批的处理情况。</p></div>
      <el-tag effect="plain" type="success" round>模拟数据</el-tag>
    </header>
    <div class="metrics-grid">
      <button v-for="metric in metrics" :key="metric.label" class="metric-card" @click="open(metric.slug)">
        <span class="metric-icon" :class="metric.tone"><el-icon><component :is="metric.icon" /></el-icon></span>
        <span class="metric-label">{{ metric.label }}</span>
        <strong>{{ metric.value }}</strong>
        <small>{{ metric.detail }}</small>
      </button>
    </div>

    <div class="dashboard-columns">
      <ContentWrap title="成交趋势">
        <template #header><el-radio-group v-model="timeSpan" size="small"><el-radio-button label="近 7 日" value="近 7 日" /><el-radio-button label="近 30 日" value="近 30 日" /></el-radio-group></template>
        <div class="chart-caption">{{ chartLabel }} · 已付款订单实付净额</div>
        <div ref="chartElement" class="main-chart" aria-label="实付净额趋势图"></div>
      </ContentWrap>
      <ContentWrap title="城市成交额">
        <div v-if="citySales.length" class="city-ranking">
          <div v-for="(item,index) in citySales" :key="item.label" class="rank-row">
            <span class="rank-index">{{ index + 1 }}</span>
            <div><span>{{ item.label }}</span><div class="rank-track"><i :style="{width: item.value / maxCity * 100 + '%'}"></i></div></div>
            <strong>¥{{ currency.format(item.value) }}</strong>
          </div>
        </div>
        <el-empty v-else description="暂无可见成交数据" :image-size="70" />
      </ContentWrap>
      <ContentWrap title="待处理事项">
        <div v-if="approvals.length" class="agenda">
          <button v-for="item in approvals.slice(0,5)" :key="item.row.id" class="agenda-row" @click="open(item.resource.slug,item.row.id)">
            <span class="agenda-tone"><el-icon><Document /></el-icon></span>
            <span><strong>{{ item.row.title }}</strong><small>{{ item.resource.title }} · {{ item.row.status }}</small></span>
            <el-icon class="right-arrow"><ArrowRight /></el-icon>
          </button>
        </div>
        <el-empty v-else description="暂无待处理事项" :image-size="70" />
      </ContentWrap>
      <ContentWrap title="快捷入口">
        <div class="quick-grid">
          <button v-for="item in quick" :key="item.slug" class="quick-entry" @click="open(item.slug)">
            <span><el-icon><component :is="item.icon" /></el-icon></span>{{ item.label }}
          </button>
        </div>
      </ContentWrap>
    </div>
  </section>
</template>
