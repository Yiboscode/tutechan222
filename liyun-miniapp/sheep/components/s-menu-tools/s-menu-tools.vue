<!-- 全局 - 快捷入口 -->
<template>
  <su-popup :show="show" type="top" round="20" backgroundColor="#F0F0F0" @close="closeMenuTools">
    <su-status-bar />
    <view class="tools-wrap ss-m-x-30 ss-m-b-16">
      <view class="title ss-m-b-34 ss-p-t-20">快捷菜单</view>
      <view class="container-list ss-flex ss-flex-wrap">
        <view class="list-item ss-m-b-24" v-for="item in list" :key="item.title">
          <view class="ss-flex-col ss-col-center">
            <button
              class="ss-reset-button list-image ss-flex ss-row-center ss-col-center"
              @tap="onClick(item)"
            >
              <image v-if="show" :src="item.icon" class="list-icon" />
            </button>
            <view class="list-title ss-m-t-20">{{ item.title }}</view>
          </view>
        </view>
      </view>
    </view>
  </su-popup>
</template>

<script setup>
  import { reactive, computed } from 'vue';
  import sheep from '@/sheep';
  import { showMenuTools, closeMenuTools } from '@/sheep/hooks/useModal';

  const show = computed(() => sheep.$store('modal').menu);

  function onClick(item) {
    closeMenuTools();
    if (item.url) sheep.$router.go(item.url);
  }

  const list = [
  {
    "url": "/pages/liyun-shop/home",
    "icon": "/static/liyun/tabs/tab-home.png",
    "title": "首页"
  },
  {
    "url": "/pages/liyun-shop/flow/search",
    "icon": "/static/liyun/tabs/i-shop.png",
    "title": "搜索"
  },
  {
    "url": "/pages/liyun-account/profile",
    "icon": "/static/liyun/tabs/tab-me.png",
    "title": "个人中心"
  },
  {
    "url": "/pages/liyun-shop/flow/cart",
    "icon": "/static/liyun/tabs/tab-cart.png",
    "title": "购物车"
  },
  {
    "url": "/pages/liyun-water/community",
    "icon": "/static/liyun/tabs/tab-water.png",
    "title": "社区订水"
  },
  {
    "url": "/pages/liyun-water/tickets",
    "icon": "/static/liyun/tabs/tab-water.png",
    "title": "我的水票"
  },
  {
    "url": "/pages/liyun-shop/flow/orders",
    "icon": "/static/liyun/tabs/tab-cart.png",
    "title": "订单"
  }
];
</script>

<style lang="scss" scoped>
  .tools-wrap {
    // background: #F0F0F0;
    // box-shadow: 0px 0px 28rpx 7rpx rgba(0, 0, 0, 0.13);
    // opacity: 0.98;
    // border-radius: 0 0 20rpx 20rpx;

    .title {
      font-size: 36rpx;
      font-weight: bold;
      color: #333333;
    }

    .list-item {
      width: calc(25vw - 20rpx);

      .list-image {
        width: 104rpx;
        height: 104rpx;
        border-radius: 52rpx;
        background: var(--ui-BG);

        .list-icon {
          width: 54rpx;
          height: 54rpx;
        }
      }

      .list-title {
        font-size: 26rpx;
        font-weight: 500;
        color: #333333;
      }
    }
  }

  .uni-popup {
    top: 0 !important;
  }

  :deep(.button-hover) {
    background: #fafafa !important;
  }
</style>
