<template>
  <s-layout :title="information ? '个人信息' : '账户设置'">
    <view class="account-screen settings-reference">
      <template v-if="!information">
        <view class="panel hero settings-hero" @tap="showInformation">
          <view class="settings-identity">
            <image
              v-if="account.profile.avatar"
              class="settings-avatar"
              :src="account.profile.avatar"
              mode="aspectFill"
            />
            <view v-else class="settings-avatar"
              ><uni-icons type="person-filled" color="#fff" size="23"
            /></view>
            <view>
              <text class="page-title">{{ account.profile.nickname }}</text>
              <text class="caption">会员编号 {{ account.profile.id }}</text>
            </view>
          </view>
        </view>

        <view class="panel">
          <view class="row" @tap="showPhone">
            <view class="row-text"
              ><text class="row-label">手机号绑定 / 修改</text
              ><text class="meta">{{
                account.profile.phoneVerifiedAt ? '本机已校验' : '本机未校验'
              }}</text></view
            >
            <text class="muted">{{ maskPhone(account.profile.phone) }} ›</text>
          </view>
          <view class="row" @tap="security = true">
            <text class="row-label row-text">安全中心</text><text class="muted">查看 ›</text>
          </view>
        </view>

        <view class="panel">
          <view class="row" @tap="showInformation">
            <text class="row-label row-text">个人信息</text><text class="muted">›</text>
          </view>
          <view class="row" @tap="open(ACCOUNT + 'addresses')">
            <text class="row-label row-text">收货地址</text
            ><text class="muted">{{ account.addresses.length }} 个 ›</text>
          </view>
          <view class="row">
            <text class="row-label row-text">个性化推荐</text>
            <switch
              :checked="account.profile.personalized"
              color="#23706b"
              @change="changePersonalized"
            />
          </view>
        </view>
        <view class="panel">
          <view
            v-for="section in policies"
            :key="section.title"
            class="row"
            @tap="policy = section"
          >
            <text class="row-label row-text">{{ section.title }}</text
            ><uni-icons type="right" color="#627b76" size="15" />
          </view>
        </view>
      </template>
      <view v-else class="panel information-panel">
        <view class="row"
          ><text>客户编号</text><text>{{ account.profile.id }}</text></view
        >
        <view class="row" @tap="showEditor"
          ><text>昵称</text><text>{{ account.profile.nickname }} ›</text></view
        >
        <view class="row" @tap="showEditor"
          ><text>头像</text>
          <image
            v-if="account.profile.avatar"
            class="settings-avatar"
            :src="account.profile.avatar"
            mode="aspectFill"
          />
          <view v-else class="settings-avatar" />
        </view>
        <view class="row" @tap="showPhone"
          ><text>手机号</text><text>{{ maskPhone(account.profile.phone) }} ›</text></view
        >
      </view>
      <AccountSheet :open="editing" title="获取你的昵称、头像" @close="editing = false">
        <text class="note profile-consent"
          >头像和昵称用于展示个人中心，可选择本机图片并填写昵称。</text
        >
        <view class="field">
          <text class="field-label">头像</text>
          <view class="avatar-row">
            <image v-if="draft.avatar" class="draft-avatar" :src="draft.avatar" mode="aspectFill" />
            <!-- #ifdef MP-WEIXIN -->
            <button
              class="button quiet"
              open-type="chooseAvatar"
              @chooseavatar="keepAvatar($event.detail.avatarUrl)"
              >选择头像</button
            >
            <!-- #endif -->
            <!-- #ifndef MP-WEIXIN -->
            <button class="button quiet" @tap="pickAvatar">选择头像</button>
            <!-- #endif -->
            <text v-if="draft.avatar" class="text-action" @tap="draft.avatar = ''">移除</text>
          </view>
        </view>
        <view class="field">
          <text class="field-label">昵称</text>
          <input v-model="draft.nickname" class="input" maxlength="20" placeholder="输入昵称" />
        </view>
        <text class="note">昵称和头像保存在本机。</text>
        <button class="button full" @tap="save">保存资料</button>
      </AccountSheet>
      <AccountSheet :open="phoneEditing" title="本机绑定手机号" @close="phoneEditing = false">
        <view class="field"
          ><text class="field-label">手机号</text
          ><input
            v-model="phoneForm.phone"
            class="input"
            type="number"
            maxlength="11"
            placeholder="输入手机号"
        /></view>
        <view class="field"
          ><text class="field-label">验证码</text>
          <view class="spread phone-code"
            ><input
              v-model="phoneForm.code"
              class="input fill"
              type="number"
              maxlength="6"
              placeholder="输入 6 位验证码"
            />
            <button class="button quiet" @tap="issueCode">生成验证码</button></view
          >
        </view>
        <text class="note">{{
          phoneForm.issued
            ? '本机验证码 ' + phoneForm.issued + '，十分钟内有效。'
            : '在本机模拟验证，不发送短信。'
        }}</text>
        <button class="button full" @tap="bindPhone">确认绑定</button>
      </AccountSheet>
      <AccountSheet :open="security" title="安全中心" @close="security = false">
        <view class="row"
          ><text class="row-label">本机绑定状态</text
          ><text class="tag">{{
            account.profile.phoneVerifiedAt ? '已校验' : '未校验'
          }}</text></view
        >
        <view v-if="account.profile.phoneVerifiedAt" class="row"
          ><text class="row-label">最近校验日期</text
          ><text class="muted">{{ formatDate(account.profile.phoneVerifiedAt) }}</text></view
        >
        <text class="note">此页显示本机的手机号校验和协议记录。</text>
        <button class="button full quiet" @tap="managePhone">管理手机号</button>
      </AccountSheet>
      <AccountSheet :open="!!policy" :title="policy?.title || ''" @close="policy = null">
        <text class="policy-copy">{{ policy?.body }}</text>
        <view v-if="policy?.key" class="row">
          <text class="row-label">本机确认</text>
          <switch
            :checked="account.agreements[policy.key]"
            color="#23706b"
            @change="setAgreement($event.detail.value)"
          />
        </view>
        <view v-for="record in policyHistory" :key="record.id" class="row">
          <text class="row-label">{{ record.accepted ? '已确认' : '已撤回' }}</text
          ><text class="muted">{{ formatDate(record.at) }}</text>
        </view>
        <button class="button full" @tap="policy = null">关闭</button>
      </AccountSheet>
    </view>
  </s-layout>
