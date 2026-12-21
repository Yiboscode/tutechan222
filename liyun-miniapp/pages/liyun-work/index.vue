<template>
  <s-layout title="岗位工作台" :on-share-app-message="false">
    <view class="work crew-home">
      <view v-if="entry && !loading" class="block">
        <view class="spread">
          <text class="strong">{{ entryTitles[entry.prefix] }}</text>
          <button class="btn plain" :disabled="busy" @tap="dismissEntry">关闭</button>
        </view>
        <text class="muted" v-if="entry.prefix === 'w'">请由门店或送水员扫描顾客出示的核销码。</text>
        <text class="muted" v-else-if="local">业务码不能在模拟模式中使用，请先连接业务后台。</text>
        <template v-else-if="entry.prefix === 'r'">
          <text class="muted">推荐码 {{ entry.code }} 仅在新用户注册时生效。已有账号登录不会改变推荐关系。</text>
          <text class="muted" v-if="me">要注册新账号，请先退出登录。</text>
        </template>
        <template v-else-if="entry.prefix === 's'">
          <text class="muted">请用会员账号登录。确认后消费将按规则计入业务员业绩，已有绑定不变。</text>
          <button v-if="access(me, 'customer')" class="btn gap" :disabled="busy" @tap="bindSales">
            确认绑定客户码 {{ entry.code }}
          </button>
        </template>
        <template v-else>
          <text class="muted">请用门店或送水员账号登录，进入核销页核对水票。</text>
          <button v-if="access(me, 'counter')" class="btn gap" :disabled="busy" @tap="openTicket">
            前往查验水票
          </button>
        </template>
      </view>
      <view v-if="loading" class="block empty"><text class="muted">正在核对岗位</text></view>
      <template v-else-if="me">
        <view class="spread crew-heading">
          <view class="line grow">
            <view class="home-avatar" @tap="openPage(root + 'mine')">{{
              me.name.slice(0, 1)
            }}</view>
            <view class="grow">
              <text class="strong">{{ me.name }}</text>
              <text class="muted crew-dept">{{ me.department || '澧沄臻品' }} · {{ jobName }}</text>
            </view>
          </view>
          <view class="crew-identity">
            <button class="crew-switch" v-if="local" @tap="choose = true"
              >切换身份 <uni-icons type="arrow-down" size="14" color="#046653"
            /></button>
            <button class="crew-switch" v-else :disabled="busy" @tap="logout">退出登录</button>
          </view>
        </view>
        <WorkHero :rider="ride" :eyebrow="local ? '模拟数据' : '已连接'" :title="heroName">
          <button v-if="primary" class="hero-button" @tap="launchPrimary"
            >{{ primary.label }} <uni-icons type="arrow-right" color="#114738" size="15"
          /></button>
        </WorkHero>
        <view role="button" v-if="local && canConnect" class="desk-login" @tap="switchServer(true)">
          <uni-icons type="locked-filled" size="17" color="#0c7d67" /><text>登录同站业务后台</text>
          <text class="grow small-note">员工、管理岗与经营户</text
          ><uni-icons type="right" size="16" color="#0c7d67" />
        </view>
        <view v-if="queues.length" class="queues">
          <view
            v-for="entry in queues"
            :key="entry.key"
            class="queue"
            @tap="openPage(root + entry.to)"
          >
            <text>{{ entry.label }}</text>
            <text class="amount">{{ entry.count }}</text>
            <uni-icons type="arrow-right" size="16" color="#458174" />
          </view>
        </view>
        <button v-else-if="queueFailed" class="btn soft gap" @tap="refresh"
          >待办数量未更新，点此重试 ›</button
        >
        <text v-if="message" class="notice">{{ message }}</text>
        <view class="spread desk-title" v-if="visible.length">
          <text class="strong">{{ local ? '快捷办理' : '我的工作' }}</text>
          <text class="link small-note" @tap="refresh">刷新待办</text>
        </view>
        <view :class="['desk-grid', { 'three-up': visible.length === 3 }]" v-if="visible.length">
          <view v-for="key in visible" :key="key" class="action-row" @tap="go(key)">
            <view :class="['desk-icon', 'tone-' + key]"
              ><uni-icons :type="pages[key][2]" size="23" :color="iconColor(key)"
            /></view>
            <text>{{ menu[key][0] }}</text>
          </view>
        </view>
        <view
          v-if="access(me, 'rider') && summary.delivered_today != null"
          class="block rider-today"
          @tap="openPage(root + 'delivery?tab=done')"
        >
          <view class="spread"
            ><text class="strong">今日配送</text><text class="link">送达记录 ›</text></view
          >
          <view class="spread today-figures">
            <view
              ><text class="muted">在途订单</text
              ><text class="amount">{{ summary.mine || 0 }}</text></view
            >
            <view
              ><text class="muted">今日送达</text
              ><text class="amount">{{ summary.delivered_today }}</text></view
            >
            <view
              ><text class="muted">回收空桶</text
              ><text class="amount">{{ summary.returned_today }}</text></view
            >
          </view>
        </view>
        <view v-if="recent.length" class="block recent-cases">
          <view class="spread"
            ><text class="strong">最新待办</text
            ><text class="link" @tap="go('approval')">全部待办 ›</text></view
          >
          <view v-for="r in recent" :key="r.id" class="spread recent-row" @tap="inspect(r)">
            <view :class="['case-type', 'tone-' + r.kind]">{{ forms[r.kind].name }}</view>
            <view class="grow">
              <text class="case-title">{{ r.title }}</text>
              <text class="muted"
                >{{ r.applicant }} · {{ r.department
                }}<text v-if="r.amount_cents">　{{ money(r.amount_cents) }}</text></text
              >
            </view>
            <uni-icons type="arrow-right" color="#577e72" size="19" />
          </view>
        </view>
        <DutyPanel v-if="!local && deskMode(me)" :key="me.id" :me="me" :summary="summary" />
        <view v-if="local" class="block directory">
          <view class="spread"
            ><text class="strong">全部岗位</text
            ><text class="link" @tap="choose = true">按身份查看 ›</text></view
          >
          <text class="muted directory-tip">点选业务可切换模拟身份，登录后按实际岗位办理。</text>
          <view class="grid">
            <view class="tile" v-for="key in allJobs" :key="key" @tap="go(key, true)">
              <view :class="['desk-icon', 'tone-' + key]"
                ><uni-icons :type="pages[key][2]" size="23" :color="iconColor(key)"
              /></view>
              <text>{{ menu[key][0] }}</text>
            </view>
          </view>
        </view>
        <view v-if="local" class="block">
          <view class="spread"><text class="strong">经营与管理</text><text class="muted">模拟数据</text></view>
          <view class="grid">
            <view class="tile" v-for="item in sampleLinks" :key="item[1]" @tap="openPage(root + item[1])">
              <view class="desk-icon tone-shop"><uni-icons :type="item[2]" size="23" color="#08786d" /></view>
              <text>{{ item[0] }}</text>
            </view>
          </view>
        </view>
        <view v-if="local || access(me, 'customer')" class="block" @tap="shop()">
          <view class="spread shop-entry">
            <view class="desk-icon tone-shop"
              ><uni-icons type="shop" size="23" color="#b36813"
            /></view>
            <view class="grow"
              ><text class="strong">商城与订水</text
              ><text class="muted">土特产、社区订水、电子水票与订单</text></view
            >
            <text class="rowicon">›</text>
          </view>
        </view>
        <view v-else-if="!visible.length" class="block empty">
          <text class="strong">暂未分配岗位</text>
          <text class="sub">管理员分配岗位后，刷新即可办理工作。</text>
          <button class="btn soft gap" @tap="refresh">刷新岗位</button>
        </view>
        <WorkNav :me="me" current="hub" :busy="busy" :pending="summary.pending" />
        <ActorPicker v-if="local && choose" :me="me" @close="choose = false" @change="select" />
      </template>
      <template v-else>
        <WorkHero
          compact
          :eyebrow="'澧沄臻品 · 员工服务'"
          :rider="shortcut === 'rider'"
          :title="forceChange ? '修改临时密码' : '岗位账号登录'"
          :caption="forceChange ? '修改后请重新登录。' : '用后台分配的账号登录'"
        />
        <view class="block signin">
          <text class="strong">{{ forceChange ? '设置新密码' : '账号与密码' }}</text>
          <input
            v-if="!forceChange"
            class="input"
            v-model="username"
            maxlength="64"
            placeholder="请输入账号"
          />
          <input
            class="input"
            v-model="password"
            password
            maxlength="128"
            :placeholder="forceChange ? '原密码' : '请输入密码'"
          />
          <input
            v-if="forceChange"
            class="input"
            v-model="newPassword"
            password
            maxlength="128"
            placeholder="请输入新密码"
          />
          <template v-if="!forceChange && !local && entry?.prefix === 'r'">
            <input class="input" v-model="registrationName" maxlength="100" placeholder="注册姓名" />
            <input class="input" v-model="registrationPhone" maxlength="11" type="number" placeholder="注册手机号" />
            <button class="btn gap" :loading="busy" :disabled="busy" @tap="register">
              使用推荐码注册新会员
            </button>
          </template>
          <view v-if="message" class="notice">{{ message }}</view>
          <button class="btn gap" :loading="busy" :disabled="busy" @tap="authenticate">{{
            forceChange ? '确认修改' : '登录工作台'
          }}</button>
          <button
            v-if="canConnect"
            class="btn plain gap"
            :disabled="busy"
            @tap="switchServer(false)"
            >返回本机模拟数据</button
          >
        </view>
        <view class="block">
          <text class="strong">岗位入口</text>
          <text class="muted">同一账号可兼任多个岗位，登录后按授权显示。</text>
          <view v-for="item in clients" class="line login-role" :key="item[0]">
            <view class="desk-icon"><uni-icons :type="item[3]" size="22" color="#08786d" /></view>
            <view class="grow"
              ><text>{{ item[1] }}</text
              ><text class="muted">{{ item[2] }}</text></view
            >
          </view>
        </view>
      </template>
    </view>
  </s-layout>
