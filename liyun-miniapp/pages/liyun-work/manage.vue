<template>
  <s-layout title="岗位与预算" :on-share-app-message="false">
    <view class="work">
      <WorkState v-if="!me" :error="error" @retry="refresh" />
      <template v-else>
        <Identity :me="me" job="manage" :local="local" @change="refresh" />
        <view class="block hero">
          <text class="muted">平台管理员</text>
          <text class="headline gap">岗位与预算</text>
          <text class="sub">按账号查询当前城市与部门，岗位变更会记入操作日志。</text>
        </view>
        <view class="block">
          <view class="spread">
            <text class="strong">查找员工</text>
            <text class="link" @tap="beginCreate()">新增员工或骑手</text>
          </view>
          <view class="line gap">
            <input
              v-model="username"
              :disabled="busy"
              class="input grow"
              style="margin: 0"
              placeholder="员工登录账号"
              maxlength="64"
              @input="clear"
              @confirm="find"
            />
            <button class="btn" :disabled="busy" @tap="find">查询</button>
          </view>
        </view>
        <ShopSheet
          v-if="creating"
          :busy="busy"
          :title="temporary ? '账号已创建' : '新增员工或骑手'"
          @close="closeCreate"
        >
          <template v-if="temporary">
            <view class="pair"
              ><text>登录账号</text><text selectable>{{ newId }}</text></view
            >
            <view class="pair"
              ><text>临时密码</text><text selectable>{{ temporary }}</text></view
            >
            <text class="notice">{{ local ? '仅保存在当前设备，用于预览岗位配置。' : '临时密码只在这里显示，请单独交给本人。首次登录须修改密码。' }}</text>
            <button class="btn gap" :disabled="busy" @tap="closeCreate">已记录，查看账号</button>
          </template>
          <template v-else>
            <view class="tabs gap">
              <view
                v-for="r in roleOptions"
                :key="r.id"
                :class="['tab', { active: newRole === r.id }]"
                @tap="newRole = r.id"
                >{{ r.name }}</view
              >
            </view>
            <input
              v-model="newId"
              class="input"
              placeholder="新登录账号，至少 3 个字符"
              maxlength="64"
              :disabled="busy"
            />
            <input
              v-model="newName"
              class="input"
              placeholder="员工姓名"
              maxlength="100"
              :disabled="busy"
            />
            <picker
              v-if="cities.length"
              :disabled="busy"
              :range="cities"
              :value="cityIndex"
              range-key="name"
              @change="cityIndex = Number($event.detail.value)"
            >
              <view class="field"
                ><text>所属城市</text><text>{{ cities[cityIndex].name }} ﹀</text></view
              >
            </picker>
            <text class="sub">{{
              newRole === 'rider'
                ? '骑手可接取本城任务并核销水票。'
                : '创建后，请继续选择部门和内部岗位。'
            }}</text>
            <button class="btn gap" :disabled="busy || !cities.length" @tap="create"
              >创建账号</button
            >
          </template>
        </ShopSheet>
        <template v-if="target">
          <view class="block">
            <view class="spread"
              ><text class="strong">{{ target.name }}</text
              ><text class="badge">{{ roles[target.role] || target.role }}</text></view
            >
            <text class="sub">所属城市 · {{ cityName(target.city_id) }}</text>
            <view v-if="!target.city_id || target.id === me.id" class="notice">{{
              target.id === me.id ? '不能调整本人的岗位。' : '请先为该账号绑定城市。'
            }}</view>
            <template v-else>
              <view class="field"
                ><text>部门</text
                ><input
                  v-model="department"
                  placeholder="输入部门全称"
                  maxlength="80"
                  :disabled="busy"
              /></view>
              <text class="muted gap"
                >可多选，取消所有选择会撤销内部岗位。骑手、商家、门店身份仍由原账号角色决定。</text
              >
              <view class="choices gap">
                <view
                  v-for="item in options"
                  :key="item.id"
                  :class="['choice', { selected: duties.includes(item.id) }]"
                  @tap="toggle(item.id)"
                >
                  <text v-if="duties.includes(item.id)">✓ </text>{{ item.name }}
                </view>
              </view>
              <text v-if="duties.includes('city_lead')" class="notice"
                >城市负责人可查看本城本部门汇总，与该部门主管共用一个审批环节。</text
              >
              <text v-if="duties.includes('observer')" class="notice">{{
                duties.length === 1
                  ? '仅授予部门概览，不能发起或审批申请。'
                  : '查阅岗不限制已勾选的其他职责。仅查阅时，请取消其余勾选。'
              }}</text>
              <button
                :class="['btn', 'gap', { warn: !duties.length }]"
                :disabled="busy"
                @tap="assign"
                >{{ duties.length ? '保存岗位' : '撤销内部岗位' }}</button
              >
            </template>
          </view>
          <view v-if="target.department && target.city_id" class="block">
            <text class="strong">{{ target.department }} · 部门预算</text>
            <text class="muted gap"
              >按已保存的部门设置整月预算。报销和采购提交时占用额度，通过后转为已使用。</text
            >
            <view class="field"
              ><text>月份</text
              ><picker
                mode="date"
                fields="month"
                :value="period"
                :disabled="busy"
                @change="changeMonth"
                ><view>{{ period }} ﹀</view></picker
              ></view
            >
            <template v-if="balance">
              <view class="pair"
                ><text>当前预算</text><text>{{ money(balance.limit_cents) }}</text></view
              >
              <view class="pair"
                ><text>占用 / 已用</text
                ><text
                  >{{ money(balance.held_cents) }} / {{ money(balance.used_cents) }}</text
                ></view
              >
            </template>
            <text class="muted gap" v-else>{{ budgetMessage || '本月尚未设置预算' }}</text>
            <view class="field"
              ><text>新额度（元）</text
              ><input
                v-model="amount"
                :disabled="busy"
                type="digit"
                maxlength="13"
                placeholder="请输入预算"
            /></view>
            <button class="btn soft gap" :disabled="busy || !!budgetMessage" @tap="saveBudget"
              >设置部门预算</button
            >
          </view>
        </template>
        <WorkNav :me="me" current="manage" :busy="busy" />
      </template>
    </view>
  </s-layout>
