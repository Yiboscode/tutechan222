<template>
  <s-layout :title="!connected && referrals ? '推荐中心' : '我要推广'" :onShareAppMessage="connected ? false : shareInfo">
    <template v-if="connected">
      <OnlinePromoDesk v-if="visible" :initial="onlineKind" @change="onlineKind = $event" />
    </template>
    <PromoDesk
      v-else-if="desk"
      :member="account.profile.id"
      :initial="kind"
      :visit="visit"
      @change="kind = $event"
    />
    <view v-else class="account-screen promotion-reference">
      <view class="return-promo" role="button" @tap="showDesk">
        <uni-icons type="scan" color="#127661" size="21" />
        <text>我的推广码</text>
        <text class="code-list">客户码 · 推荐码 · 公司码</text>
        <uni-icons type="right" color="#38776a" size="15" />
      </view>
      <template v-if="referrals">
        <view class="tabs">
          <view class="tab" :class="{ active: !ended }" @tap="ended = false">进行中的活动</view>
          <view class="tab" :class="{ active: ended }" @tap="ended = true">已结束的活动</view>
        </view>
        <view v-if="ended" class="panel empty">
          <image
            class="invite-empty-art"
            src="/pages/liyun-account/extra/static/reference-account/empty-invite.jpg"
            mode="aspectFit"
          />
          <text class="meta">您还没有参加活动，赶快去参加吧</text>
        </view>
        <view v-else class="panel">
          <text class="section-title">澧沄会员推荐</text>
          <text v-if="referrer" class="meta">好友推荐 {{ referrer }}</text>
          <text class="meta">分享小程序及推荐码，好友可在推荐页查看来源。</text>
          <view class="actions">
            <button class="button" @tap="shareOpen = true">分享活动</button>
            <button class="button quiet" @tap="openPoster()">查看分享海报</button>
          </view>
        </view>
      </template>

      <template v-else>
        <view class="tabs">
          <view
            v-for="profile in roles"
            :key="profile.id"
            class="tab"
            :class="{ active: role === profile.id }"
            @tap="role = profile.id"
            >{{ profile.title }}</view
          >
        </view>
        <view class="panel hero recruitment" :class="{ captain: role === 'leader' }">
          <view class="spread">
            <view>
              <text class="caption">澧沄臻品伙伴招募</text>
              <text class="page-title recruitment-title">{{ selectedRole.title }}</text>
              <text class="caption">{{ selectedRole.intro }}</text>
            </view>
            <image
              class="recruitment-art"
              :src="dragon"
              aria-label="澧沄臻品白龙"
              mode="aspectFit"
            />
          </view>
          <view class="actions">
            <button class="button light" @tap="start">{{
              application ? '查看我的申请' : '立即申请'
            }}</button>
            <button class="button light outline" @tap="shareOpen = true">分享招募</button>
          </view>
        </view>

        <view class="tabs jump-links">
          <text class="text-action" @tap="jumpTo('promo-benefits')">平台支持 ↓</text>
          <text class="text-action" @tap="jumpTo('promo-application')">申请与记录 ↓</text>
        </view>
        <view v-if="referrer" class="panel">
          <text class="item-title">好友推荐 {{ referrer }}</text
          ><text class="meta">您可以查看介绍或发起申请。</text>
        </view>
        <view id="promo-benefits" class="panel benefits-ticket">
          <text class="section-title">伙伴支持</text>
          <view v-for="item in selectedRole.benefits" :key="item.title" class="row benefit">
            <uni-icons :type="item.icon" color="#23706b" size="23" />
            <view class="row-text"
              ><text class="item-title">{{ item.title }}</text
              ><text class="meta">{{ item.body }}</text></view
            >
          </view>
        </view>
        <view class="panel platform-support">
          <text class="section-title">平台的营销支持</text>
          <view class="support-grid">
            <view v-for="item in supportGrid" :key="item.title">
              <text class="item-title">{{ item.title }}</text>
              <text class="meta">{{ item.detail }}</text>
            </view>
          </view>
        </view>
        <view class="panel member-promo">
          <view class="row-text">
            <text class="section-title">会员福利</text>
            <text class="meta">邀请好友浏览会员活动</text>
            <button class="button quiet" @tap="openPoster(true)">查看会员海报</button>
          </view>
          <image
            class="member-art"
            :src="dragon"
            mode="aspectFit"
            aria-label="澧沄臻品白龙"
          />
        </view>
        <view id="promo-application" class="panel">
          <view class="spread">
            <text class="section-title">申请记录</text>
            <text class="text-action" @tap="start">{{
              application ? '查看进度 ›' : '发起申请 ›'
            }}</text>
          </view>
          <text v-if="!account.applications.length" class="meta">暂无申请记录</text>
          <view v-for="record in account.applications" :key="record.id" class="row">
            <view class="row-text"
              ><text class="item-title">{{ titleFor(record.role) }}</text
              ><text class="meta">{{ formatDate(record.at) }} · {{ record.id }}</text></view
            >
            <text class="tag">待审核</text>
          </view>
        </view>
        <view class="panel row" @tap="referrals = true"
          ><text class="row-label row-text">推荐中心</text
          ><uni-icons type="right" color="#627b76" size="16"
        /></view>
      </template>

      <AccountSheet
        :open="formOpen"
        :title="application ? '申请进度' : selectedRole.title + '申请'"
        @close="formOpen = false"
      >
        <view v-if="application" class="detail-group">
          <text class="tag">待审核</text>
          <text class="meta">{{ application.name }} · {{ maskPhone(application.phone) }}</text>
          <text class="meta">提交日期 {{ formatDate(application.at) }}</text>
          <text class="note">申请已保存在当前设备。</text>
        </view>
        <template v-else>
          <view class="application-art">
            <text class="section-title">推广得奖励</text>
            <image :src="reference + 'recruit-gifts.jpg'" mode="widthFix" />
          </view>
          <text class="form-caption">请填写申请资料</text>
          <view class="field"
            ><text class="field-label">姓名</text
            ><input v-model="form.name" class="input" maxlength="20" placeholder="请输入姓名"
          /></view>
          <view class="field"
            ><text class="field-label">手机</text
            ><input
              v-model="form.phone"
              class="input"
              type="number"
              maxlength="11"
              placeholder="请输入常用手机号"
          /></view>
          <checkbox-group @change="form.accepted = $event.detail.value.includes('accepted')">
            <label class="consent"
              ><checkbox value="accepted" :checked="form.accepted" color="#23706b" /><text
                >我已阅读并同意</text
              ></label
            >
          </checkbox-group>
          <text class="text-action terms-action" @tap="termsOpen = true">打开申请说明</text>
          <button class="button full" @tap="submit">提交申请</button>
        </template>
      </AccountSheet>
      <AccountSheet :open="termsOpen" title="申请说明" @close="termsOpen = false">
        <text class="meta doc-copy"
          >姓名与手机用于身份确认和后续联系。表单在此版本仅保存在本机。实际合作资格、权益、考核与结算以双方确认的协议为准。</text
        >
        <button class="button full" @tap="termsOpen = false">返回</button>
      </AccountSheet>
      <AccountSheet :open="shareOpen" title="推荐分享" @close="shareOpen = false">
        <view class="share-area">
          <text class="muted">我的推荐码</text>
          <text class="referral-code">{{ account.profile.id }}</text>
          <view class="actions share-actions">
            <button class="button quiet" @tap="copy(account.profile.id)">复制推荐码</button>
            <!-- #ifdef MP-WEIXIN -->
            <button class="button" open-type="share">分享好友</button>
            <!-- #endif -->
            <!-- #ifndef MP-WEIXIN -->
            <button class="button" @tap="copySharePath">{{
              offlineFile ? '预览好友页面' : '复制分享链接'
            }}</button>
            <!-- #endif -->
          </view>
          <button class="button quiet" @tap="openPoster()">查看分享海报</button>
        </view>
      </AccountSheet>
      <PosterSheet
        :open="posterOpen"
        :heading="referrals || memberPoster ? '澧沄会员推荐' : selectedRole.title"
        :code="account.profile.id"
        :type="referrals || memberPoster ? 'customer' : 'referral'"
        @close="posterOpen = false"
      />
    </view>
  </s-layout>
