<template>
  <s-layout navbar="none" :on-share-app-message="pageShare">
    <view class="reference-nav">
      <button class="reference-back" aria-label="返回" @tap="goBack"
        ><uni-icons type="left" size="20" color="#151515"
      /></button>
      <text>{{ selected ? '商品详情' : tab === 3 ? '我的水票' : '水票水卡' }}</text>
    </view>
    <view class="water-page" :class="{ 'offer-open': !!selected }">
      <template v-if="!selected">
        <template v-if="tab < 3">
          <view v-if="tab === 0" class="reference-list-lead">
            <view class="reference-broadcast"
              ><uni-icons type="sound-filled" size="14" color="#5d9b91" /><text
                >把商城加入我的小程序，方便再次购买和查询水票</text
              ></view
            >
            <button class="reference-hero-wrap" aria-label="水票水卡套餐，查看会员权益" @tap="openMember">
              <image class="reference-hero" src="/static/liyun/figma/member-wave.jpg" mode="scaleToFill" />
              <text class="reference-hero-title">水票水卡套餐</text>
            </button>
          </view>
          <view id="reference-entry-tabs" class="water-segment reference-tabs">
            <su-tabs
              :list="tabs"
              :current="tab"
              :scrollable="false"
              line-color="#ee321d"
              line-width="30rpx"
              :item-style="{ height: '86rpx' }"
              :active-style="{ color: '#e7331d', fontWeight: '700', fontSize: '27rpx' }"
              :inactive-style="{ color: '#606266', fontSize: '27rpx' }"
              @change="switchTab"
            />
          </view>
          <view class="reference-list-body">
            <template v-if="tab === 0">
              <image
                class="reference-banner card-intro"
                src="/static/liyun/figma/water-card.jpg"
                mode="scaleToFill"
                aria-label="电子水卡"
              />
              <WaterAnnualPlans
                :action="connected ? '去门店选购水票' : '查看体验套餐'"
                @browse="browseOffers"
              />
              <view v-if="!connected" class="reference-demo">
                <view id="reference-local-cards" class="local-cards-anchor" />
                <text class="water-subtitle">电子水卡 · 本地体验</text>
                <text class="water-muted water-paragraph">以上为年卡方案展示。下方套餐仅供模拟购买与核销，不会扣款。</text>
              </view>
              <button
                v-for="offer in offers"
                :key="offer.id"
                class="reference-image-btn"
                @tap="openOffer(offer)"
              >
                <WaterReferencePack :offer="offer" />
              </button>
            </template>
            <view v-else-if="connected" class="reference-demo">
              <text class="water-subtitle">{{ tab === 1 ? '电子水票' : '团单套餐筹备中' }}</text>
              <text class="water-muted water-paragraph">{{
                tab === 1
                  ? '选择服务门店后，可查询水票价格和库存，查看已购水票或出示核销码。'
                  : '团单暂未开放购买，可查看门店当前提供的电子水票。'
              }}</text>
              <button class="water-button wide" @tap="browseOffers">去门店选购水票</button>
            </view>
            <template v-else-if="tab === 1">
              <image
                class="reference-banner"
                :src="waterReferenceImage('ticket')"
                mode="widthFix"
                aria-label="电子水票活动海报"
              />
              <text class="reference-pending">活动筹备中，敬请期待</text>
              <view class="reference-demo">
                <text class="water-subtitle">电子水票 · 本地体验</text>
                <text class="water-muted water-paragraph"
                  >可模拟购买并使用门店核销，进入「我的水票」查看余额。</text
                >
                <button
                  v-for="offer in offers"
                  :key="offer.id"
                  class="reference-ticket-row"
                  @tap="openOffer(offer)"
                >
                  <text>{{ offer.name }}</text
                  ><text>¥{{ waterMoney(offer.priceCents) }} ›</text>
                </button>
              </view>
            </template>
            <template v-else>
              <button
                v-for="offer in offers"
                :key="offer.id"
                class="reference-image-btn"
                @tap="openOffer(offer)"
              >
                <image
                  class="reference-banner"
                  :src="waterReferenceImage('group')"
                  mode="widthFix"
                  aria-label="查看团单套餐预告"
                />
              </button>
              <text class="reference-pending group-pending">活动筹备中，敬请期待</text>
            </template>

            <button class="reference-image-btn reference-member" @tap="openMember">
              <image
                class="reference-banner"
                :src="waterReferenceImage('member')"
                mode="widthFix"
                aria-label="查看会员权益"
              />
              <text class="reference-member-action">查看会员权益 ›</text>
            </button>
            <view v-if="tab !== 2" class="water-panel water-row">
              <view class="water-stack"
                ><text class="water-subtitle">需要单次配送？</text
                ><text class="water-muted">社区订水支持按桶订购</text></view
              >
              <text class="water-link" @tap="openCommunity">社区订水 ›</text>
            </view>
          </view>
          <view class="reference-floating">
            <button class="reference-icon-button" aria-label="商城客服" @tap="openSupport"
              ><uni-icons type="headphones" size="21" color="#222"
            /></button>
            <button class="reference-icon-button" aria-label="商城首页" @tap="openHome"
              ><uni-icons type="home" size="21" color="#222"
            /></button>
            <button class="reference-icon-button" aria-label="我的水票" @tap="openWallet"
              ><uni-icons type="wallet" size="21" color="#222"
            /></button>
          </view>
        </template>

        <template v-else>
          <view class="water-panel">
            <view class="water-row">
              <view class="water-stack">
                <text class="water-title">可用水票</text>
                <text class="ticket-balance">{{ available }} <text>桶</text></text>
              </view>
              <button class="water-button" :disabled="!available" @tap="showHolder(false)"
                >出示核销码</button
              >
            </view>
            <text class="water-muted"
              >出码后请交给门店或送水员扫码，可按实际交付桶数分次核销。</text
            >
          </view>
          <view class="water-panel">
            <view class="water-row"
              ><text class="water-subtitle">我的水卡与电子票</text
              ><text class="water-link" @tap="tab = 0">去购买 ›</text></view
            >
            <view v-for="item in tickets" :key="item.id" class="water-rule ticket-item">
              <view class="water-row">
                <view class="water-stack">
                  <text class="offer-small-name">{{ item.title }}</text>
                  <text class="water-muted"
                    >{{ storeName(item.storeId) }} · {{ productFor(item).volume }}</text
                  >
                </view>
                <text class="water-tag" :class="{ done: item.status !== 'active' }">{{
                  ticketLabels[item.status]
                }}</text>
              </view>
              <text class="water-muted water-paragraph"
                >剩余 {{ item.remaining }} / {{ item.quantity }} 桶{{
                  item.expiresAt ? ' · 到期 ' + waterDate(item.expiresAt).slice(0, 10) : ''
                }}</text
              >
              <view class="water-actions" v-if="item.status === 'active' && item.orderId">
                <button class="water-button ghost small" @tap="refund(item)"
                  >申请未使用部分退款</button
                >
              </view>
              <view v-if="item.canReview" class="water-actions">
                <button class="water-button ghost small" @tap="openReview(item)">评价水卡</button>
              </view>
            </view>
            <text v-if="!tickets.length" class="water-empty"
              >暂无水卡或水票，购买并完成模拟付款后可查看</text
            >
          </view>
          <view v-if="pendingOrders.length" class="water-panel">
            <text class="water-subtitle">待付款水票订单</text>
            <view v-for="item in pendingOrders" :key="item.id" class="water-rule ticket-item">
              <view class="water-row"
                ><text>{{ item.title }}</text
                ><text class="water-price">¥{{ waterMoney(item.totalCents) }}</text></view
              >
              <view class="water-actions">
                <button class="water-button small" @tap="pay(item)">模拟付款</button>
                <button class="water-button small ghost" @tap="cancel(item)">取消订单</button>
              </view>
            </view>
          </view>
          <view class="water-panel">
            <text class="water-subtitle">最近核销</text>
            <view
              v-for="item in redemptions"
              :key="item.id"
              class="water-rule ticket-item water-row"
            >
              <view class="water-stack"
                ><text>{{ item.staffName }}</text
                ><text class="water-muted">{{ waterDate(item.createdAt) }}</text></view
              >
              <text class="water-tag">−{{ item.quantity }} 桶</text>
            </view>
            <text v-if="!redemptions.length" class="water-empty">暂无核销记录</text>
          </view>
        </template>
      </template>

      <template v-else>
        <WaterCardGallery
          v-if="offerDetails.gallery.length"
          :key="selected.id"
          :offer="selected"
          :facts="offerDetails"
        />
        <view v-else class="detail-hero" :class="{ 'detail-group': selected.category === 'group' }">
          <view class="detail-coupon">
            <view class="water-stack">
              <text class="offer-brand">澧沄 · 社区饮水</text>
              <text class="offer-name">{{ selected.name }}</text>
              <text class="offer-count">{{ offerDetails.activity }}</text>
            </view>
            <WaterBottle :volume="productFor(selected).volume" />
          </view>
        </view>
        <view id="offer-detail-tabs" class="water-segment reference-tabs detail-tabs">
          <su-tabs
            :list="detailTabs"
            :current="detailTab"
            :scrollable="false"
            line-color="#ed301d"
            line-width="30rpx"
            :active-style="{ color: '#191919', fontWeight: '700' }"
            @change="selectDetail($event.index)"
          />
        </view>
        <template v-if="detailTab === 0">
          <view class="water-panel">
            <view class="water-row">
              <view class="water-stack">
                <text class="water-title">{{ selected.name }}</text>
                <text class="water-muted">{{
                  selected.bonus
                    ? '实购 ' + selected.paid + ' 桶 · 套餐赠 ' + selected.bonus + ' 桶'
                    : selected.category === 'group'
                    ? '开放时间以门店活动为准'
                    : '按桶购买，可分多次核销'
                }}</text>
              </view>
              <text v-if="offerDetails.canCheckout" class="water-price reference-price"
                >¥{{ waterMoney(selected.priceCents) }}</text
              >
            </view>
            <view class="water-actions">
              <!-- #ifdef MP-WEIXIN -->
              <button class="reference-share" open-type="share"
                ><uni-icons type="redo" size="18" color="#282828" /> 分享套餐</button
              >
              <!-- #endif -->
              <!-- #ifndef MP-WEIXIN -->
              <button class="reference-share" @tap="shareOffer"
                ><uni-icons type="redo" size="18" color="#282828" /> 分享套餐</button
              >
              <!-- #endif -->
            </view>
            <view v-if="offerDetails.canCheckout" class="water-row water-rule ticket-item">
              <text>购买数量</text>
              <view class="water-step">
                <text class="water-step-button" @tap="step(-1)">－</text>
                <input
                  v-model.number="quantity"
                  class="water-step-input"
                  type="number"
                  maxlength="3"
                />
                <text class="water-step-button" @tap="step(1)">＋</text>
              </view>
            </view>
            <view v-if="selected.category === 'card'" class="card-facts water-rule">
              <view class="water-row"
                ><text>套餐额度</text><text>{{ offerDetails.total }} 桶／套</text></view
              >
              <view class="water-row"
                ><text>有效期</text><text>付款后 {{ offerDetails.validDays }} 天</text></view
              >
              <view class="water-row"
                ><text>兑换方式</text><text>按实际交付桶数分次核销</text></view
              >
            </view>
          </view>
          <view v-if="offerDetails.canCheckout" class="water-panel">
            <text class="water-subtitle">适用门店</text>
            <text class="water-muted water-paragraph"
              >水卡和水票绑定购买时所选门店，送水员限同城核销。</text
            >
            <WaterScope
              :cities="cities"
              :communities="communities"
              :stores="stores"
              :city="city"
              :community="community"
              :store="store"
              @city="selectCity"
              @community="selectCommunity"
              @store="selectStore"
            />
            <text v-if="store" class="water-muted water-paragraph"
              >可购 {{ availableStock }} {{ selected.category === 'card' ? '套' : '张' }} · 适用
              {{ productFor(selected).volume }} 的桶装水</text
            >
            <text v-else class="water-notice">当前小区暂无可兑水门店。</text>
            <view class="water-actions scope-actions">
              <button class="water-button ghost small" @tap="scopeSheet = 'stores'"
                >查看服务门店</button
              >
              <button class="water-button ghost small" @tap="scopeSheet = 'products'"
                >查看适用商品</button
              >
            </view>
          </view>
          <view v-if="offerDetails.canCheckout" class="water-panel">
            <view class="water-row"
              ><text class="water-subtitle">温馨提示 · 购买须知</text
              ><text class="water-link" @tap="showRules = !showRules">{{
                showRules ? '收起 ⌃' : '展开 ⌄'
              }}</text></view
            >
            <view v-if="showRules">
              <text v-if="selected.category === 'card'" class="water-paragraph water-muted"
                >水卡付款后 {{ offerDetails.validDays }} 天内有效，适用商品以票面规格为准。</text
              >
              <text class="water-paragraph water-muted"
                >到店取水或送水交付时，由服务门店或同城送水员扫码核销。</text
              >
              <text class="water-paragraph water-muted"
                >有效期内的未使用部分可申请模拟退款。审批期间暂停核销，审核通过后将作废退款部分；过期的水卡余额无法使用。</text
              >
              <text class="water-paragraph water-muted"
                >电子水票可分次核销，请按实际交付的桶数确认。</text
              >
            </view>
            <view class="water-actions"
              ><button class="water-button ghost small" @tap="selectDetail(2)"
                >查看使用教程</button
              ></view
            >
          </view>
          <view v-else class="water-panel water-row"
            ><view class="water-stack"
              ><text class="water-subtitle">团单活动预告</text
              ><text class="water-muted">活动筹备中，当前可查看会员权益。</text></view
            ><text class="water-link" @tap="openMember">会员中心 ›</text></view
          >
        </template>
        <view v-else-if="detailTab === 1" class="water-panel">
          <view class="water-row"
            ><text class="water-subtitle">用户评价</text
            ><text v-if="reviews.length" class="water-tag">{{ reviews.length }} 条</text></view
          >
          <view v-for="entry in reviews" :key="entry.id" class="water-rule ticket-item">
            <view class="water-row"
              ><text class="review-score">{{ '★'.repeat(entry.rating) }}</text
              ><text class="water-muted">{{ waterDate(entry.createdAt).slice(0, 10) }}</text></view
            >
            <text class="water-paragraph">{{ entry.content }}</text>
          </view>
          <text v-if="!reviews.length" class="water-empty">暂无本机评价</text>
          <text v-if="selected.category === 'card'" class="water-muted water-paragraph"
            >水卡核销完成后，可以在「我的水票」提交评价。</text
          >
        </view>
        <WaterCardStory
          v-else-if="selected.category === 'card'"
          :offer="selected"
          :facts="offerDetails"
          @wallet="openWallet"
          @source="openSource"
          @member="openMember"
        />
        <template v-else-if="selected.category === 'ticket'">
          <view class="water-panel">
            <text class="water-subtitle">电子水票怎么用</text>
            <text class="water-muted water-paragraph"
              >购买并付款 → 我的水票 → 出示核销码 →
              门店或送水员扫码交付。未核销桶数可分次使用。</text
            >
            <text class="water-muted water-paragraph"
              >请按当前门店的服务时间安排，二维码显示后 10 分钟内有效。</text
            >
          </view>
          <view class="water-panel">
            <text class="water-subtitle">规格与饮水场景</text>
            <view class="water-rule ticket-item" v-for="product in waterProducts" :key="product.id">
              <view class="water-row"
                ><text>{{ product.volume }}</text
                ><text class="water-muted">{{ product.use }}</text></view
              >
            </view>
          </view>
        </template>
        <view v-else class="water-panel"
          ><text class="water-subtitle">团单套餐筹备中</text
          ><text class="water-muted water-paragraph"
            >暂未开放团单下单，会员中心可查看现有权益。</text
          ><button class="water-button ghost small" @tap="openMember">查看会员权益</button></view
        >
        <view class="water-panel water-row merchant-profile" v-if="selected.category !== 'group'">
          <view class="water-stack"
            ><text class="water-subtitle">澧沄臻品商城</text
            ><text class="water-muted">社区饮水与本地商品</text></view
          >
          <text class="water-link" @tap="openHome">商城首页 ›</text>
        </view>
        <view class="detail-footer water-row">
          <view class="detail-shortcuts">
            <button class="reference-dock-action" @tap="openWallet"
              ><uni-icons type="person" color="#272727" size="22" /><text>我的水票</text></button
            >
            <button class="reference-dock-action" @tap="openCart"
              ><uni-icons type="cart" color="#272727" size="22" /><text>购物车</text></button
            >
            <button class="reference-dock-action" @tap="openHome"
              ><uni-icons type="home" color="#272727" size="22" /><text>首页</text></button
            >
          </view>
          <button
            v-if="offerDetails.canCheckout"
            class="water-button buy-button"
            :disabled="!canPurchase"
            @tap="startPurchase"
          >
            立即购买 · ¥{{ waterMoney(selected.priceCents * Number(quantity || 0)) }}
          </button>
          <button v-else class="water-button buy-button" disabled>团单活动尚未开始</button>
        </view>
        <button
          class="reference-icon-button detail-support"
          aria-label="商城客服"
          @tap="openSupport"
          ><uni-icons type="headphones" size="21" color="#222"
        /></button>
      </template>
    </view>

    <su-popup :show="authOpen" round="18" @close="closeAuthorization">
      <view class="water-sheet reference-auth">
        <view class="water-row"
          ><text class="water-title">澧沄臻品商城 登录</text
          ><button class="reference-close" aria-label="关闭购买授权" @tap="closeAuthorization"
            >×</button
          ></view
        >
        <text class="water-muted water-paragraph"
          >使用本机模拟账户。订单、账户状态与核销记录只保存在当前设备。</text
        >
        <button
          class="water-button wide reference-login"
          :disabled="!privacyAccepted"
          @tap="authorizePurchase"
          >授权登录</button
        >
        <view class="consent-row">
          <checkbox-group @change="privacyAccepted = $event.detail.value.includes('accepted')">
            <label class="consent-choice"
              ><checkbox value="accepted" :checked="privacyAccepted" color="#087d70" /><text
                >我已阅读并同意</text
              ></label
            >
          </checkbox-group>
          <text class="water-link" @tap="privacyExpanded = !privacyExpanded"
            >《本机模拟隐私说明》</text
          >
        </view>
        <scroll-view v-if="privacyExpanded" scroll-y class="privacy-notice">
          <text
            v-for="line in waterCardPrivacyNotice"
            :key="line"
            class="water-muted water-paragraph"
            >{{ line }}</text
          >
        </scroll-view>
        <button class="water-button ghost wide reference-cancel" @tap="closeAuthorization"
          >暂不授权</button
        >
      </view>
    </su-popup>
    <su-popup :show="!!reviewTicket" round="18" @close="reviewTicket = null">
      <view v-if="reviewTicket" class="water-sheet">
        <text class="water-title">评价水卡</text>
        <text class="water-muted water-paragraph">{{ reviewTicket.title }} · 评价保存在本机</text>
        <view class="review-options">
          <button
            v-for="score in 5"
            :key="score"
            class="review-star"
            :class="{ picked: score <= reviewRating }"
            :aria-label="score + '星'"
            @tap="reviewRating = score"
            >★</button
          >
        </view>
        <textarea
          v-model.trim="reviewText"
          class="water-input long"
          maxlength="200"
          placeholder="写下实际使用体验"
        />
        <button class="water-button wide cancel-auth" :disabled="!reviewText" @tap="submitReview"
          >保存评价</button
        >
      </view>
    </su-popup>
    <su-popup :show="!!scopeSheet" round="18" @close="scopeSheet = ''">
      <view v-if="scopeSheet && selected" class="water-sheet">
        <view class="water-row"
          ><text class="water-title">{{
            scopeSheet === 'stores' ? '适用服务门店' : '适用商品'
          }}</text
          ><text class="water-link" @tap="scopeSheet = ''">关闭</text></view
        >
        <template v-if="scopeSheet === 'stores'">
          <text class="water-muted water-paragraph"
            >列表为模拟服务点。票券绑定下单门店，未下单前可回到城市和小区选择中切换。</text
          >
          <view
            v-for="outlet in waterStores"
            :key="outlet.id"
            class="water-row water-rule scope-outlet"
            ><text>{{ outlet.name }}</text
            ><text v-if="outlet.id === store?.id" class="water-tag">当前门店</text></view
          >
        </template>
        <template v-else>
          <text class="water-subtitle scope-outlet"
            >{{ productFor(selected).name }} · {{ productFor(selected).volume }}</text
          >
          <text class="water-muted water-paragraph"
            >每桶对应 1 张可核销额度，仅适用所购规格。请与服务门店核对实际可兑换商品。</text
          >
        </template>
      </view>
    </su-popup>
    <su-popup :show="!!holder" round="18" @close="holder = null">
      <view v-if="holder" class="water-sheet water-center">
        <text class="water-title">水票核销码</text>
        <WaterQr :value="holder.code" />
        <text class="water-muted water-paragraph"
          >向服务门店或送水员出示 · {{ waterDate(holder.expiresAt) }} 前有效</text
        >
        <button class="water-button wide ghost" @tap="showHolder(true)">刷新核销码</button>
      </view>
    </su-popup>
  </s-layout>
