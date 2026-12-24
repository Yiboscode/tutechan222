<script>
  import { receivePromotion } from './pages/promotion-entry.js';

  export default {
    name: 'LiyunApp',
    onLaunch(options) {
      receivePromotion(options?.query);
    },
    onShow(options) {
      receivePromotion(options?.query);
    },
  };
</script>

<style lang="scss">
  @import '@/sheep/scss/index.scss';
  @import '@/pages/liyun-shop/shop.scss';

  page {
    background: #f1f8f5;
  }
  // #ifdef H5
  uni-app:has(.account-mask) uni-tabbar { visibility: hidden !important; pointer-events: none !important; }
  .ly-catalog .ly-float {
    bottom: calc(70px + env(safe-area-inset-bottom)) !important;
  }
  uni-tabbar .uni-tabbar-border {
    position: absolute;
  }
  uni-tabbar .uni-tabbar__item:nth-last-child(3) .uni-tabbar__icon {
    width: 54px !important;
    height: 54px !important;
    flex-shrink: 0;
    margin-top: -22px;
    overflow: hidden;
    border-radius: 50%;
    box-shadow: 0 0 0 3px white;
  }
  body::after {
    animation-name: none !important;
  }
  // #endif
</style>