</template>

<script setup>
  import { dragon } from '../../brand.js';
  import { computed, reactive, ref } from 'vue';
  import { onHide, onLoad, onShow } from '@dcloudio/uni-app';
  import { liveMall } from '../../mall-mode.js';
  import AccountSheet from '../AccountSheet.vue';
  import OnlinePromoDesk from './OnlinePromoDesk.vue';
  import PromoDesk from './PromoDesk.vue';
  import { showDesk } from './promo-navigation.js';
  import { CODE_TYPES } from '../../../mock/promotion.js';
  import PosterSheet from '../PosterSheet.vue';
  import { ACCOUNT, copy, formatDate, maskPhone, useAccount } from '../useAccount.js';
  const { account, act, store } = useAccount();
  const reference = '/pages/liyun-account/extra/static/reference-account/';
  const supportGrid = [
    { title: '平台账号', detail: '使用专属经营入口，查看团队与客户记录。' },
    { title: '团队管理', detail: '汇总成员和推广活动，跟踪申请与进度。' },
    { title: '推广素材', detail: '查看可用于介绍商品和活动的资料。' },
    { title: '终端销售', detail: '帮助团队了解商品、配送及售后流程。' },
  ];
  const offlineFile = typeof window !== 'undefined' && !!window.__LIYUN_OFFLINE_PREVIEW__;
  const connected = ref(liveMall());
  const visible = ref(false);
  const onlineKind = ref('');
  const desk = ref(false);
  const visit = ref(false);
  const kind = ref('customer');
  const memberPoster = ref(false);
  const role = ref('referrer');
  const referrals = ref(false);
  const ended = ref(false);
  const referrer = ref('');
  const formOpen = ref(false);
  const termsOpen = ref(false);
  const shareOpen = ref(false);
  const posterOpen = ref(false);
  const form = reactive({ name: '', phone: '', accepted: false });
  const roles = [
    {
      id: 'referrer',
      title: '品牌推荐官',
      icon: 'paperplane',
      intro: '分享澧沄好物，服务身边的客户。',
      benefits: [
        { title: '产品与活动资料', body: '查看商品信息和活动入口，便于向客户介绍。', icon: 'shop' },
        {
          title: '分享与推荐记录',
          body: '通过推荐码分享，查询已提交的申请与推荐活动。',
          icon: 'scan',
        },
        { title: '培训支持', body: '了解品牌、商品和平台规则，熟悉客户服务流程。', icon: 'person' },
      ],
    },
    {
      id: 'leader',
      title: '品牌团队长',
      icon: 'staff',
      intro: '协同本地伙伴，推进服务与推广。',
      benefits: [
        { title: '本地伙伴协同', body: '了解招募、培训及工作分工。', icon: 'staff' },
        {
          title: '推广与活动支持',
          body: '使用平台提供的商品信息、推广与活动资料。',
          icon: 'paperplane',
        },
        { title: '团队申请记录', body: '查询样例申请，后续合作按协议审批。', icon: 'list' },
      ],
    },
  ];

  const selectedRole = computed(() => roles.find(({ id }) => id === role.value));
  const application = computed(() =>
    account.value.applications.find((entry) => entry.role === role.value),
  );
  const sharePath = computed(() =>
    desk.value
      ? 'pages/liyun-account/extra/promotion?type=' + kind.value + '&visit=1'
      : 'pages/liyun-account/extra/promotion?ref=' +
        encodeURIComponent(account.value.profile.id) +
        (referrals.value ? '&view=referrals' : '&role=' + encodeURIComponent(role.value)),
  );
  const shareInfo = computed(() => ({
    title: desk.value
      ? '澧沄臻品 · ' + CODE_TYPES.find((item) => item.id === kind.value).headline
      : referrals.value
      ? '澧沄会员推荐'
      : '澧沄臻品伙伴招募',
    desc: '查看澧沄臻品推广合作及会员推荐。',
    image: '',
    forward: { path: sharePath.value },
    path: sharePath.value,
  }));
  onLoad((options) => {
    onlineKind.value = options?.type || '';
    referrals.value = options?.view === 'referrals';
    // Keep links already shared by the recruitment and member activity pages working.
    desk.value = !referrals.value && options?.view !== 'recruit' && !options?.role && !options?.ref;
    const selected = CODE_TYPES.find((item) => item.id === options?.type);
    if (selected) {
      kind.value = selected.id;
      visit.value = options?.visit === '1';
    }
    const code = (options?.ref || '').toString();
    if (/^[A-Z0-9-]{4,24}$/i.test(code)) referrer.value = code;
    if (roles.some(({ id }) => id === options?.role)) role.value = options.role;
  });
  onShow(() => {
    connected.value = liveMall();
    visible.value = true;
  });
  // Do not retain an account's QR or outstanding requests across login changes.
  onHide(() => { visible.value = false; });
  function titleFor(value) {
    return roles.find(({ id }) => id === value)?.title;
  }
  function start() {
    Object.assign(form, { name: '', phone: account.value.profile.phone, accepted: false });
    formOpen.value = true;
  }
  function submit() {
    act(() => store.applyForPromotion({ ...form, role: role.value }), '申请已提交');
  }
  function openPoster(forMember = false) {
    memberPoster.value = forMember;
    shareOpen.value = false;
    posterOpen.value = true;
  }
  function jumpTo(id) {
    uni.pageScrollTo({ selector: '#' + id, duration: 300 });
  }
  function copySharePath() {
    // #ifdef H5
    const path = '/' + sharePath.value;
    if (offlineFile) {
      shareOpen.value = false;
      uni.navigateTo({ url: path });
      return;
    }
    const link = new URL(location.href);
    if (link.hash.startsWith('#/')) {
      link.hash = path;
    } else {
      const basePath = link.pathname.replace(/\/pages\/.*$/, '').replace(/\/$/, '');
      const [route, query] = path.split('?');
      link.pathname = basePath + route;
      link.search = query;
    }
    copy(link.href);
    // #endif
    // #ifndef H5
    copy('/' + sharePath.value);
    // #endif
  }
