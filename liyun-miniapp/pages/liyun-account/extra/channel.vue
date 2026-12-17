<template>
  <s-layout title="城市与渠道">
    <view class="account-screen">
      <view class="panel hero">
        <text class="caption">渠道经营工作台</text>
        <text class="page-title workbench-title">城市与渠道</text>
        <text class="caption"
          >{{ activeGrants.length }} 个有效城市授权 · {{ reportedCount }} 名已报备成员</text
        >
      </view>

      <view class="panel spread" role="button" @tap="showDesk">
        <uni-icons type="scan" color="#167761" size="22" />
        <text class="item-title">我的推广码</text>
        <text class="meta">客户码 · 推荐码 · 公司码</text>
        <uni-icons type="right" color="#287968" size="14" />
      </view>

      <view class="tabs">
        <view
          v-for="item in tabs"
          :key="item.id"
          class="tab"
          :class="{ active: tab === item.id }"
          @tap="tab = item.id"
          >{{ item.label }}</view
        >
      </view>

      <template v-if="tab === 'city'">
        <view class="panel">
          <view class="spread">
            <text class="section-title">城市总代理授权</text>
            <text class="text-action" @tap="editGrant()">新增授权</text>
          </view>
          <text class="meta"
            >同一地级市的有效授权时段不得重叠。合同期按签署件录入，通常为三年。</text
          >
        </view>
        <view v-for="grant in state.grants" :key="grant.id" class="panel entry">
          <view class="spread"
            ><text class="item-title">{{ grant.city }}</text
            ><text class="tag">{{ grantLabel(grant) }}</text></view
          >
          <text class="meta"
            >总代理 {{ grant.agent }} · {{ grant.strict ? '重点城市' : '常规城市' }}</text
          >
          <text class="meta">{{ grant.startsOn }} 至 {{ grant.endsOn }}</text>
          <view class="actions">
            <button class="button quiet fill" @tap="editGrant(grant)">编辑授权</button>
            <button class="button fill" @tap="toggleGrant(grant)">{{
              grant.active ? '暂停授权' : '启用授权'
            }}</button>
          </view>
        </view>
        <view class="panel">
          <text class="item-title">代理办理时限</text>
          <text class="meta"
            >合同生效后 60 日内组队，成员签约后 5 个工作日内报备。期满前 60
            日可提交书面续约申请。</text
          >
        </view>
      </template>

      <template v-else-if="tab === 'member'">
        <view class="panel">
          <view class="spread"
            ><text class="section-title">成员报备</text
            ><text class="text-action" @tap="editMember()">新增成员</text></view
          >
          <text class="meta"
            >报备信息关联签约城市与区县。有效城市授权和已报备状态共同决定试算资格。试算以周一至周五为工作日。</text
          >
        </view>
        <view v-if="!state.members.length" class="panel empty"
          ><text class="item-title">暂无成员</text></view
        >
        <view v-for="member in state.members" :key="member.id" class="panel entry">
          <view class="spread">
            <text class="item-title">{{ member.name }}</text>
            <text class="tag">{{ memberReportingLabel(member, today) }}</text>
          </view>
          <text class="meta"
            >{{ grantCity(member.grantId) }} · {{ member.district }} · {{ member.role }}</text
          >
          <text class="meta"
            >签约 {{ member.joinedOn
            }}<text v-if="member.reportedOn"> · 报备 {{ member.reportedOn }}</text></text
          >
          <view class="actions">
            <button class="button quiet fill" @tap="editMember(member)">编辑资料</button>
            <button class="button fill" @tap="toggleMember(member)">{{
              member.reported ? '撤回报备' : '完成报备'
            }}</button>
          </view>
        </view>
      </template>

      <template v-else-if="tab === 'allocation'">
        <view class="panel">
          <text class="section-title">订单归属与分成</text>
          <text class="meta"
            >活动推广码 {{ PROMOTION_CODE }}。仅对新客生效，业务员绑定后 30
            日内复购按原业务归属。</text
          >
          <view class="row">
            <text class="row-label">启用推广活动</text>
            <switch :checked="state.promotionActive" color="#23706b" @change="togglePromotion" />
          </view>
          <view class="field form-top"
            ><text class="field-label">试算成交额（元）</text
            ><input
              v-model="form.amount"
              type="digit"
              class="input"
              maxlength="11"
              placeholder="输入签收口径的成交额"
          /></view>
          <view class="field"
            ><text class="field-label">推广码</text
            ><input
              v-model="form.refCode"
              class="input"
              maxlength="20"
              placeholder="选填，可使用上方推广码"
          /></view>
          <picker
            mode="selector"
            :range="memberOptions"
            range-key="label"
            :value="selectedMemberIndex"
            @change="pickMember"
          >
            <view class="row"
              ><text class="row-label">业务归属成员</text
              ><text class="text-action"
                >{{ memberOptions[selectedMemberIndex].label }} ›</text
              ></view
            >
          </picker>
          <text class="note">身份校验：{{ memberEligibility }}</text>
          <view class="row"
            ><text class="row-label">客户已签收</text
            ><switch
              :checked="form.signed"
              color="#23706b"
              @change="form.signed = $event.detail.value"
          /></view>
          <view class="row"
            ><text class="row-label">推广新客</text
            ><switch :checked="form.newCustomer" color="#23706b" @change="switchNewCustomer"
          /></view>
          <view class="row"
            ><text class="row-label">30 日保护期内复购</text
            ><switch :checked="form.protectedRepeat" color="#23706b" @change="switchRepeat"
          /></view>
          <text class="field-label distribution-label">归属链有效层级</text>
          <view class="level-choices">
            <view
              v-for="(role, index) in CHANNEL_ROLES"
              :key="role"
              class="level-choice"
              :class="{ active: form.levels[index] }"
              @tap="form.levels[index] = !form.levels[index]"
              >{{ role }}</view
            >
          </view>
          <button class="button full" @tap="allocate">生成试算记录</button>
        </view>
        <view v-if="currentAllocation" class="panel">
          <view class="spread"
            ><text class="section-title">分成去向</text
            ><text class="tag">{{ allocationLabel(currentAllocation.group) }}</text></view
          >
          <view class="row"
            ><text>团队与城市成交额</text
            ><text class="text-action">¥{{ money(currentAllocation.gmv) }}</text></view
          >
          <view v-for="share in currentAllocation.shares" :key="share.role" class="row"
            ><text>{{ share.role }} · {{ share.rate }}%</text
            ><text>¥{{ money(share.amount) }}</text></view
          >
          <view class="row"
            ><text>站外推广方</text><text>¥{{ money(currentAllocation.promotion) }}</text></view
          >
          <view class="row"
            ><text>平台留存（含空缺层级）</text
            ><text class="text-action">¥{{ money(currentAllocation.platform) }}</text></view
          >
          <text class="note"
            >签收后次日记账，按自然月归集，次月 10 日前发放。此处仅生成试算记录。</text
          >
        </view>
        <view v-if="state.allocations.length > 1" class="panel">
          <text class="section-title">历史试算</text>
          <view
            v-for="record in state.allocations.slice(0, 10)"
            :key="record.id"
            class="row"
            @tap="currentAllocation = record"
          >
            <view class="row-text"
              ><text class="item-title">{{ record.id }} · {{ allocationLabel(record.group) }}</text
              ><text class="meta">{{ record.createdAt.slice(0, 10) }}</text></view
            >
            <text class="text-action">¥{{ money(record.gmv) }} ›</text>
          </view>
        </view>
      </template>

      <template v-else>
        <view class="panel">
          <text class="section-title">晋升资格与季度考核</text>
          <text class="meta">常规档位 10／5／3，重点城市可按签署标准采用 10／10／10。</text>
          <picker
            mode="selector"
            :range="promotionStages"
            :value="Number(assessment.tier)"
            @change="assessment.tier = Number($event.detail.value)"
          >
            <view class="row"
              ><text class="row-label">晋升层级</text
              ><text class="text-action">{{ promotionStages[assessment.tier] }} ›</text></view
            >
          </picker>
          <view class="row"
            ><text class="row-label">重点城市标准</text
            ><switch
              :checked="assessment.strict"
              color="#23706b"
              @change="assessment.strict = $event.detail.value"
          /></view>
          <view class="field form-top"
            ><text class="field-label">{{
              assessment.tier === 0 ? '完成培训与考核的推荐人数' : '已晋升到要求层级的直接下级人数'
            }}</text
            ><input v-model="assessment.achieved" type="number" class="input" maxlength="4"
          /></view>
          <view class="metrics">
            <view class="field"
              ><text class="field-label">城市上一季达成率（%）</text
              ><input v-model="assessment.previous" type="digit" class="input" maxlength="6"
            /></view>
            <view class="field"
              ><text class="field-label">城市本季达成率（%）</text
              ><input v-model="assessment.current" type="digit" class="input" maxlength="6"
            /></view>
          </view>
          <view class="field"
            ><text class="field-label">渠道保级线（%）</text
            ><input v-model="assessment.retentionLine" type="digit" class="input" maxlength="6"
          /></view>
          <view class="metrics">
            <view class="field"
              ><text class="field-label">渠道上一季达成率（%）</text
              ><input v-model="assessment.channelPrevious" type="digit" class="input" maxlength="6"
            /></view>
            <view class="field"
              ><text class="field-label">渠道本季达成率（%）</text
              ><input v-model="assessment.channelCurrent" type="digit" class="input" maxlength="6"
            /></view>
          </view>
          <button class="button full" @tap="assess">保存并查看结果</button>
        </view>
        <view v-if="result" class="panel">
          <text class="section-title">考核结果</text>
          <view class="row"
            ><text>晋升门槛 {{ result.limit }} 人</text
            ><text class="tag">{{ result.qualified ? '具备晋升资格' : '继续培养' }}</text></view
          >
          <view class="row"
            ><text>城市合同考核</text
            ><text class="tag">{{
              result.rectify ? '连续两季低于 60%，提交整改' : '未触发整改'
            }}</text></view
          >
          <view class="row"
            ><text>渠道保级</text
            ><text class="tag">{{
              result.downgrade ? '连续两季低于保级线' : '未触发降级'
            }}</text></view
          >
          <text class="note"
            >城市合同首个考核期为六个月。晋升通过后，城市总候选人仍须完成独立签约与授权。</text
          >
        </view>
      </template>

      <AccountSheet
        :open="sheet === 'grant'"
        :title="grantForm.id ? '编辑城市授权' : '新增城市授权'"
        @close="sheet = ''"
      >
        <view class="field"
          ><text class="field-label">地级市</text
          ><input v-model="grantForm.city" class="input" maxlength="30" placeholder="例如 张家界市"
        /></view>
        <view class="field"
          ><text class="field-label">代理方</text
          ><input
            v-model="grantForm.agent"
            class="input"
            maxlength="30"
            placeholder="输入代理名称"
        /></view>
        <picker
          mode="date"
          :value="grantForm.startsOn"
          @change="grantForm.startsOn = $event.detail.value"
        >
          <view class="row"
            ><text>起始日期</text><text class="text-action">{{ grantForm.startsOn }} ›</text></view
          >
        </picker>
        <picker
          mode="date"
          :value="grantForm.endsOn"
          @change="grantForm.endsOn = $event.detail.value"
        >
          <view class="row"
            ><text>届满日期</text><text class="text-action">{{ grantForm.endsOn }} ›</text></view
          >
        </picker>
        <view class="row"
          ><text>重点城市</text
          ><switch
            :checked="grantForm.strict"
            color="#23706b"
            @change="grantForm.strict = $event.detail.value"
        /></view>
        <view class="row"
          ><text>启用授权</text
          ><switch
            :checked="grantForm.active"
            color="#23706b"
            @change="grantForm.active = $event.detail.value"
        /></view>
        <button class="button full sheet-button" @tap="saveGrant">保存授权</button>
      </AccountSheet>

      <AccountSheet
        :open="sheet === 'report'"
        :title="memberForm.id ? '编辑成员报备' : '新增成员报备'"
        @close="sheet = ''"
      >
        <view class="field"
          ><text class="field-label">成员名称</text
          ><input v-model="memberForm.name" class="input" maxlength="24" placeholder="输入成员姓名"
        /></view>
        <view class="field"
          ><text class="field-label">所属区县</text
          ><input
            v-model="memberForm.district"
            class="input"
            maxlength="24"
            placeholder="例如 永定区"
        /></view>
        <picker
          mode="selector"
          :range="state.grants"
          range-key="city"
          @change="memberForm.grantId = state.grants[Number($event.detail.value)].id"
        >
          <view class="row"
            ><text>所属城市</text
            ><text class="text-action">{{ grantCity(memberForm.grantId) }} ›</text></view
          >
        </picker>
        <picker
          mode="selector"
          :range="CHANNEL_ROLES"
          @change="memberForm.role = CHANNEL_ROLES[Number($event.detail.value)]"
        >
          <view class="row"
            ><text>成员层级</text><text class="text-action">{{ memberForm.role }} ›</text></view
          >
        </picker>
        <picker
          mode="date"
          :value="memberForm.joinedOn"
          @change="memberForm.joinedOn = $event.detail.value"
        >
          <view class="row"
            ><text>签约日期</text><text class="text-action">{{ memberForm.joinedOn }} ›</text></view
          >
        </picker>
        <view class="row"
          ><text>已完成报备</text
          ><switch
            :checked="memberForm.reported"
            color="#23706b"
            @change="memberForm.reported = $event.detail.value"
        /></view>
        <picker
          v-if="memberForm.reported"
          mode="date"
          :value="memberForm.reportedOn || today"
          @change="memberForm.reportedOn = $event.detail.value"
        >
          <view class="row"
            ><text>报备日期</text
            ><text class="text-action">{{ memberForm.reportedOn || today }} ›</text></view
          >
        </picker>
        <button class="button full sheet-button" @tap="saveMember">保存成员</button>
      </AccountSheet>
    </view>
  </s-layout>
