<template>
  <s-layout :title="revision ? '补充申请' : '发起申请'" :on-share-app-message="false">
    <view class="work">
      <WorkState v-if="!me" :error="error" @retry="refresh" />
      <template v-else>
        <view class="block hero">
          <text class="muted"
            >{{ me.department }} · {{ me.name }} · {{ local ? '模拟数据' : '业务后台' }}</text
          >
          <text class="headline gap">{{ revision ? '补充材料' : forms[kind].name + '申请' }}</text>
          <view class="sub">{{ local ? routeText : '基础流程 · ' + routeText }}</view>
          <text class="mini" v-if="!local">提交确认时获取实际审批岗位和加签顺序。</text>
        </view>
        <view v-if="!revision" class="block kinds">
          <view
            v-for="key in kinds"
            :key="key"
            class="kind"
            :class="{ chosen: kind === key }"
            @tap="choose(key)"
          >
            <uni-icons
              :type="forms[key].icon"
              :color="kind === key ? '#08786d' : '#526f69'"
              size="23"
            />
            <text>{{ forms[key].name }}</text>
          </view>
        </view>
        <view v-else class="notice">补件要求 · {{ lastNote }}</view>
        <view class="block">
          <text class="strong">申请内容</text>
          <input class="input" v-model="draft.title" maxlength="100" placeholder="填写申请标题" />
          <view class="field" v-for="field in forms[kind].fields" :key="field.key">
            <text>{{ field.label }}</text>
            <picker
              v-if="field.type === 'select'"
              :range="field.options"
              :value="field.options.indexOf(draft[field.key])"
              @change="change(field, $event)"
              ><view>{{ draft[field.key] }} ﹀</view></picker
            >
            <picker
              v-else-if="field.type === 'date' || field.type === 'time'"
              :mode="field.type"
              :value="draft[field.key]"
              @change="change(field, $event)"
              ><view>{{ draft[field.key] }} ﹀</view></picker
            >
            <input
              v-else
              :type="
                field.type === 'money' ? 'digit' : field.type === 'integer' ? 'number' : 'text'
              "
              :maxlength="field.type === 'text' ? 100 : 14"
              :value="draft[field.key]"
              @input="change(field, $event)"
              :placeholder="field.type === 'money' ? '0.00' : '请填写'"
            />
          </view>
          <view v-if="summary" class="pair"
            ><text>合计</text><text class="strong">{{ summary }}</text></view
          >
          <textarea class="area" v-model="draft.reason" maxlength="500" :placeholder="hint" />
          <MaterialImages :key="kind" v-model="pictures" editable :disabled="busy" />
        </view>
        <view class="notice" v-if="['expenses', 'purchase'].includes(kind)"
          >金额以元填写。正式提交时按部门本月预算核对，额度不足转预算负责人确认。</view
        >
        <view v-if="validation" class="notice">{{ validation }}</view>
        <button class="btn" :loading="busy" :disabled="busy" @tap="submit">{{
          revision ? '提交补件' : '提交审批'
        }}</button>
        <button class="btn plain gap" v-if="!revision" @tap="myList">查看我的申请</button>
        <WorkNav :me="me" current="apply" :busy="busy" :guard="canLeave" />
      </template>
    </view>
  </s-layout>