</template>

<script setup>
  import { computed, nextTick, ref, watch } from 'vue';
  import { onLoad, onShow } from '@dcloudio/uni-app';
  import {
    water,
    waterDate,
    waterMoney,
    waterOffers,
    waterProducts,
    waterStores,
  } from '@/mock/water.js';
  import {
    createWaterCardConsent,
    waterCardPrivacyNotice,
    waterOfferDetails,
    waterReferenceImage,
  } from '@/mock/waterCardContent.js';
  import WaterBottle from './WaterBottle.vue';
  import WaterCardGallery from './WaterCardGallery.vue';
  import WaterCardStory from './WaterCardStory.vue';
  import WaterReferencePack from './WaterReferencePack.vue';
  import WaterAnnualPlans from './WaterAnnualPlans.vue';
  import { liveMall, onlinePage } from '../mall-mode.js';
  import { ticketEntry, ticketTabs } from './ticketEntry.js';
  import WaterQr from '../liyun-shared/WaterQr.vue';
  import WaterScope from './WaterScope.vue';
  import {
    requestKey,
    useWaterArea,
    waterConfirm,
    waterCustomer,
    waterLink,
    waterToast,
  } from './waterUi.js';

  const tabs = [{ name: '电子水卡' }, { name: '电子水票' }, { name: '团单套餐' }];
  const detailTabs = [{ name: '商品' }, { name: '评价' }, { name: '详情' }];
  const ticketLabels = {
    active: '可使用',
    used: '已用完',
    expired: '已到期',
    refund_pending: '退款审核中',
    refunded: '已退款',
  };
  const {
    area,
    cities,
    communities,
    stores,
    city,
    community,
    store,
    selectCity,
    selectCommunity,
    selectStore,
  } = useWaterArea();
  const connected = ref(liveMall());
  const tab = ref(0);
  const detailTab = ref(0);
  const selected = ref(null);
  const quantity = ref(1);
  const showRules = ref(false);
  const tickets = ref([]);
  const redemptions = ref([]);
  const pendingOrders = ref([]);
  const holder = ref(null);
  const authOpen = ref(false);
  const privacyAccepted = ref(false);
  const privacyExpanded = ref(false);
  const scopeSheet = ref('');
  const stockSnapshot = ref({});
  const reviews = ref([]);
  const reviewTicket = ref(null);
  const reviewRating = ref(5);
  const reviewText = ref('');
  let purchasing = false;
  const privacy = createWaterCardConsent({
    getStorageSync: (key) => uni.getStorageSync(key),
    setStorageSync: (key, value) => uni.setStorageSync(key, value),
  });

  const offers = computed(() =>
    connected.value ? [] : waterOffers.filter((offer) => offer.category === ticketTabs[tab.value]),
  );
  const available = computed(() =>
    tickets.value
      .filter((item) => item.status === 'active')
      .reduce((sum, item) => sum + item.remaining, 0),
  );
  const availableStock = computed(() =>
    selected.value ? stockSnapshot.value[selected.value.id] || 0 : 0,
  );
  const canPurchase = computed(() => {
    const count = Number(quantity.value);
    return (
      !connected.value && selected.value && Number.isInteger(count) && count > 0 && count <= availableStock.value
    );
  });
  const offerDetails = computed(() => (selected.value ? waterOfferDetails(selected.value) : null));
  const pageShare = computed(() => ({
    title: selected.value ? '澧沄臻品 · ' + selected.value.name : '澧沄臻品 · 水票水卡',
    forward: { path: offerDetails.value?.sharePath || '/pages/liyun-water/tickets' },
  }));

  onLoad((query) => {
    const entry = ticketEntry(query, connected.value);
    if (entry.url) return uni.navigateTo({ url: entry.url });
    tab.value = entry.tab;
    if (entry.offer) openOffer(entry.offer);
  });
  onShow(() => {
    connected.value = liveMall();
    if (connected.value) {
      selected.value = null;
      holder.value = null;
      reviewTicket.value = null;
      scopeSheet.value = '';
      closeAuthorization();
      if (tab.value === 3) tab.value = 0;
      return;
    }
    area.value = water.selection();
    refresh();
  });
  watch(() => area.value.storeId, refreshStock);

  function refresh() {
    const customer = waterCustomer();
    tickets.value = water.customerTickets(customer);
    redemptions.value = water.customerRedemptions(customer).slice(0, 10);
    pendingOrders.value = water
      .customerOrders(customer)
      .filter((item) => item.kind === 'ticket' && item.status === 'pending_payment');
    refreshStock();
  }
  function refreshStock() {
    stockSnapshot.value = store.value
      ? Object.fromEntries(
          waterOffers.map((item) => [item.id, water.offerStock(store.value.id, item.id)]),
        )
      : {};
  }
  function productFor(item) {
    return waterProducts.find((entry) => entry.id === item.productId) || waterProducts[0];
  }
  function storeName(id) {
    return waterStores.find((entry) => entry.id === id)?.name || '';
  }
  function switchTab(event) {
    tab.value = event.index;
    uni.pageScrollTo({ scrollTop: 0, duration: 0 });
  }
  function openCommunity() {
    if (liveMall()) return uni.navigateTo({ url: onlinePage('water') });
    waterLink('community');
  }
  function browseOffers() {
    if (liveMall()) return uni.navigateTo({ url: onlinePage('ticket') });
    uni.pageScrollTo({ selector: '#reference-local-cards', duration: 220 });
  }
  function openOffer(offer) {
    selected.value = offer;
    detailTab.value = 0;
    showRules.value = false;
    reviews.value = water.cardReviews(offer.id);
    quantity.value = 1;
    uni.pageScrollTo({ scrollTop: 0, duration: 0 });
  }
  function closeOffer() {
    selected.value = null;
    uni.pageScrollTo({ scrollTop: 0, duration: 0 });
  }
  function selectDetail(index) {
    detailTab.value = index;
    nextTick(() => uni.pageScrollTo({ selector: '#offer-detail-tabs', duration: 180 }));
  }
  function openWallet() {
    if (liveMall()) return uni.navigateTo({ url: onlinePage('ticket') });
    tab.value = 3;
    closeOffer();
  }
  function step(delta) {
    quantity.value = Math.max(
      1,
      Math.min(availableStock.value, Number(quantity.value || 1) + delta),
    );
  }
  function shareOffer() {
    let data = offerDetails.value.sharePath;
    // #ifdef H5
    const link = new URL(window.location.href);
    link.search = '';
    if (link.hash.startsWith('#/')) link.hash = data;
    else
      return uni.setClipboardData({
        data: new URL(data, link.origin).href,
        success: () => waterToast('套餐链接已复制'),
      });
    data = link.href;
    // #endif
    uni.setClipboardData({ data, success: () => waterToast('套餐链接已复制') });
  }
  function openMember() {
    uni.switchTab({ url: '/pages/liyun-account/membership' });
  }
  function openCart() {
    uni.navigateTo({ url: '/pages/liyun-shop/flow/cart' });
  }
  function openHome() {
    uni.switchTab({ url: '/pages/liyun-shop/home' });
  }
  function openSupport() {
    uni.navigateTo({ url: '/pages/liyun-services/support' });
  }
  function goBack() {
    if (selected.value) closeOffer();
    else if (tab.value === 3) tab.value = 0;
    else if (getCurrentPages().length > 1) uni.navigateBack();
    else openHome();
  }
  function openSource() {
    uni.navigateTo({ url: '/pages/liyun-shop/source' });
  }

  function startPurchase() {
    if (purchasing || !canPurchase.value) return;
    if (!privacy.accepted(waterCustomer())) {
      privacyAccepted.value = false;
      privacyExpanded.value = false;
      authOpen.value = true;
      return;
    }
    buy();
  }
  function authorizePurchase() {
    try {
      privacy.accept(waterCustomer(), privacyAccepted.value);
      closeAuthorization();
      buy();
    } catch (error) {
      waterToast(error.message);
    }
  }
  function closeAuthorization() {
    authOpen.value = false;
    privacyAccepted.value = false;
    privacyExpanded.value = false;
  }
  function openReview(item) {
    reviewTicket.value = item;
    reviewRating.value = 5;
    reviewText.value = '';
  }
  function submitReview() {
    try {
      water.reviewCard({
        customer: waterCustomer(),
        ticketId: reviewTicket.value.id,
        rating: reviewRating.value,
        content: reviewText.value,
      });
      reviewTicket.value = null;
      refresh();
      waterToast('评价已保存在本机');
    } catch (error) {
      waterToast(error.message);
    }
  }
  async function buy() {
    if (purchasing || !canPurchase.value) return;
    purchasing = true;
    try {
      const outlet = store.value.name;
      const offer = selected.value;
      if (
        !(await waterConfirm(
          '确认购买',
          offer.name + ' × ' + quantity.value + '，服务门店为' + outlet + '。',
        ))
      )
        return;
      const order = water.placeOrder({
        customer: waterCustomer(),
        storeId: area.value.storeId,
        offerId: offer.id,
        quantity: quantity.value,
        requestId: requestKey(),
      });
      tab.value = 3;
      closeOffer();
      refresh();
      await pay(order);
    } catch (error) {
      waterToast(error.message);
    } finally {
      purchasing = false;
    }
  }
  async function pay(order) {
    if (
      !(await waterConfirm(
        '模拟付款',
        '确认模拟支付 ¥' + waterMoney(order.totalCents) + '，本次操作不会扣款。',
      ))
    )
      return;
    try {
      water.transition(order.id, 'pay', waterCustomer());
      refresh();
      uni.showToast({ title: '水票已到账', icon: 'success' });
    } catch (error) {
      waterToast(error.message);
    }
  }
  async function cancel(order) {
    if (!(await waterConfirm('取消订单', '该笔未付款订单将取消。'))) return;
    try {
      water.transition(order.id, 'cancel', waterCustomer());
      refresh();
    } catch (error) {
      waterToast(error.message);
    }
  }
  async function refund(ticket) {
    if (!(await waterConfirm('申请退款', '提交后剩余水票暂停核销，可在工作人员工作台模拟审批。')))
      return;
    try {
      water.requestRefund(waterCustomer(), ticket.orderId);
      refresh();
      uni.showToast({ title: '已提交退款申请', icon: 'success' });
    } catch (error) {
      waterToast(error.message);
    }
  }
  function showHolder(renew) {
    try {
      holder.value = water.holderCode(waterCustomer(), renew);
    } catch (error) {
      holder.value = null;
      waterToast(error.message);
    }
  }