</template>

<script setup>
  import { computed, reactive, ref } from 'vue';
  import { onLoad } from '@dcloudio/uni-app';
  import AccountSheet from '../AccountSheet.vue';
  import { ACCOUNT, formatDate, maskPhone, open, useAccount } from '../useAccount.js';

  const { account, act, store } = useAccount();
  const editing = ref(false);
  const information = ref(false);
  function showInformation() {
    open(ACCOUNT + 'settings?view=information');
  }
  const draft = reactive({});
  const policy = ref(null);
  const policyHistory = computed(() =>
    policy.value?.key
      ? account.value.agreementHistory.filter(({ key }) => key === policy.value.key)
      : [],
  );
  const security = ref(false);
  const phoneEditing = ref(false);
  const phoneForm = reactive({ phone: '', code: '', issued: '' });
  onLoad((options) => {
    information.value = options?.view === 'information';
  });
  const policies = [
    {
      title: '隐私政策摘要',
      body: '昵称、头像、手机号和收货地址由您填写或在授权后选择。这些信息保存在当前设备，用于展示账户和购物流程。',
    },
    {
      title: '隐私政策与签署记录',
      key: 'privacy',
      body: '当前版本在设备上保留昵称、头像和收货信息，用于完善个人页和选择收货地址。此页面没有上传或对外提供个人资料。',
    },
    {
      title: '用户协议与签署记录',
      key: 'terms',
      body: '购买、兑换、推荐和账户操作在本机模拟。提交后，可在相关页面查看对应记录。',
    },
    {
      title: '个人信息收集清单',
      body: '可在个人资料与收货地址管理中编辑昵称、头像、手机号、收货人与地址。删除地址后，该地址不会继续提供给结算页。',
    },
    // #ifdef MP-WEIXIN
    {
      title: '第三方信息共享说明',
      body: '本机数据不发送给第三方。微信地址、相册和分享等设备能力由您主动触发。',
    },
    {
      title: '设备权限调用列表',
      body: '选头像时由您主动访问相册或微信头像。导入收货信息时，由微信弹出系统授权，拒绝后仍可手工填写。',
    },
    {
      title: '微信小程序隐私保护指引',
      body: '分享由微信客户端提供。相册、微信地址和头像授权可以在微信设备设置中管理。',
    },
    // #endif
    // #ifndef MP-WEIXIN
    {
      title: '第三方信息共享说明',
      body: '本地体验订单不会发送给支付机构或配送商。请使用虚构的收货信息。',
    },
    {
      title: '设备权限调用列表',
      body: '收货地址可以手动填写。选择头像时，可按设备提示选择图片或取消操作。',
    },
    // #endif
  ];
  function setAgreement(value) {
    if (policy.value?.key) act(() => store.setAgreement(policy.value.key, value), '签署状态已更新');
  }
  function managePhone() {
    security.value = false;
    showPhone();
  }
  function showPhone() {
    Object.assign(phoneForm, { phone: account.value.profile.phone || '', code: '', issued: '' });
    phoneEditing.value = true;
  }
  function issueCode() {
    phoneForm.issued = act(() => store.issueDemoPhoneCode(phoneForm.phone)) || '';
  }
  function bindPhone() {
    if (act(() => store.bindDemoPhone(phoneForm.phone, phoneForm.code), '本机手机号已绑定'))
      phoneEditing.value = false;
  }
  function showEditor() {
    Object.assign(draft, account.value.profile);
    editing.value = true;
  }
  function changePersonalized({ detail }) {
    act(() => store.saveProfile({ ...account.value.profile, personalized: detail.value }));
  }
  function save() {
    if (
      act(
        () =>
          store.saveProfile({
            ...account.value.profile,
            nickname: draft.nickname,
            avatar: draft.avatar,
          }),
        '已保存',
      )
    )
      editing.value = false;
  }
  function keepAvatar(path) {
    if (!path) return;
    if (typeof uni.saveFile === 'function') {
      uni.saveFile({
        tempFilePath: path,
        success: ({ savedFilePath }) => {
          draft.avatar = savedFilePath;
        },
        fail: () => {
          uni.showToast({ title: '头像保存失败，请重新选择', icon: 'none' });
        },
      });
    } else {
      draft.avatar = path;
    }
  }
  function pickAvatar() {
    uni.chooseImage({
      count: 1,
      sizeType: ['compressed'],
      success: (result) => {
        // #ifdef H5
        const file = result.tempFiles?.[0];
        if (file instanceof Blob) {
          if (file.size > 512000) {
            uni.showToast({ title: '请选择小于 500KB 的头像', icon: 'none' });
            return;
          }
          const reader = new FileReader();
          reader.onload = () => {
            draft.avatar = String(reader.result);
          };
          reader.readAsDataURL(file);
          return;
        }
        // #endif
        keepAvatar(result.tempFilePaths[0]);
      },
    });
  }