</template>
<script setup>
  import { ref, computed } from 'vue';
  import { onLoad } from '@dcloudio/uni-app';
  import {
    forms,
    stages,
    serialize,
    initial,
    parseCents,
    money,
    itinerary,
    createKey,
  } from './model.js';
  import {
    useWork,
    application,
    request,
    decide,
    sendForm,
    toast,
    root,
    confirm,
    openPage,
    path,
  } from './work.js';
  import WorkState from './WorkState.vue';
  import WorkNav from './WorkNav.vue';
  import MaterialImages from './MaterialImages.vue';
  import { submitPictures } from './materials.js';
  import { preview as previewMode } from './work.js';
  const pictures = ref([]);
  const savedImages = {};
  let owner = '';
  const kinds = Object.keys(forms),
    kind = ref('leave'),
    draft = ref(initial('leave')),
    drafts = {};
  const revision = ref(''),
    version = ref(0),
    lastNote = ref(''),
    validation = ref('');
  let idempotency = createKey(),
    fingerprint = '';
  onLoad((q) => {
    revision.value = q?.revise || '';
    if (kinds.includes(q?.kind)) choose(q.kind);
  });
  const { me, busy, error, local, run, refresh } = useWork(
    'apply',
    async (person) => {
      const active = (previewMode() ? 'local:' : 'service:') + person.id;
      if (owner && owner !== active) {
        for (const state of [drafts, savedImages])
          for (const k of Object.keys(state)) delete state[k];
        version.value = 0;
        pictures.value = [];
        draft.value = initial(kind.value);
        fingerprint = '';
        idempotency = createKey();
      }
      owner = active;
      if (!revision.value) return;
      const row = await application(person, revision.value);
      if (!row.mine || row.stage !== 'revision' || row.status !== 1)
        throw new Error('该申请当前不能补件');
      if (row.version !== version.value) {
        kind.value = row.kind;
        version.value = row.version;
        draft.value = initial(row.kind, row.form);
        pictures.value = (row.form.attachments || []).map((id) => ({ id }));
        lastNote.value = row.history[row.history.length - 1]?.note || '请核对后重新提交';
      }
    },
    () => true,
  );
  function canLeave() {
    const changed =
      revision.value ||
      pictures.value.length ||
      Object.values(savedImages).some((arr) => arr.length) ||
      Object.entries({ ...drafts, [kind.value]: draft.value }).some(
        ([key, obj]) => JSON.stringify(obj) !== JSON.stringify(initial(key)),
      );
    return !changed || confirm('离开申请页', '尚未提交的编辑内容会丢失，确认离开吗？', '离开');
  }
  function choose(key) {
    if (!revision.value && !busy.value && key !== kind.value) {
      drafts[kind.value] = draft.value;
      savedImages[kind.value] = pictures.value;
      kind.value = key;
      pictures.value = savedImages[key] || [];
      draft.value = drafts[key] || initial(key);
      validation.value = '';
    }
  }
  function change(field, event) {
    draft.value[field.key] =
      field.type === 'select' ? field.options[Number(event.detail.value)] : event.detail.value;
  }
  const hint = computed(
    () =>
      ({
        leave: '请说明请假原因和工作交接事项',
        trip: '请填写行程和任务安排',
        purchase: '请说明采购用途与比价情况',
        contracts: '请简述合同重点条款和风险',
      }[kind.value] || '请填写申请说明'),
  );
  const routeText = computed(() => {
    const data = { ...draft.value, kind: kind.value };
    try {
      data.amount_cents = parseCents(data.amount_cents || '0');
    } catch {
      data.amount_cents = 0;
    }
    return itinerary(data)
      .map((key) => stages[key])
      .join(' → ');
  });
  const summary = computed(() => {
    const f = draft.value;
    if (f.start && f.end) {
      const n = 1 + (Date.parse(f.end) - Date.parse(f.start)) / 86400000;
      return n > 0 ? n + ' 天' : '请核对日期';
    }
    if (f.start_time && f.end_time) {
      const time = (t) => Number(t.slice(0, 2)) * 60 + Number(t.slice(3));
      const minutes = time(f.end_time) - time(f.start_time);
      return minutes > 0
        ? Math.floor(minutes / 60) + ' 小时 ' + (minutes % 60) + ' 分钟'
        : '请核对时间';
    }
    if (kind.value === 'purchase' && f.price_cents && f.quantity) {
      try {
        return money(parseCents(f.price_cents) * Number(f.quantity));
      } catch {
        return '请核对金额';
      }
    }
    return '';
  });
  const myList = () => openPage(root + 'approval?tab=mine', true);
  function submit() {
    run(async (person) => {
      let form;
      try {
        form = serialize(kind.value, draft.value);
        validation.value = '';
      } catch (e) {
        validation.value = e.message;
        toast(e.message);
        return;
      }
      const route = local.value ? null : await request('/work/applications/preview', {
        form,
        ...(revision.value ? { application_id: revision.value, version: version.value } : {}),
      });
      if (!local.value && (!route?.route?.length || !Number.isInteger(route.revision)))
        throw new Error('无法核对审批流程，请刷新重试');
      const steps = route ? route.route.map((key) => stages[key] || key).join(' → ') : routeText.value;
      if (
        !(await confirm(
          revision.value ? '提交补件' : '提交审批',
          form.title + ' · ' + steps,
          '提交',
        ))
      )
        return;
      if (pictures.value.length)
        form.attachments = await submitPictures(pictures.value, 'work_form');
      const signature = JSON.stringify(form);
      if (fingerprint && signature !== fingerprint) idempotency = createKey();
      fingerprint = signature;
      const row = revision.value
        ? await decide(person, revision.value, {
            version: version.value,
            action: 'resubmit',
            note: '已按要求补充申请资料',
            form,
          })
        : await sendForm(person, form, idempotency, route?.revision);
      openPage(root + 'approval?tab=mine&id=' + path(row.id), true);
    });
  }
</script>
<style lang="scss">
  @import './work.scss';
</style>
<style scoped>
  .work .block.kinds {
    display: grid !important;
    grid-template-columns: repeat(4, 1fr);
    padding: 17rpx;
    gap: 10rpx;
  }
  .kind {
    display: flex;
    align-items: center;
    justify-content: center;
    flex-direction: column;
    gap: 7rpx;
    padding: 15rpx 0;
    color: #4c6660;
    font-size: 26rpx;
    border-radius: 20rpx;
  }
  .chosen {
    background: #dff5eb;
    color: #08786d;
    font-weight: 700;
  }
</style>