</template>
<script setup>
  import { ref, computed } from 'vue';
  import { onLoad, onShow } from '@dcloudio/uni-app';
  import { customerPage, shoppingEntry } from '../mall-mode.js';
  import {
    receivePromotion, entryTitles, takePromotion, clearPromotion, isCurrent,
    bindCustomer, registerReferral, prepareTicket,
  } from '../promotion-entry.js';
  import { pages, access, queueLinks, reviewer, forms, money } from './model.js';
  import { accountJobs, clients, personTitle, deskMode } from './navigation.js';
  import ActorPicker from './ActorPicker.vue';
  import WorkHero from './WorkHero.vue';
  import DutyPanel from './DutyPanel.vue';
  import WorkNav from './WorkNav.vue';
  import {
    identity,
    queueCounts,
    preview,
    listApplications,
    connect,
    canConnect,
    enter,
    login,
    request,
    signOut,
    forgetSession,
    toast,
    confirm,
    openPage,
    root,
    path,
  } from './work.js';
  const sampleLinks = [
    ['岗位预算','manage','gear'],['商家发货','orders?kind=merchant','cart'],
    ['门店交接','orders?kind=store','shop'],['渠道业绩','orders?kind=channel','staff']
  ];
  const local = ref(preview()),
    me = ref(null),
    busy = ref(false),
    loading = ref(true),
    message = ref('');
  const password = ref(''),
    newPassword = ref(''),
    username = ref(''),
    forceChange = ref(false);
  const jobName = computed(() => personTitle(me.value));
  const ride = computed(() => access(me.value, 'rider') || access(me.value, 'station'));
  const choose = ref(false),
    summary = ref({}),
    recent = ref([]);
  const heroName = computed(() => {
    if (access(me.value, 'rider')) return '骑手工作台';
    if (access(me.value, 'station')) return '配送工作台';
    if (reviewer(me.value)) return '审批工作台';
    if (access(me.value, 'board')) return '业务查阅';
    if (access(me.value, 'manage')) return '平台管理';
    if (access(me.value, 'merchant')) return '商家工作台';
    if (access(me.value, 'store')) return '门店工作台';
    if (access(me.value, 'channel')) return '渠道工作台';
    if (access(me.value, 'apply')) return '移动办公';
    return '会员服务';
  });
  const primary = computed(() => {
    if (queues.value.length) {
      const first = queues.value[0];
      const labels = {
        pending: '前往审批',
        mine: '继续配送',
        pool: '前往接单',
        revision: '去补件',
        paused: '处理异常',
        load: '去装车',
        assign: '去派单',
      };
      return { label: labels[first.key] || '查看待办', link: first.to };
    }
    if (visible.value.length) {
      const key = visible.value[0];
      const labels = {
        rider: '查看配送',
        counter: '查验水票',
        station: '查看任务',
        approval: reviewer(me.value) ? '查看审批' : '申请进度',
        manage: '分配岗位',
        channel: '查看业绩',
        board: '查看汇总',
        merchant: '查看订单',
      };
      return { key, label: labels[key] || '进入办理' };
    }
    if (access(me.value, 'customer')) return { label: '开始选购', link: 'customer' };
    return null;
  });
  function launchPrimary() {
    const action = primary.value;
    if (action?.link) openPage(root + action.link);
    else if (action?.key) go(action.key);
  }
  function inspect(row) {
    openPage(root + 'approval?tab=pending&id=' + path(row.id));
  }
  function iconColor(key) {
    if (['counter', 'merchant', 'manage'].includes(key)) return '#ae630d';
    if (['route', 'apply', 'channel'].includes(key)) return '#2b68ac';
    if (['station', 'board'].includes(key)) return '#7461b9';
    return '#007b69';
  }
  const allJobs = Object.keys(pages);
  const menu = computed(() =>
    local.value ? { ...pages, manage: ['平台票务', '', '', '发放纸质水票和电子水票'] } : pages,
  );
  const visible = computed(() => accountJobs(me.value));
  const queues = ref([]),
    queueFailed = ref(false);
  let generation = 0;
  async function getCounts(person, current) {
    try {
      const counts = await queueCounts(person);
      if (current !== generation) return;
      summary.value = counts;
      queues.value = queueLinks(person, counts);
      if (reviewer(person) && counts.pending > 0) {
        const list = await listApplications(person, 'pending');
        if (current === generation) recent.value = list.slice(0, 2);
      }
    } catch (e) {
      if (current !== generation) return;
      if (e.status === 401) {
        me.value = null;
        message.value = '登录已过期，请重新登录';
      } else queueFailed.value = true;
    }
  }
  let shortcut = '',
    shopTarget = {};
  function shop(replace = false) {
    const target = shopTarget;
    shopTarget = {};
    openPage(customerPage(target), replace);
  }
  const entry = ref(null), registrationName = ref(''), registrationPhone = ref('');
  function dismissEntry() {
    clearPromotion(entry.value);
    entry.value = null;
    registrationName.value = registrationPhone.value = '';
  }
  async function register() {
    if (busy.value || forceChange.value || me.value) return;
    const current = entry.value;
    busy.value = true;
    try {
      await registerReferral(current, !preview(), {
        username: username.value, password: password.value,
        name: registrationName.value, phone: registrationPhone.value,
      }, request);
      if (current === entry.value) dismissEntry();
      message.value = '注册成功，请使用新账号登录。';
    } catch (e) {
      message.value = e.message;
    } finally {
      password.value = '';
      busy.value = false;
    }
  }
  async function bindSales() {
    if (busy.value || preview()) return;
    const current = entry.value;
    busy.value = true;
    try {
      const result = await bindCustomer(current, me.value, request);
      toast(result);
      if (current === entry.value) {
        dismissEntry();
        shopTarget = { tab: 'goods' };
        shop(true);
      }
    } catch (e) {
      message.value = e.message;
    } finally {
      busy.value = false;
    }
  }
  function openTicket() {
    if (busy.value || preview()) return;
    try {
      prepareTicket(entry.value, me.value);
      openPage(root + 'counter', true);
    } catch (e) {
      message.value = e.message;
    }
  }
  onLoad((q) => {
    receivePromotion(q);
    if (allJobs.includes(q?.go) || q?.go === 'customer') shortcut = q.go;
    if (shortcut === 'customer') shopTarget = shoppingEntry(q);
  });
  onShow(() => {
    const next = takePromotion();
    if (next || !isCurrent(entry.value)) {
      dismissEntry();
      entry.value = next;
    }
    if (entry.value) {
      shortcut = '';
      shopTarget = {};
    }
    refresh();
  });
  async function refresh() {
    const current = ++generation;
    queues.value = [];
    summary.value = {};
    recent.value = [];
    choose.value = false;
    queueFailed.value = false;
    loading.value = true;
    local.value = preview();
    message.value = '';
    me.value = null;
    try {
      const person = await identity();
      if (current !== generation) return;
      me.value = person;
      if (me.value && shortcut) {
        const key = shortcut;
        shortcut = '';
        if (key === 'customer') {
          if (local.value || access(me.value, key)) shop(true);
          else {
            shopTarget = {};
            message.value = '请使用会员账号订购商品';
          }
        } else if (local.value || access(me.value, key)) enter(key, me.value, true, true);
        else message.value = '当前登录账号未开通「' + pages[key][0] + '」权限。';
        if (message.value) void getCounts(person, current);
      } else if (person) void getCounts(person, current);
    } catch (e) {
      if (current !== generation) return;
      message.value = e.message;
      forceChange.value = e.code === 'MUST_CHANGE_PASSWORD';
    } finally {
      if (current === generation) loading.value = false;
    }
  }
  function go(key, quick = false) {
    enter(key, me.value, false, quick);
  }
  function select() {
    choose.value = false;
    refresh();
  }
  async function switchServer(next) {
    if (busy.value) return;
    busy.value = true;
    try {
      await connect(next);
      shortcut = '';
      shopTarget = {};
      forceChange.value = false;
      password.value = '';
      newPassword.value = '';
      await refresh();
    } catch (e) {
      toast(e.message);
    } finally {
      busy.value = false;
    }
  }
  async function authenticate() {
    if (busy.value) return;
    busy.value = true;
    message.value = '';
    try {
      if (forceChange.value) {
        await request('/auth/password', {
          old_password: password.value,
          new_password: newPassword.value,
        });
        forgetSession();
        forceChange.value = false;
        message.value = '密码已修改，请重新登录。';
      } else {
        if (!username.value.trim() || !password.value) throw new Error('请填写账号和密码');
        const account = await login(username.value, password.value);
        forceChange.value = account.must_change_password;
        if (!forceChange.value) await refresh();
      }
    } catch (e) {
      message.value = e.message;
    } finally {
      busy.value = false;
      password.value = '';
      newPassword.value = '';
    }
  }
  async function logout() {
    if (!(await confirm('退出工作台', '退出后需重新登录才能办理工作。'))) return;
    shortcut = '';
    shopTarget = {};
    try {
      await signOut();
    } catch {
      toast('已清除本机登录，会话注销未确认');
    }
    await refresh();
  }
