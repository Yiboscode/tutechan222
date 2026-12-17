<template>
  <s-layout title="收货地址">
    <view class="account-screen addresses-reference">
      <input
        v-model="search"
        class="input search"
        type="text"
        placeholder="搜索收货人、手机号或地址"
      />
      <view v-if="!addresses.length" class="panel empty">
        <view class="empty-icon"><uni-icons type="location" color="#23706b" size="32" /></view>
        <text class="item-title">{{ search ? '未找到匹配的地址' : '暂无收货地址' }}</text>
        <text class="meta">{{
          search ? '可换一个关键词搜索' : '添加地址后，结算时可直接选择'
        }}</text>
      </view>
      <view v-for="address in addresses" :key="address.id" class="panel address-card">
        <view v-if="selecting" class="address-body" @tap="choose(address)">
          <text class="item-title"
            >{{ address.name }} <text class="muted">{{ address.phone }}</text></text
          >
          <text class="address-detail">{{ displayAddress(address) }}</text>
        </view>
        <view v-else class="address-body">
          <text class="item-title"
            >{{ address.name }} <text class="muted">{{ address.phone }}</text></text
          >
          <text class="address-detail">{{ displayAddress(address) }}</text>
        </view>
        <view class="spread address-actions">
          <text v-if="address.isDefault" class="tag">默认地址</text>
          <text v-else class="text-action" @tap="makeDefault(address)">设为默认</text>
          <view class="actions end-actions">
            <text v-if="selecting" class="text-action" @tap="choose(address)">选择</text>
            <text class="text-action" @tap="edit(address)">编辑</text>
            <text class="text-action danger" @tap="remove(address)">删除</text>
          </view>
        </view>
      </view>

      <view class="actions address-footer">
        <!-- #ifdef MP-WEIXIN -->
        <button class="button quiet fill" @tap="importWechat">微信地址导入</button>
        <!-- #endif -->
        <button class="button fill" @tap="edit()">新增收货地址</button>
      </view>

      <AccountSheet
        :open="editing"
        :title="draft.id ? '编辑收货地址' : '新增收货地址'"
        @close="editing = false"
      >
        <view class="field"
          ><text class="field-label">收货人</text
          ><input v-model="draft.name" class="input" maxlength="30" placeholder="请输入姓名"
        /></view>
        <view class="field"
          ><text class="field-label">联系电话</text
          ><input
            v-model="draft.phone"
            class="input"
            type="number"
            maxlength="11"
            placeholder="请输入手机号"
        /></view>
        <view class="field">
          <view class="spread">
            <text class="field-label">所在地区</text>
            <!-- #ifdef MP-WEIXIN -->
            <picker mode="region" @change="pickRegion"
              ><text class="text-action">选择地区</text></picker
            >
            <!-- #endif -->
          </view>
          <view class="region-inputs">
            <input
              v-model="draft.province"
              class="input"
              maxlength="24"
              placeholder="省 / 直辖市"
            />
            <input v-model="draft.city" class="input" maxlength="24" placeholder="市" />
            <input v-model="draft.district" class="input" maxlength="24" placeholder="区 / 县" />
          </view>
        </view>
        <view class="field"
          ><text class="field-label">详细地址</text
          ><textarea
            v-model="draft.detail"
            class="textarea"
            maxlength="120"
            placeholder="街道、小区及道路编号"
          />
        </view>
        <view class="region-inputs extra-address">
          <view class="field"
            ><text class="field-label">门牌号</text
            ><input
              v-model="draft.door"
              class="input"
              maxlength="30"
              placeholder="楼栋或房号（选填）"
          /></view>
          <view class="field"
            ><text class="field-label">邮政编码</text
            ><input
              v-model="draft.postalCode"
              class="input"
              type="number"
              maxlength="6"
              placeholder="6 位数字（选填）"
          /></view>
        </view>
        <view class="row" @tap="showPaste = !showPaste">
          <text class="row-label">粘贴并识别地址</text>
          <text class="text-action">{{ showPaste ? '收起' : '展开' }}</text>
        </view>
        <view v-if="showPaste" class="detail-group address-paste">
          <textarea
            v-model="addressText"
            class="textarea"
            maxlength="180"
            placeholder="请按姓名、手机号、详细地址的顺序粘贴"
          />
          <button class="button quiet full" @tap="fillFromText">识别并填入</button>
        </view>
        <view class="row"
          ><text class="row-label">设为默认地址</text
          ><switch
            :checked="draft.isDefault"
            color="#23706b"
            @change="draft.isDefault = $event.detail.value"
        /></view>
        <button class="button full save-address" @tap="save">{{
          selecting ? '保存并使用' : '保存地址'
        }}</button>
      </AccountSheet>
    </view>
  </s-layout>