</template>
<script setup>
  import { ref } from 'vue';
  import { onHide, onLoad } from '@dcloudio/uni-app';
  import ShopSheet from '../liyun-shared/ShopSheet.vue';
  import { roles, dutyLabels, dateText, money, parseCents } from './model.js';
  import { useWork, confirm, request, path, toast } from './work.js';
  import Identity from './Identity.vue';
  import WorkState from './WorkState.vue';
  import WorkNav from './WorkNav.vue';
  const options = Object.keys(dutyLabels).map((id) => ({ id, name: dutyLabels[id] }));
  const username = ref(''),
    department = ref(''),
    target = ref(null),
    duties = ref([]);
  const period = ref(dateText().slice(0, 7)),
    amount = ref(''),
    balance = ref(null),
    budgetMessage = ref('');
  const cities = ref([]),
    creating = ref(false),
    newId = ref(''),
    newName = ref(''),
    newRole = ref('user'),
    cityIndex = ref(0),
    temporary = ref('');
  const roleOptions = [
    { id: 'user', name: '内部员工' },
    { id: 'rider', name: '配送骑手' },
  ];
  let createRole = '';
  onLoad((q) => {
    if (roleOptions.some((r) => r.id === q?.create)) createRole = q.create;
  });
  const cityName = (id) => cities.value.find((c) => c.id === id)?.name || id || '未绑定';
  const { me, busy, error, local, run, refresh } = useWork('manage', async () => {
    clear();
    if (local.value && !username.value) username.value = 'chenyue';
    cities.value = (await request('/cities')).items;
    if (createRole) {
      beginCreate(createRole);
      createRole = '';
    }
  });
  onHide(() => {
    temporary.value = '';
    creating.value = false;
  });
  function beginCreate(role = 'user') {
    if (!cities.value.length) {
      toast('暂无已开通的城市');
      return;
    }
    newId.value = '';
    newName.value = '';
    newRole.value = role;
    temporary.value = '';
    cityIndex.value = 0;
    creating.value = true;
  }
  function closeCreate() {
    const created = !!temporary.value;
    temporary.value = '';
    creating.value = false;
    if (created) {
      username.value = newId.value.trim();
      find();
    }
  }
  function create() {
    run(async () => {
      const input = {
        username: newId.value.trim(),
        name: newName.value.trim(),
        city_id: cities.value[cityIndex.value].id,
        role: newRole.value,
      };
      if (input.username.length < 3 || !input.name) throw new Error('请填写登录账号和姓名');
      const result = await request('/admin/users', input);
      if (creating.value) temporary.value = result.temporary_password;
    });
  }
  function clear() {
    target.value = null;
    balance.value = null;
    department.value = '';
    amount.value = '';
    duties.value = [];
  }
  async function loadTarget(person) {
    target.value = person;
    department.value = person.department || '';
    duties.value = [...person.duties];
    await readBudget();
  }
  function find() {
    run(async () => {
      clear();
      if (!username.value.trim()) throw new Error('请填写账号');
      await loadTarget(await request('/work/staff?username=' + path(username.value.trim())));
    });
  }
  function toggle(id) {
    if (busy.value) return;
    duties.value = duties.value.includes(id)
      ? duties.value.filter((key) => key !== id)
      : [...duties.value, id];
  }
  function assign() {
    run(async () => {
      const payload = { department: department.value.trim(), duties: [...duties.value] };
      if (payload.duties.length && !payload.department) throw new Error('请填写部门全称');
      const names = payload.duties.map((key) => dutyLabels[key]).join('、');
      if (
        !(await confirm(
          '确认岗位变更',
          target.value.name +
            ' · ' +
            (names ? payload.department + ' · ' + names : '撤销所有内部岗位') +
            '，确认保存？',
        ))
      )
        return;
      await loadTarget(await request('/work/staff/' + path(target.value.id), payload, 'PUT'));
      toast('岗位已更新');
    });
  }
  const scope = () => ({
    city_id: target.value.city_id,
    department: target.value.department,
    period: period.value,
  });
  async function readBudget() {
    balance.value = null;
    amount.value = '';
    budgetMessage.value = '';
    if (!target.value.city_id || !target.value.department) return;
    const info = scope();
    try {
      const result = await request(
        '/work/budget?city_id=' +
          path(info.city_id) +
          '&department=' +
          path(info.department) +
          '&period=' +
          info.period,
      );
      balance.value = result.configured ? result : null;
    } catch (e) {
      budgetMessage.value = e.message || '未能读取预算，请重新查询';
    }
  }
  function changeMonth(e) {
    run(async () => {
      period.value = e.detail.value.slice(0, 7);
      await readBudget();
    });
  }
  function saveBudget() {
    run(async () => {
      const data = { ...scope(), limit_cents: parseCents(amount.value) };
      if (
        !(await confirm(
          '修改预算',
          data.period +
            ' · ' +
            data.department +
            '，设置整月预算为 ' +
            money(data.limit_cents) +
            '？',
        ))
      )
        return;
      balance.value = await request('/work/budget', data, 'PUT');
      amount.value = '';
      toast('预算已更新');
    });
  }
</script>
<style lang="scss">
  @import './work.scss';
</style>
<style scoped>
  .choices {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 12rpx;
  }
  .choice {
    padding: 19rpx 0;
    text-align: center;
    font-size: 24rpx;
    border: 2rpx solid #edf3ef;
    background: #f6faf8;
    border-radius: 18rpx;
  }
  .selected {
    color: #07675c;
    background: #e8faf1;
    border-color: #198b76;
    font-weight: 650;
  }
</style>