</script>

<style scoped lang="scss" src="../account.scss"></style>
<style scoped>
  .settings-hero {
    min-height: 172rpx;
  }
  .avatar-row {
    display: flex;
    align-items: center;
    gap: 16rpx;
  }
  .draft-avatar {
    width: 68rpx;
    height: 68rpx;
    border-radius: 50%;
  }
  .phone-code .input {
    width: auto;
  }
  .policy-copy {
    display: block;
    margin: 16rpx 0 26rpx;
    color: #526d70;
    font-size: 28rpx;
    line-height: 1.65;
  }

  .settings-reference {
    padding: 0 0 28rpx;
    background: #f4f4f4;
    --account-ink: #222;
    --account-muted: #777;
    --account-green: #ee291d;
    --account-border: #f2f2f2;
  }
  .settings-reference .panel {
    border: 0;
    border-radius: 0;
    padding: 0 23rpx;
    margin: 0 0 12rpx;
  }
  .settings-reference .row {
    min-height: 96rpx;
  }
  .settings-reference .settings-hero {
    color: #282828;
    background: #fff;
    min-height: 181rpx;
    padding: 27rpx 36rpx;
  }
  .settings-reference .settings-hero::before,
  .settings-reference .settings-hero::after {
    display: none;
  }
  .settings-identity {
    display: flex;
    align-items: center;
    gap: 18rpx;
  }
  .settings-reference .page-title {
    font-size: 33rpx;
  }
  .settings-reference .caption {
    color: #999;
    font-size: 23rpx;
  }
  .settings-avatar {
    width: 74rpx;
    height: 74rpx;
    flex-shrink: 0;
    border-radius: 50%;
    background: #d9d9d9;
    display: flex;
    align-items: center;
    justify-content: center;
  }
  .information-panel .settings-avatar {
    width: 64rpx;
    height: 64rpx;
    background: #eee;
  }
  .profile-consent {
    margin: 0 0 20rpx;
  }
</style>