</template>

<script setup>
  import { computed, reactive, ref } from 'vue';
  import { onLoad } from '@dcloudio/uni-app';
  import { displayAddress, parseAddress } from '../../../mock/account.js';
  import AccountSheet from '../AccountSheet.vue';
  import { confirm, useAccount } from '../useAccount.js';

  const { account, store, act } = useAccount();
  const search = ref('');
  const editing = ref(false);
  const selecting = ref(false);
  const showPaste = ref(false);
  const addressText = ref('');
  const emptyAddress = {
    id: '',
    name: '',
    phone: '',
    province: '',
    city: '',
    district: '',
    detail: '',
    door: '',
    postalCode: '',
    isDefault: false,
  };
  const draft = reactive({ ...emptyAddress });
  const addresses = computed(() => {
    const query = search.value.trim();
    return account.value.addresses
      .filter(
        (address) =>
          !query ||
          [address.name, address.phone, displayAddress(address)].some((field) =>
            field.includes(query),
          ),
      )
      .sort((a, b) => Number(b.isDefault) - Number(a.isDefault));
  });

  onLoad((options) => {
    selecting.value = options?.select === '1';
  });
  function edit(address = {}) {
    Object.assign(draft, emptyAddress, address);
    showPaste.value = false;
    addressText.value = '';
    editing.value = true;
  }
  function fillFromText() {
    const address = act(() => parseAddress(addressText.value));
    if (address) {
      Object.assign(
        draft,
        { province: '', city: '', district: '', door: '', postalCode: '' },
        address,
      );
      showPaste.value = false;
      uni.showToast({ title: '已填入，请核对后保存', icon: 'none' });
    }
  }
  function choose(address) {
    if (act(() => store.selectAddress(address.id))) uni.navigateBack();
  }
  function save() {
    const address = act(() => store.saveAddress(draft), selecting.value ? '' : '地址已保存');
    if (!address) return;
    editing.value = false;
    if (selecting.value) choose(address);
  }
  function makeDefault(address) {
    act(() => store.saveAddress({ ...address, isDefault: true }), '已设为默认');
  }
  async function remove(address) {
    if (await confirm('删除地址', '确定删除此收货地址？'))
      act(() => store.removeAddress(address.id), '已删除');
  }
  function pickRegion({ detail }) {
    [draft.province, draft.city, draft.district] = detail.value;
  }
  function importWechat() {
    uni.chooseAddress({
      success: (result) =>
        edit({
          name: result.userName,
          phone: result.telNumber,
          province: result.provinceName,
          city: result.cityName,
          district: result.countyName,
          detail: result.detailInfo,
          postalCode: result.postalCode || '',
        }),
      fail: () => uni.showToast({ title: '可手工填写收货地址', icon: 'none' }),
    });
  }
</script>

<style scoped lang="scss" src="../account.scss"></style>
<style scoped>
  .search {
    margin-bottom: 20rpx;
    background: #fff;
  }
  .address-detail {
    display: block;
    font-size: 27rpx;
    line-height: 1.5;
    margin-top: 12rpx;
    overflow-wrap: anywhere;
  }
  .address-actions {
    padding-top: 17rpx;
    margin-top: 16rpx;
    border-top: 1rpx solid #e4eeeb;
  }
  .end-actions {
    margin: 0;
    gap: 24rpx;
  }
  .address-paste .button {
    margin-top: 12rpx;
  }
  .region-inputs {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 10rpx;
  }
  .region-inputs .input {
    padding: 13rpx;
    min-width: 0;
  }
  .extra-address {
    grid-template-columns: 1fr 1fr;
  }
  .save-address {
    margin-top: 20rpx;
  }

  .addresses-reference {
    padding: 18rpx 22rpx 142rpx;
    background: #fff;
    --account-green: #ff2b1d;
    --account-pale: #fde8e6;
    --account-ink: #242424;
    --account-muted: #777;
  }
  .addresses-reference .search {
    background: #f3f3f3;
    border: 0;
  }
  .addresses-reference .panel {
    border: 0;
    border-bottom: 1rpx solid #f0f0f0;
    border-radius: 0;
  }
  .addresses-reference .empty {
    min-height: 49vh;
    border: 0;
  }
  .addresses-reference .empty-icon {
    background: radial-gradient(#dadada, #f7f7f7);
  }
  .address-footer {
    position: fixed;
    bottom: 0;
    z-index: 12;
    left: 0;
    right: 0;
    padding: 16rpx 21rpx calc(14rpx + env(safe-area-inset-bottom));
    background: #fff;
    border-top: 1rpx solid #f2f2f2;
  }
  .address-footer .button.quiet {
    color: #ec3527;
    background: #ffeae8;
  }
</style>