</script>
<style lang="scss">
  @import './work.scss';
</style>
<style scoped>
  .crew-home {
    background: linear-gradient(#dcf4ea 0, #eef5f2 640rpx);
  }
  .crew-heading {
    padding: 2rpx 4rpx 25rpx;
  }
  .home-avatar {
    flex-shrink: 0;
    width: 76rpx;
    height: 76rpx;
    border: 4rpx solid #ffffffb3;
    border-radius: 50%;
    display: flex;
    align-items: center;
    justify-content: center;
    color: white;
    background: #097d6d;
    font-size: 34rpx;
    font-weight: 700;
    box-shadow: 0 6rpx 16rpx #104e4110;
  }
  .crew-switch,
  .hero-button,
  .desk-login {
    font: inherit;
    font-size: 25rpx;
    padding: 15rpx 19rpx;
    margin: 0;
    border: 0;
    border-radius: 40rpx;
    display: flex;
    gap: 8rpx;
    align-items: center;
    justify-content: center;
    line-height: 1.35;
    white-space: nowrap;
  }
  .crew-switch {
    background: #ffffffd9;
    color: #08695a;
    font-weight: 600;
  }
  .hero-button {
    background: #ffe49b;
    margin-top: 21rpx;
    color: #113d36;
    font-weight: 650;
  }
  .desk-login {
    color: #0a6c5a;
    font-weight: 650;
    background: #fff;
    border-radius: 22rpx;
    padding: 21rpx 23rpx;
    margin-bottom: 20rpx;
  }
  .desk-login .small-note {
    color: #5b726f;
    font-size: 22rpx;
    font-weight: 400;
    text-align: right;
    margin-left: 5rpx;
  }
  .crew-identity {
    flex-shrink: 0;
  }
  .crew-dept {
    line-height: 1.45;
  }
  .queues {
    display: flex;
    flex-wrap: wrap;
    gap: 14rpx;
  }
  .queue {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 13rpx;
    border-radius: 22rpx;
    min-width: 45%;
    flex: 1;
    padding: 22rpx 24rpx;
    background: #fff;
    border: 2rpx solid #d5ebe1;
    box-shadow: 0 5rpx 18rpx #085f4807;
    color: #124842;
    font-size: 28rpx;
    font-weight: 650;
    white-space: nowrap;
  }
  .amount {
    margin-left: auto;
    font-size: 36rpx;
    line-height: 1.2;
    font-weight: 750;
    font-variant-numeric: tabular-nums;
    color: #c5680f;
  }
  .desk-title {
    padding: 18rpx 5rpx 11rpx;
  }
  .desk-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 14rpx;
    margin-bottom: 21rpx;
  }
  .action-row {
    background: #fff;
    border-radius: 24rpx;
    padding: 25rpx 17rpx;
    display: flex;
    align-items: center;
    gap: 14rpx;
    font-size: 28rpx;
    font-weight: 650;
  }
  .action-row:only-child {
    grid-column: 1/-1;
  }
  .three-up {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
  .three-up .action-row {
    flex-direction: column;
    align-items: center;
    justify-content: center;
    padding: 22rpx 6rpx;
    gap: 10rpx;
    font-size: 26rpx;
  }
  .today-figures {
    padding-top: 18rpx;
    margin-top: 12rpx;
    border-top: 1rpx solid #e5f1ec;
  }
  .today-figures > view {
    text-align: center;
    flex: 1;
  }
  .today-figures .amount {
    color: #07564e;
    font-size: 43rpx;
    font-weight: 750;
  }
  .today-figures > view + view {
    border-left: 1rpx solid #e5f1ec;
  }
  .desk-icon {
    background: #def7ed;
    width: 72rpx;
    height: 72rpx;
    border-radius: 24rpx;
    display: flex;
    justify-content: center;
    align-items: center;
    flex-shrink: 0;
  }
  .tone-counter,
  .tone-merchant,
  .tone-manage,
  .tone-shop,
  .tone-expenses {
    background: #fff1d7;
    color: #985b14;
  }
  .tone-route,
  .tone-apply,
  .tone-channel,
  .tone-leave {
    background: #e5f1ff;
    color: #255d96;
  }
  .tone-station,
  .tone-board,
  .tone-trip {
    background: #f0ebff;
    color: #6f58a6;
  }
  .recent-row,
  .login-role {
    border-top: 1rpx solid #e7f0eb;
    padding: 20rpx 0;
    margin-top: 6rpx;
  }
  .recent-row:last-child,
  .login-role:last-child {
    padding-bottom: 0;
  }
  .case-type {
    border-radius: 18rpx;
    height: 79rpx;
    width: 79rpx;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
    font-size: 25rpx;
    font-weight: 600;
  }
  .case-title {
    display: block;
    font-size: 28rpx;
    color: #163b37;
    font-weight: 650;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 24rpx 9rpx;
  }
  .directory-tip {
    margin-bottom: 23rpx;
  }
  .tile {
    display: flex;
    align-items: center;
    justify-content: center;
    flex-direction: column;
    gap: 9rpx;
    font-size: 26rpx;
    min-height: 114rpx;
    font-weight: 500;
  }
  .tile .desk-icon {
    width: 80rpx;
    height: 80rpx;
    border-radius: 28rpx;
  }
  .tile:active,
  .action-row:active,
  .recent-row:active,
  .queue:active {
    opacity: 0.66;
  }
  @media (max-width: 345px) {
    .desk-login .small-note {
      display: none;
    }
    .desk-login {
      justify-content: center;
    }
  }
</style>