</script>

<style scoped lang="scss" src="../account.scss"></style>
<style scoped>
  .return-promo {
    display: flex;
    align-items: center;
    gap: 14rpx;
    padding: 22rpx;
    background: #eef8f4;
    border-radius: 22rpx;
    color: #125b4e;
    font-size: 28rpx;
    font-weight: 650;
  }
  .code-list {
    flex: 1;
    text-align: right;
    font-size: 22rpx;
    font-weight: 400;
    color: #437369;
  }
  .jump-links {
    justify-content: space-around;
    padding: 16rpx 8rpx;
  }
  .recruitment-title {
    margin-top: 13rpx;
  }
  .recruitment .outline {
    background: #ffffff18;
    border: 1rpx solid #ffffff6f;
    color: #fff;
  }
  .benefit {
    padding-top: 13rpx;
    padding-bottom: 13rpx;
  }
  .consent {
    display: flex;
    align-items: center;
    font-size: 26rpx;
  }
  .terms-action {
    display: block;
    margin: 12rpx 0 22rpx;
  }
  .doc-copy {
    margin: 15rpx 0 23rpx;
  }
  .share-area {
    display: flex;
    flex-direction: column;
    align-items: center;
    padding: 20rpx 0;
  }
  .referral-code {
    font-size: 42rpx;
    color: #1f5f58;
    font-weight: 750;
    margin-top: 8rpx;
    letter-spacing: 3rpx;
  }
  .share-actions {
    justify-content: center;
  }

  .promotion-reference {
    background: #fff;
    --account-green: #ee2b1d;
    --account-muted: #705329;
  }
  .promotion-reference > .tabs {
    border: 0;
    border-radius: 0;
  }
  .promotion-reference .tab {
    border-radius: 0;
  }
  .promotion-reference .tab.active {
    background: transparent;
    color: #e3291b;
    border-bottom: 2rpx solid #e3291b;
  }
  .promotion-reference .recruitment {
    color: #104f46;
    background: linear-gradient(148deg, #effcf8, #b2e9e0 80%, #8cdcd1);
    border-radius: 24rpx;
    padding: 22rpx 30rpx 30rpx;
  }
  .promotion-reference .recruitment.captain {
    background: linear-gradient(145deg, #fff9e9, #ffedc7);
    color: #69451c;
  }
  .promotion-reference .recruitment .caption {
    color: inherit;
    line-height: 1.6;
  }
  .recruitment .spread {
    min-height: 298rpx;
    gap: 26rpx;
    flex-direction: row-reverse;
    align-items: center;
  }
  .recruitment.captain .spread {
    flex-direction: row;
  }
  .recruitment .recruitment-art {
    width: 37%;
    height: 292rpx;
    flex-shrink: 0;
  }
  .recruitment .button.light {
    background: #087563;
    color: #fff;
  }
  .recruitment .button.outline {
    background: #ffffffdb;
    color: #075d52;
  }
  .benefits-ticket {
    margin-inline: 28rpx;
    background: #62b8af;
    color: #fff;
    border: 0;
    border-radius: 0;
  }
  .benefits-ticket .meta {
    color: #f1fffb;
  }
  .benefits-ticket .row {
    border-bottom: 1rpx dashed #def8ef;
  }
  .platform-support {
    border: 0;
    text-align: center;
    color: #714a10;
  }
  .support-grid {
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    gap: 16rpx;
    margin-top: 20rpx;
  }
  .support-grid .item-title {
    color: #51a394;
  }
  .member-promo {
    display: flex;
    align-items: center;
    border: 0;
    border-radius: 22rpx;
    padding: 20rpx 22rpx 20rpx 34rpx;
    background: linear-gradient(128deg, #e5fbf5, #97ded6);
    color: #164d43;
  }
  .member-art {
    width: 38%;
    height: 248rpx;
  }
  .member-promo .meta {
    color: #174f46;
  }
  .member-promo .button {
    margin-top: 14rpx;
  }
  .application-art {
    overflow: hidden;
    background: #fc7758;
    color: #fff;
    border-radius: 16rpx;
  }
  .application-art text {
    padding: 14rpx 18rpx 0;
    font-size: 43rpx;
  }
  .application-art image {
    width: 100%;
    display: block;
  }
  .form-caption {
    display: block;
    margin: 20rpx auto 12rpx;
    text-align: center;
  }
  .invite-empty-art {
    width: 206rpx;
    height: 201rpx;
  }
</style>