</script>

<style scoped lang="scss">
  @import './water.scss';
  .offer-brand,
  .offer-name,
  .offer-count {
    display: block;
    line-height: 1.35;
  }
  .offer-brand {
    color: #166457;
    font-size: 22rpx;
    font-weight: 700;
  }
  .offer-name {
    color: #124a43;
    font-size: 35rpx;
    font-weight: 750;
    margin: 6rpx 0;
  }
  .offer-count {
    color: #42655a;
    font-size: 23rpx;
  }
  .offer-small-name {
    font-weight: 700;
  }
  .ticket-balance {
    color: #086c61;
    font-size: 68rpx;
    line-height: 1.1;
    font-weight: 760;
  }
  .ticket-balance text {
    font-size: 24rpx;
    font-weight: 600;
  }
  .ticket-item {
    margin-top: 14rpx;
  }
  .detail-hero {
    min-height: 300rpx;
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 20rpx;
    border-radius: 22rpx;
    background: repeating-radial-gradient(ellipse at top right, #edca7177 0 1px, #f1d889 2px 9px);
  }
  .detail-group {
    background: #f7e2a2;
  }
  .detail-coupon {
    width: 85%;
    padding: 20rpx;
    position: relative;
    overflow: hidden;
    border: 1px solid #c4e3d6;
    box-shadow: 6rpx 9rpx 12rpx #674a2a40;
    border-radius: 16rpx;
    background: linear-gradient(152deg, #fbfff7, #9ed9c6);
    display: flex;
    align-items: center;
    justify-content: space-between;
  }
  .detail-coupon :deep(.bottle) {
    transform: scale(0.65) rotate(8deg);
    flex: none;
    margin: 0 -15rpx;
  }
  .detail-coupon .water-stack {
    position: relative;
    z-index: 1;
  }
  .detail-footer {
    position: fixed;
    bottom: 0;
    left: 0;
    right: 0;
    background: #fff;
    padding: 14rpx 24rpx calc(13rpx + env(safe-area-inset-bottom));
    border-top: 1px solid #d9e8de;
    box-shadow: 0 -5rpx 18rpx #1d594014;
    z-index: 5;
  }
  .water-page.offer-open {
    padding-bottom: calc(155rpx + env(safe-area-inset-bottom));
  }
  .detail-shortcuts {
    display: flex;
    align-items: center;
    justify-content: center;
    flex-wrap: wrap;
    flex: none;
    gap: 12rpx;
  }
  .detail-shortcuts .water-link {
    font-size: 21rpx;
  }
  .card-facts {
    display: flex;
    flex-direction: column;
    gap: 8rpx;
    margin-top: 13rpx;
  }
  .card-facts text {
    font-size: 24rpx;
    color: #3c5c52;
  }
  .card-facts view text:last-child {
    font-weight: 650;
  }
  .scope-outlet {
    margin-top: 12rpx;
  }
  .scope-actions {
    flex-wrap: wrap;
  }
  .consent-row {
    display: flex;
    flex-wrap: wrap;
    gap: 0 7rpx;
    align-items: center;
    margin: 14rpx 0;
  }
  .consent-choice {
    display: flex;
    gap: 7rpx;
    align-items: center;
    line-height: 1.3;
    font-size: 24rpx;
  }
  .consent-choice checkbox {
    transform: scale(0.82);
    transform-origin: center left;
  }
  .privacy-notice {
    max-height: 250rpx;
    padding: 0 13rpx;
    box-sizing: border-box;
    margin-bottom: 16rpx;
    background: #eef7f1;
    border-radius: 15rpx;
  }
  .review-score {
    color: #9b6215;
    letter-spacing: 3rpx;
  }
  .review-options {
    display: flex;
    gap: 9rpx;
    margin: 15rpx 0;
  }
  .review-star {
    margin: 0;
    min-width: 62rpx;
    height: 62rpx;
    padding: 0;
    border-radius: 12rpx;
    background: #edf3ef;
    color: #6d7a73;
    line-height: 62rpx;
    font-size: 26rpx;
  }
  .review-star.picked {
    background: #f9edcc;
    color: #925a0d;
  }
  .review-star::after {
    border: 0;
  }
  .buy-button {
    flex: 1;
    min-width: 0;
  }
  .cancel-auth {
    margin-top: 15rpx;
  }

  .reference-nav {
    position: sticky;
    top: 0;
    z-index: 8;
    display: flex;
    gap: 10rpx;
    align-items: center;
    justify-content: center;
    box-sizing: border-box;
    min-height: calc(88rpx + var(--status-bar-height, 0px));
    padding-top: var(--status-bar-height, 0px);
    background: #fff;
    color: #141414;
    font-size: 34rpx;
    font-weight: 740;
  }
  .reference-back {
    position: absolute;
    bottom: 7rpx;
    left: 10rpx;
    display: grid;
    place-items: center;
    width: 70rpx;
    height: 70rpx;
    margin: 0;
    padding: 0;
    background: transparent;
    color: #161616;
  }
  .reference-back::after,
  .reference-hero-wrap::after,
  .reference-image-btn::after,
  .reference-icon-button::after,
  .reference-ticket-row::after,
  .reference-dock-action::after,
  .reference-share::after,
  .reference-close::after {
    border: 0;
  }
  .water-page {
    --ink: #292929;
    --mute: #676767;
    --line: #ededed;
    background: #fff;
    padding: 0 0 calc(40rpx + env(safe-area-inset-bottom));
  }
  .reference-list-lead {
    padding: 0 20rpx;
  }
  .reference-broadcast {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 8rpx;
    min-height: 62rpx;
    color: #60988c;
    font-size: 24rpx;
    text-align: center;
  }
  .reference-banner {
    width: 100%;
    height: auto;
    display: block;
    border-radius: 15rpx;
  }
  .reference-hero-wrap {
    position: relative;
    display: block;
    width: 100%;
    height: 330rpx;
    margin: 42rpx 0 0;
    padding: 0;
    overflow: hidden;
    border-radius: 0;
    background: #a6ddd9;
  }
  .reference-hero {
    display: block;
    width: 100%;
    height: 369rpx;
  }
  .reference-hero-title {
    position: absolute;
    top: 55%;
    left: 4%;
    width: 44%;
    height: 21%;
    display: flex;
    align-items: center;
    justify-content: center;
    border-radius: 12rpx;
    background: linear-gradient(#2c9b8c, #167b71);
    color: #e3fff6;
    font-size: 43rpx;
    font-weight: 600;
    line-height: 1;
    white-space: nowrap;
  }
  .reference-tabs {
    position: sticky;
    top: calc(88rpx + var(--status-bar-height, 0px));
    z-index: 4;
    margin: 0;
    min-height: 86rpx;
    border-radius: 0;
    border-bottom: 1px solid #f1f1f1;
  }
  .reference-list-lead + .reference-tabs {
    margin-top: 21rpx;
  }
  .reference-list-body {
    padding: 20rpx 28rpx 40rpx;
  }
  .card-intro {
    height: 308rpx;
    border-radius: 0;
  }
  .reference-image-btn {
    width: 100%;
    display: block;
    padding: 0;
    margin: 0;
    background: transparent;
    text-align: left;
    border-radius: 15rpx;
    box-sizing: border-box;
  }
  .reference-list-body > .reference-image-btn {
    margin-top: 31rpx;
  }
  .reference-list-body > .reference-image-btn:first-child {
    margin-top: 0;
  }
  .reference-pending {
    display: block;
    margin: 32rpx 38rpx 0;
    color: #228a78;
    font-size: 24rpx;
    font-weight: 690;
  }
  .group-pending {
    color: #977220;
  }
  .reference-demo {
    position: relative;
    margin-top: 34rpx;
    padding: 20rpx;
    background: #f3f8f5;
    border-radius: 14rpx;
  }
  /* H5 ignores pageScrollTo.offsetTop. Leave room for both sticky bars. */
  .local-cards-anchor {
    position: absolute;
    top: calc(-184rpx - var(--status-bar-height, 0px));
    width: 1px;
    height: 1px;
    pointer-events: none;
  }
  .reference-demo .water-button {
    margin-top: 20rpx;
  }
  .reference-ticket-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    width: 100%;
    margin: 0;
    padding: 14rpx;
    background: #fff;
    border-top: 1px solid #e7eee9;
    border-radius: 0;
    color: #274139;
    font-size: 25rpx;
  }
  .reference-member-action {
    display: block;
    margin-top: -1rpx;
    padding: 8rpx 20rpx;
    color: #fff;
    background: #0d998e;
    font-size: 25rpx;
    line-height: 1.4;
    text-align: center;
    border-radius: 0 0 13rpx 13rpx;
  }
  .reference-floating {
    position: fixed;
    right: 24rpx;
    bottom: 120rpx;
    display: flex;
    flex-direction: column;
    gap: 17rpx;
    z-index: 6;
  }
  .reference-icon-button {
    display: grid;
    place-items: center;
    width: 88rpx;
    height: 88rpx;
    min-height: 0;
    margin: 0;
    padding: 0;
    border-radius: 999rpx;
    background: #fff;
    box-shadow: 0 4rpx 15rpx #00000017;
  }
  .detail-support {
    position: fixed;
    right: 24rpx;
    bottom: calc(133rpx + env(safe-area-inset-bottom));
    z-index: 6;
  }
  .reference-price {
    color: #df321e;
    font-size: 47rpx;
  }
  .reference-share {
    display: flex;
    align-items: center;
    gap: 7rpx;
    margin: 0 0 0 auto;
    padding: 4rpx 9rpx;
    background: #fff;
    color: #272727;
    font-size: 23rpx;
    line-height: 1.35;
  }
  .water-page.offer-open {
    background: #f7f7f7;
  }
  .water-page.offer-open .water-panel {
    margin: 11rpx 0;
    border-radius: 0;
  }
  .water-page.offer-open .water-panel .water-subtitle {
    color: #1c1c1c;
  }
  .detail-footer {
    padding: 8rpx 21rpx calc(9rpx + env(safe-area-inset-bottom));
  }
  .detail-shortcuts {
    gap: 9rpx;
  }
  .reference-dock-action {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    width: 83rpx;
    min-height: 78rpx;
    padding: 0;
    margin: 0;
    background: #fff;
    color: #222;
    font-size: 20rpx;
    line-height: 1.35;
  }
  .buy-button {
    min-height: 78rpx;
    color: #fff;
    background: #f3311d;
  }
  .buy-button[disabled] {
    background: #eeeeee;
    color: #646464;
  }
  .reference-auth {
    padding: 26rpx 25rpx 19rpx;
  }
  .reference-auth .water-title {
    color: #191919;
    font-size: 32rpx;
  }
  .reference-close {
    padding: 0 10rpx;
    margin: 0;
    background: transparent;
    color: #616161;
    font-size: 39rpx;
    line-height: 1.15;
  }
  .reference-login {
    margin-top: 21rpx;
    padding: 14rpx 20rpx;
    border-radius: 6rpx;
    color: #fff;
    background: #10bf5d;
    min-height: 79rpx;
  }
  .reference-login[disabled] {
    color: #fff;
    background: #78c694;
    opacity: 0.86;
  }
  .reference-auth .consent-row .water-link {
    color: #275cac;
    font-size: 23rpx;
  }
  .reference-cancel {
    min-height: 54rpx;
    background: #f5f5f5;
    color: #666;
    border: 0;
  }
</style>
