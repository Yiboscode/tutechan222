<template>
  <s-layout title="我的岗位" :on-share-app-message="false">
    <view class="work personal">
      <WorkState v-if="!me" :error="error" @retry="refresh" />
      <template v-else>
        <WorkHero
          :rider="me.role === 'rider'"
          :eyebrow="local ? '模拟数据' : '已连接 · 岗位账号'"
          :title="me.name"
          :caption="me.department || roles[me.role]"
        />
        <view class="block">
          <view class="spread"
            ><text class="strong">当前岗位</text
            ><text class="link" @tap="refresh">刷新授权</text></view
          >
          <view class="wrap gap">
            <text v-for="title in titles" class="badge" :key="title">{{ title }}</text>
          </view>
          <text class="muted gap" v-if="local">当前使用模拟身份，切换后将显示对应岗位的任务。</text>
          <text class="muted gap" v-else>岗位由后台管理员分配，多个职责可在同一账号下办理。</text>
          <button v-if="local" class="btn soft gap" @tap="choosing = true">切换模拟身份</button>
        </view>
        <view v-if="me.role === 'rider'" class="block">
          <view class="spread"
            ><text class="strong">今日配送</text
            ><text class="link" @tap="go('delivery?tab=done')">送达记录 ›</text></view
          >
          <view class="my-stats">
            <view v-for="item in metrics" :key="item[0]" class="my-value" @tap="go(item[2])">
              <text class="figure">{{ counts[item[0]] ?? '–' }}</text
              ><text class="muted">{{ item[1] }}</text>
            </view>
          </view>
        </view>
        <view v-if="jobs.length" class="block">
          <text class="strong">我的业务</text>
          <view v-for="j in jobs" :key="j.key" class="my-item spread" @tap="select(j.key)">
            <uni-icons :type="j.icon" size="21" color="#087665" /><text class="grow">{{
              j.label
            }}</text
            ><uni-icons type="arrow-right" color="#8ba39e" size="17" />
          </view>
        </view>
        <view class="block">
          <view class="my-item spread" @tap="shop"
            ><uni-icons type="home" size="21" color="#087665" /><text class="grow"
              >返回商城首页</text
            ><uni-icons type="arrow-right" size="17" color="#8ba39e"
          /></view>
          <button v-if="!local" class="btn warn gap" :disabled="busy" @tap="logout"
            >退出登录</button
          >
          <button v-else-if="canConnect" class="btn gap" :disabled="busy" @tap="switchIn"
            >登录同站业务后台</button
          >
        </view>
        <WorkNav :me="me" current="mine" :busy="busy" />
        <ActorPicker
          v-if="choosing && local"
          :me="me"
          @close="choosing = false"
          @change="changed"
        />
      </template>
    </view>
  </s-layout>
</template>
<script setup>
  import { ref, computed } from 'vue';
  import {
    useWork,
    openPage,
    enter,
    root,
    queueCounts,
    signOut,
    confirm,
    connect,
    canConnect,
    toast,
  } from './work.js';
  import { personTitle, quickActions } from './navigation.js';
  import { roles } from './model.js';
  import WorkState from './WorkState.vue';
  import WorkHero from './WorkHero.vue';
  import ActorPicker from './ActorPicker.vue';
  import WorkNav from './WorkNav.vue';
  const counts = ref({}),
    choosing = ref(false);
  const { me, busy, local, error, refresh, run } = useWork('profile', async (person) => {
    counts.value = await queueCounts(person);
  });
  const jobs = computed(() =>
    quickActions(me.value).map((job) =>
      local.value && job.key === 'manage' ? { ...job, label: '平台票务' } : job,
    ),
  );
  const titles = computed(() => personTitle(me.value).split(' · '));
  const metrics = [
    ['mine', '在途订单', 'delivery?tab=mine'],
    ['delivered_today', '今日送达', 'delivery?tab=done'],
    ['returned_today', '回收空桶', 'delivery?tab=done'],
  ];
  const go = (url) => openPage(root + url);
  const select = (key) => (key === 'customer' ? go('customer') : enter(key, me.value));
  const changed = () => {
    choosing.value = false;
    refresh();
  };
  const shop = () => uni.switchTab({ url: '/pages/liyun-shop/home' });
  function logout() {
    run(async () => {
      if (!(await confirm('退出岗位账号', '退出后需重新登录才能办理工作。'))) return;
      try {
        await signOut();
      } catch {
        toast('已清除本机登录，会话注销未确认');
      }
      uni.reLaunch({ url: root + 'index' });
    });
  }
  function switchIn() {
    run(async () => {
      await connect(true);
      uni.reLaunch({ url: root + 'index' });
    });
  }
</script>
<style lang="scss">
  @import './work.scss';
</style>
<style scoped>
  .personal {
    background: linear-gradient(#d4f1e5 0, #eef5f2 450rpx);
  }
  .my-stats {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    margin-top: 17rpx;
    text-align: center;
  }
  .figure {
    display: block;
    font-weight: 700;
    font-size: 40rpx;
    color: #09544a;
  }
  .my-item {
    padding: 22rpx 0;
    border-bottom: 1rpx solid #ebf1ef;
    font-size: 28rpx;
    font-weight: 500;
  }
  .my-item:last-child {
    border: 0;
    padding-bottom: 0;
  }
</style>