</template>

<script setup>
  import { localStorageAdapter } from "../../../mock/local-storage.js";
  import { computed, reactive, ref } from 'vue';
  import { onShow } from '@dcloudio/uni-app';
  import AccountSheet from '../AccountSheet.vue';
  import { showDesk } from './promo-navigation.js';
  import {
    CHANNEL_ROLES,
    PROMOTION_CODE,
    createChannelStore,
    evaluateChannel,
    isGrantEffective,
    isReportEffective,
    memberReportingLabel,
  } from '../../../mock/channel.js';

  const today = new Date(Date.now() + 8 * 3600000).toISOString().slice(0, 10);
  const store = createChannelStore(localStorageAdapter);
  const state = ref(store.read());
  const tabs = [
    { id: 'city', label: '城市授权' },
    { id: 'member', label: '成员报备' },
    { id: 'allocation', label: '分成试算' },
    { id: 'assessment', label: '晋升考核' },
  ];
  const tab = ref('city');
  const sheet = ref('');
  const grantForm = reactive({});
  const memberForm = reactive({});
  const form = reactive({
    amount: '100',
    refCode: '',
    signed: true,
    newCustomer: false,
    protectedRepeat: true,
    levels: [true, true, true, true],
  });
  const memberId = ref(state.value.members[0]?.id || '');
  const currentAllocation = ref(state.value.allocations[0] || null);
  const assessment = reactive({ ...state.value.assessment });
  const result = ref(evaluateChannel(assessment));
  const promotionStages = ['业务员 → 业务经理', '业务经理 → 企业合伙人', '企业合伙人 → 城市总'];
  const activeGrants = computed(() =>
    state.value.grants.filter((grant) => isGrantEffective(grant, today)),
  );
  const reportedCount = computed(
    () => state.value.members.filter((member) => isReportEffective(member, today)).length,
  );
  const memberOptions = computed(() => [
    { id: '', label: '暂不指定' },
    ...state.value.members.map((entry) => ({
      id: entry.id,
      label: entry.name + ' · ' + entry.role,
    })),
  ]);
  const selectedMemberIndex = computed(() =>
    Math.max(
      0,
      memberOptions.value.findIndex(({ id }) => id === memberId.value),
    ),
  );
  const selectedMember = computed(() =>
    state.value.members.find(({ id }) => id === memberId.value),
  );
  const eligibleMember = computed(() =>
    Boolean(
      isReportEffective(selectedMember.value, today) &&
        activeGrants.value.some(({ id }) => id === selectedMember.value.grantId),
    ),
  );
  const memberEligibility = computed(() => {
    if (!selectedMember.value) return '尚未选择业务成员';
    return eligibleMember.value ? '报备有效，可进入业务归属链' : '未报备或城市授权未生效';
  });
  onShow(() => {
    state.value = store.read();
  });
  function act(action, title) {
    try {
      const returned = action();
      state.value = store.read();
      uni.showToast({ title, icon: 'success' });
      return returned;
    } catch (error) {
      uni.showToast({ title: error.message, icon: 'none' });
      return null;
    }
  }
  function grantLabel(grant) {
    if (!grant.active) return '已暂停';
    if (grant.endsOn < today) return '已届满';
    return grant.startsOn > today ? '待生效' : '有效';
  }
  function grantCity(id) {
    return state.value.grants.find((grant) => grant.id === id)?.city || '选择城市';
  }
  function editGrant(grant) {
    Object.assign(
      grantForm,
      grant || {
        id: '',
        city: '',
        agent: '',
        startsOn: today,
        endsOn: Number(today.slice(0, 4)) + 3 + today.slice(4),
        active: true,
        strict: false,
      },
    );
    sheet.value = 'grant';
  }
  function saveGrant() {
    if (act(() => store.saveGrant(grantForm), '授权已保存')) sheet.value = '';
  }
  function toggleGrant(grant) {
    act(() => store.setGrantActive(grant.id, !grant.active), '状态已更新');
  }
  function editMember(member) {
    if (!state.value.grants.length) {
      uni.showToast({ title: '请先添加城市授权', icon: 'none' });
      return;
    }
    Object.assign(
      memberForm,
      member || {
        id: '',
        grantId: state.value.grants[0].id,
        name: '',
        district: '',
        role: CHANNEL_ROLES[0],
        joinedOn: today,
        reportedOn: '',
        reported: false,
      },
    );
    sheet.value = 'report';
  }
  function saveMember() {
    if (act(() => store.saveMember(memberForm), '成员已保存')) sheet.value = '';
  }
  function toggleMember(member) {
    act(
      () => store.saveMember({ ...member, reported: !member.reported, reportedOn: today }),
      '报备状态已更新',
    );
  }
  function pickMember({ detail }) {
    memberId.value = memberOptions.value[Number(detail.value)].id;
  }
  function switchNewCustomer({ detail }) {
    form.newCustomer = detail.value;
    if (form.newCustomer) form.protectedRepeat = false;
  }
  function switchRepeat({ detail }) {
    form.protectedRepeat = detail.value;
    if (form.protectedRepeat) form.newCustomer = false;
  }
  function togglePromotion({ detail }) {
    act(() => store.setPromotionActive(detail.value), '活动状态已保存');
  }
  function allocate() {
    const allocation = act(
      () =>
        store.saveAllocation({
          ...form,
          eligibleMember: eligibleMember.value,
          memberId: memberId.value,
          validCode: form.refCode.trim().toUpperCase() === PROMOTION_CODE,
        }),
      '试算已保存',
    );
    if (allocation) currentAllocation.value = allocation;
  }
  function assess() {
    if (act(() => store.saveAssessment(assessment), '考核结果已保存'))
      result.value = evaluateChannel(assessment);
  }
  function money(cents) {
    return (cents / 100).toFixed(2);
  }
  function allocationLabel(group) {
    return { pending: '待签收', business: '业务归属', promotion: '站外推广', platform: '平台归属' }[
      group
    ];
  }
</script>

<style scoped lang="scss" src="../account.scss"></style>
<style scoped>
  .workbench-title {
    margin-top: 14rpx;
  }
  .entry .actions,
  .form-top,
  .sheet-button {
    margin-top: 20rpx;
  }
  .distribution-label {
    margin-top: 19rpx;
  }
  .level-choices {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 10rpx;
    margin-bottom: 20rpx;
  }
  .level-choice {
    padding: 12rpx 8rpx;
    text-align: center;
    border-radius: 12rpx;
    background: #f1f5f3;
    color: #526d70;
    font-size: 23rpx;
  }
  .level-choice.active {
    background: #dcefe5;
    color: #1f5f58;
    font-weight: 700;
  }
  .metrics {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 16rpx;
  }
</style>
