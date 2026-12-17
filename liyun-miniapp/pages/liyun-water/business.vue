<template>
  <s-layout title="商家工作台" :on-share-app-message="false">
    <view class="water-page">
      <view class="business-hero">
        <view class="water-stack">
          <text class="hero-caption">商家工作台</text>
          <text class="hero-title">{{ state.profile.name || '我的商家档案' }}</text>
          <text class="hero-caption">模拟数据 · 合同、品控、结算与对账</text>
        </view>
        <view class="hero-metric"
          ><text>{{ approved.length }}</text
          ><text>生效商品合同</text></view
        >
      </view>
      <view class="water-segment">
        <su-tabs
          :list="tabs"
          :current="tab"
          :scrollable="false"
          line-color="#087d70"
          :active-style="{ color: '#087d70', fontWeight: '700' }"
          @change="changeTab"
        />
      </view>
      <text v-if="feedback" class="water-notice" :class="{ error: feedbackError }">{{
        feedback
      }}</text>

      <template v-if="tab === 0">
        <view class="water-panel">
          <view class="water-row">
            <text class="water-subtitle">商家档案</text>
            <text class="water-link" @tap="profileOpen = !profileOpen">{{
              profileOpen ? '收起' : '编辑档案'
            }}</text>
          </view>
          <view v-if="profileOpen">
            <view v-for="field in profileFields" :key="field.key" class="water-field">
              <text class="water-field-label">{{ field.name }}</text>
              <input
                v-model.trim="profile[field.key]"
                class="water-input"
                :type="field.key === 'phone' ? 'number' : 'text'"
                :maxlength="field.key === 'phone' ? 11 : 60"
                :placeholder="'填写模拟' + field.name"
              />
            </view>
            <view class="water-actions">
              <button class="water-button small" @tap="saveProfile">保存商家档案</button>
              <button class="water-button small ghost" @tap="fillProfile">填入示例资料</button>
            </view>
          </view>
          <text v-else class="water-muted water-paragraph"
            >{{ state.profile.contact
            }}{{ state.profile.category ? ' · ' + state.profile.category : '' }}</text
          >
        </view>
        <view class="water-panel">
          <text class="water-subtitle">商品合作合同</text>
          <view class="mode-grid">
            <button
              v-for="mode in businessModes"
              :key="mode.id"
              class="mode-card"
              :class="{ selected: contractForm.mode === mode.id }"
              @tap="contractForm.mode = mode.id"
            >
              <text class="mode-name">{{ mode.name }}</text
              ><text class="mode-info">{{ mode.detail }}</text>
            </button>
          </view>
          <view class="water-field">
            <text class="water-field-label">商品与规格</text>
            <input
              v-model.trim="contractForm.product"
              class="water-input"
              maxlength="70"
              placeholder="例如 莓茶 250g"
            />
          </view>
          <view v-if="contractForm.mode === 'supply'" class="water-field">
            <text class="water-field-label">申请供货单价（元）</text>
            <input
              v-model="contractForm.unitCost"
              class="water-input"
              type="digit"
              placeholder="审核通过后用于结算"
            />
          </view>
          <view class="water-field">
            <text class="water-field-label">{{
              contractForm.mode === 'supply' ? '进货凭证编号' : '合作确认凭证编号'
            }}</text>
            <input
              v-model.trim="contractForm.evidence"
              class="water-input"
              maxlength="120"
              placeholder="请使用模拟编号"
            />
          </view>
          <view class="water-actions">
            <button class="water-button small" @tap="submitContract">提交合同审核</button>
            <button class="water-button ghost small" @tap="fillContract"
              >填入{{ modeName(contractForm.mode) }}示例</button
            >
          </view>
        </view>
        <view class="water-panel">
          <view class="water-row">
            <text class="water-subtitle">商品合同记录</text
            ><text class="water-tag">{{ state.contracts.length }} 份</text>
          </view>
          <view v-for="item in state.contracts" :key="item.id" class="business-record water-rule">
            <view class="water-row"
              ><text class="record-name">{{ item.product }}</text
              ><text class="water-tag">{{ label(item.status) }}</text></view
            >
            <text class="water-muted"
              >{{ item.id }} · {{ modeName(item.mode) }} ·
              {{ item.freightBy === 'platform' ? '平台' : '商家' }}承担正向快递费</text
            >
            <text class="water-muted water-paragraph"
              >{{
                item.mode === 'supply'
                  ? '核定供货价 ' + businessMoney(item.unitCost)
                  : '平台服务费率 20%'
              }}
              · 凭证 {{ item.evidence }}</text
            >
            <text v-if="item.note" class="water-muted water-paragraph"
              >审核说明 {{ item.note }}</text
            >
            <view v-if="item.status === 'pending'" class="water-actions">
              <button class="water-button small" @tap="approve('contract', item)"
                >模拟审核通过</button
              >
              <button class="water-button small ghost" @tap="openReview('contract', item)"
                >驳回</button
              >
            </view>
          </view>
          <text v-if="!state.contracts.length" class="water-empty">暂无商品合同</text>
        </view>
      </template>

      <template v-else-if="tab === 1">
        <view class="water-panel">
          <view class="water-row">
            <text class="water-subtitle">证照备案</text>
            <text class="water-link" @tap="toggleQuality('license')">{{
              qualityForm === 'license' ? '收起' : '新增证照'
            }}</text>
          </view>
          <view v-if="qualityForm === 'license'">
            <view class="water-field">
              <text class="water-field-label">证照类型</text>
              <picker
                :range="licenseTypes"
                range-key="name"
                :value="indexOf(licenseTypes, licenseForm.type)"
                @change="licenseForm.type = licenseTypes[Number($event.detail.value)].id"
              >
                <view class="water-select"
                  ><text>{{ nameOf(licenseTypes, licenseForm.type) }}</text
                  ><text>⌄</text></view
                >
              </picker>
            </view>
            <view class="water-field">
              <text class="water-field-label">证照或报告编号</text>
              <input
                v-model.trim="licenseForm.number"
                class="water-input"
                maxlength="60"
                placeholder="请输入模拟编号"
              />
            </view>
            <view class="water-field">
              <text class="water-field-label">有效期至</text>
              <picker
                mode="date"
                :value="licenseForm.expiry"
                :start="today"
                @change="licenseForm.expiry = $event.detail.value"
              >
                <view class="water-select"
                  ><text>{{ licenseForm.expiry || '选择到期日期' }}</text
                  ><text>⌄</text></view
                >
              </picker>
            </view>
            <button class="water-button wide" @tap="submitLicense">提交核验</button>
          </view>
          <view v-for="item in state.licenses" :key="item.id" class="business-record water-rule">
            <view class="water-row">
              <text class="record-name">{{ nameOf(licenseTypes, item.type) }}</text>
              <text class="water-tag" :class="{ warn: item.expiry < today }">{{
                label(item.expiry < today ? 'expired' : item.status)
              }}</text>
            </view>
            <text class="water-muted">{{ item.number }} · 有效期 {{ item.expiry }}</text>
            <text v-if="item.note" class="water-muted water-paragraph">{{ item.note }}</text>
            <view v-if="item.status === 'pending'" class="water-actions">
              <button class="water-button small" @tap="approve('license', item)"
                >模拟核验通过</button
              >
              <button class="water-button small ghost" @tap="openReview('license', item)"
                >驳回</button
              >
            </view>
          </view>
          <text v-if="!state.licenses.length && qualityForm !== 'license'" class="water-empty"
            >暂无证照</text
          >
        </view>
        <view class="water-panel">
          <view class="water-row">
            <text class="water-subtitle">商品批次抽检</text>
            <text class="water-link" @tap="toggleQuality('inspection')">{{
              qualityForm === 'inspection' ? '收起' : '登记抽检'
            }}</text>
          </view>
          <view v-if="qualityForm === 'inspection'">
            <view class="water-field">
              <text class="water-field-label">关联已审商品</text>
              <picker
                :range="approved"
                range-key="product"
                :value="indexOf(approved, inspectionForm.contractId)"
                :disabled="!approved.length"
                @change="inspectionForm.contractId = approved[Number($event.detail.value)].id"
              >
                <view class="water-select"
                  ><text>{{ contractProduct(inspectionForm.contractId) }}</text
                  ><text>⌄</text></view
                >
              </picker>
            </view>
            <view class="water-field">
              <text class="water-field-label">生产批次</text>
              <input
                v-model.trim="inspectionForm.lot"
                class="water-input"
                maxlength="60"
                placeholder="例如 DEMO-B101"
              />
            </view>
            <view class="water-field">
              <text class="water-field-label">抽样日期</text>
              <picker
                mode="date"
                :value="inspectionForm.sampleDate"
                :end="today"
                @change="inspectionForm.sampleDate = $event.detail.value"
              >
                <view class="water-select"
                  ><text>{{ inspectionForm.sampleDate }}</text
                  ><text>⌄</text></view
                >
              </picker>
            </view>
            <view class="water-field">
              <text class="water-field-label">检验凭证或报告编号</text>
              <input
                v-model.trim="inspectionForm.report"
                class="water-input"
                maxlength="120"
                placeholder="例如 DEMO-QC-101"
              />
            </view>
            <button class="water-button wide" :disabled="!approved.length" @tap="submitInspection"
              >提交批次抽检</button
            >
          </view>
          <view v-for="item in state.inspections" :key="item.id" class="business-record water-rule">
            <view class="water-row"
              ><text class="record-name">{{ item.product }} · {{ item.lot }}</text
              ><text class="water-tag" :class="{ warn: item.status === 'failed' }">{{
                label(item.status)
              }}</text></view
            >
            <text class="water-muted">{{ item.sampleDate }} · {{ item.report }}</text>
            <text v-if="item.note" class="water-muted water-paragraph"
              >结果及整改 {{ item.note }}</text
            >
            <view v-if="item.status === 'pending'" class="water-actions">
              <button class="water-button small" @tap="approve('inspection', item)"
                >标记合格</button
              >
              <button class="water-button small ghost" @tap="openReview('inspection', item)"
                >标记不合格</button
              >
            </view>
          </view>
          <text v-if="!state.inspections.length && qualityForm !== 'inspection'" class="water-empty"
            >暂无批次抽检记录</text
          >
        </view>
      </template>

      <template v-else-if="tab === 2">
        <view class="water-panel">
          <view class="water-row"
            ><text class="water-subtitle">逐单签收账单</text
            ><text class="water-link" @tap="toggleBill">{{
              billOpen ? '收起' : '生成模拟账单'
            }}</text></view
          >
          <text class="water-muted water-paragraph"
            >首次有效签收为 T，下一工作日 12:00 前出账、18:00
            前记账。当前用周末及合同元旦示例模拟顺延。</text
          >
          <view v-if="billOpen">
            <view class="water-field">
              <text class="water-field-label">结算商品</text>
              <picker
                :range="approved"
                range-key="product"
                :value="indexOf(approved, billForm.contractId)"
                :disabled="!approved.length"
                @change="billForm.contractId = approved[Number($event.detail.value)].id"
              >
                <view class="water-select"
                  ><text>{{ contractProduct(billForm.contractId) }}</text
                  ><text>⌄</text></view
                >
              </picker>
            </view>
            <view class="water-field">
              <text class="water-field-label">订单编号</text>
              <input
                v-model.trim="billForm.number"
                class="water-input"
                maxlength="50"
                placeholder="例如 DEMO-20261227-01"
              />
            </view>
            <view class="water-field">
              <text class="water-field-label">首次有效签收（北京时间）</text>
              <view class="water-row">
                <picker
                  class="split-picker"
                  mode="date"
                  :value="billForm.date"
                  :end="today"
                  @change="billForm.date = $event.detail.value"
                >
                  <view class="water-select"
                    ><text>{{ billForm.date }}</text
                    ><text>⌄</text></view
                  >
                </picker>
                <picker
                  class="split-picker"
                  mode="time"
                  :value="billForm.time"
                  @change="billForm.time = $event.detail.value"
                >
                  <view class="water-select"
                    ><text>{{ billForm.time }}</text
                    ><text>⌄</text></view
                  >
                </picker>
              </view>
            </view>
            <view class="water-field">
              <text class="water-field-label">签收依据</text>
              <picker
                :range="signatureMethods"
                range-key="name"
                :value="indexOf(signatureMethods, billForm.signedBy)"
                @change="billForm.signedBy = signatureMethods[Number($event.detail.value)].id"
              >
                <view class="water-select"
                  ><text>{{ nameOf(signatureMethods, billForm.signedBy) }}</text
                  ><text>⌄</text></view
                >
              </picker>
            </view>
            <view class="water-field">
              <text class="water-field-label">实际签收数量</text>
              <input
                v-model.number="billForm.qty"
                class="water-input"
                type="number"
                maxlength="6"
                placeholder="填写数量"
              />
            </view>
            <view class="money-grid">
              <view v-for="field in billFields" :key="field.key" class="water-field">
                <text class="water-field-label">{{ field.name }}</text>
                <input
                  v-model="billForm[field.key]"
                  class="water-input"
                  type="digit"
                  placeholder="0.00"
                />
              </view>
            </view>
            <view class="water-actions">
              <button class="water-button small" :disabled="!approved.length" @tap="submitBill"
                >生成分账单</button
              >
              <button class="water-button small ghost" @tap="fillBill">填入示例订单</button>
            </view>
          </view>
        </view>
        <view class="water-panel">
          <view class="water-row">
            <text class="water-subtitle">账单与对账</text>
            <picker
              :range="billFilters"
              range-key="name"
              :value="filterIndex"
              @change="filterIndex = Number($event.detail.value)"
            >
              <view class="water-tag">{{ billFilters[filterIndex].name }} ⌄</view>
            </picker>
          </view>
          <text v-if="!visibleBills.length" class="water-empty">当前筛选没有账单</text>
          <view v-for="item in visibleBills" :key="item.id" class="business-record water-rule">
            <view class="water-row">
              <view class="water-stack"
                ><text class="record-name">{{ item.product }}</text
                ><text class="water-muted"
                  >{{ item.number }} · {{ modeName(item.mode) }}</text
                ></view
              >
              <text class="water-tag" :class="{ warn: item.frozen > 0 }">{{
                label(item.status)
              }}</text>
            </view>
            <view class="bill-dates"
              ><text>签收 T {{ item.tDay }}</text
              ><text>T+1 {{ item.dueDate }}</text></view
            >
            <view class="bill-values">
              <view v-if="item.freight" class="water-row"
                ><text>正向运费（{{ item.freightBy === 'platform' ? '平台' : '商家' }}承担）</text
                ><text>{{ businessMoney(item.freight) }}</text></view
              >
              <view v-if="item.mode === 'service' && item.platformCoupon" class="water-row"
                ><text>平台券补贴（不计服务费）</text
                ><text>{{ businessMoney(item.platformCoupon) }}</text></view
              >
              <view class="water-row"
                ><text>签收货款</text><text>{{ businessMoney(item.gross) }}</text></view
              >
              <view v-if="item.mode === 'service'" class="water-row"
                ><text>服务费（20% × {{ businessMoney(item.serviceBase) }}）</text
                ><text>−{{ businessMoney(item.fee) }}</text></view
              >
              <view class="water-row"
                ><text>其他扣减</text><text>−{{ businessMoney(item.deductions) }}</text></view
              >
              <view class="water-row"
                ><text>保证金计提</text><text>−{{ businessMoney(item.withheld) }}</text></view
              >
              <view v-if="item.disputeDeduction" class="water-row"
                ><text>争议复核扣减</text
                ><text>−{{ businessMoney(item.disputeDeduction) }}</text></view
              >
              <view class="water-row"
                ><text>争议冻结</text><text>{{ businessMoney(item.frozen) }}</text></view
              >
              <view class="water-row"
                ><text>已模拟记账</text><text>{{ businessMoney(item.posted) }}</text></view
              >
              <view class="water-row bill-total"
                ><text>待模拟记账</text><text>{{ businessMoney(item.available) }}</text></view
              >
            </view>
            <text v-if="item.confirmedAt" class="water-muted water-paragraph"
              >已核对 {{ item.confirmedAt }}</text
            >
            <view class="water-actions">
              <button
                v-if="item.available > 0 || !item.postedAt"
                class="water-button small"
                :disabled="item.frozen > 0 && !item.available"
                @tap="postBill(item)"
                >模拟记账</button
              >
              <button
                v-if="!item.confirmedAt"
                class="water-button small ghost"
                @tap="confirmReconcile(item)"
                >标记已核对</button
              >
              <button
                v-if="item.available > 0"
                class="water-button small ghost"
                @tap="openDispute(item)"
                >提交对账异议</button
              >
            </view>
          </view>
        </view>
        <view class="water-panel">
          <text class="water-subtitle">对账争议</text>
          <text v-if="!state.disputes.length" class="water-empty">暂无争议记录</text>
          <view v-for="item in state.disputes" :key="item.id" class="business-record water-rule">
            <view class="water-row"
              ><text class="record-name">{{ item.number }} · {{ businessMoney(item.amount) }}</text
              ><text class="water-tag" :class="{ warn: item.status === 'open' }">{{
                label(item.status)
              }}</text></view
            >
            <text class="water-muted"
              >{{ item.date }} · {{ item.reason }} · 凭证 {{ item.evidence }}</text
            >
            <text v-if="item.note" class="water-muted water-paragraph"
              >复核说明 {{ item.note }}</text
            >
            <view v-if="item.status === 'open'" class="water-actions">
              <button class="water-button small" @tap="openReview('release', item)"
                >确认放行</button
              >
              <button class="water-button small ghost" @tap="openReview('deduct', item)"
                >复核扣减</button
              >
            </view>
          </view>
        </view>
      </template>

      <template v-else>
        <view class="water-panel">
          <view class="water-row">
            <view class="water-stack"
              ><text class="water-subtitle">质量保证金</text
              ><text class="water-muted">当前路径 {{ depositName(state.deposit.mode) }}</text></view
            >
            <text class="water-price">{{ businessMoney(state.deposit.balance) }}</text>
          </view>
          <text class="water-muted water-paragraph"
            >已模拟计提或登记 · 目标 {{ businessMoney(depositCap) }} · 独立台账</text
          >
          <text v-if="state.deposit.expiry" class="water-notice"
            >免缴范围 {{ state.deposit.scope }} · 有效期至 {{ state.deposit.expiry }}</text
          >
          <view class="deposit-meter"
            ><view
              :style="{ width: Math.min(100, (100 * state.deposit.balance) / depositCap) + '%' }"
          /></view>
        </view>
        <view class="water-panel">
          <text class="water-subtitle">申请保证金路径</text>
          <button
            v-for="mode in depositModes"
            :key="mode.id"
            class="mode-card deposit-option"
            :class="{ selected: depositForm.mode === mode.id }"
            @tap="depositForm.mode = mode.id"
          >
            <text class="mode-name">{{ mode.name }}</text
            ><text class="mode-info">{{ mode.detail }}</text>
          </button>
          <view v-if="depositForm.mode !== 'withhold'" class="water-field">
            <text class="water-field-label">{{
              depositForm.mode === 'waive' ? '独立担保凭证编号' : '模拟缴纳凭证编号'
            }}</text>
            <input
              v-model.trim="depositForm.evidence"
              class="water-input"
              maxlength="120"
              placeholder="请使用模拟编号"
            />
          </view>
          <template v-if="depositForm.mode === 'waive'">
            <view class="water-field">
              <text class="water-field-label">免缴理由</text>
              <input
                v-model.trim="depositForm.reason"
                class="water-input"
                maxlength="200"
                placeholder="填写申请缘由"
              />
            </view>
            <view class="water-field">
              <text class="water-field-label">适用商品范围</text>
              <input
                v-model.trim="depositForm.scope"
                class="water-input"
                maxlength="120"
                placeholder="填写商品与规格，多项用逗号隔开"
              />
              <view class="water-actions">
                <picker
                  v-if="approved.length"
                  :range="approved"
                  range-key="product"
                  @change="addWaiverProduct(approved[Number($event.detail.value)].product)"
                >
                  <view class="water-tag">加入已审商品 ⌄</view>
                </picker>
                <text class="water-link" @tap="depositForm.scope = '全部已审商品'"
                  >全部已审商品</text
                >
              </view>
            </view>
            <view class="water-field">
              <text class="water-field-label">免缴有效期至</text>
              <picker
                mode="date"
                :value="depositForm.expiry"
                :start="today"
                @change="depositForm.expiry = $event.detail.value"
              >
                <view class="water-select"
                  ><text>{{ depositForm.expiry || '选择日期' }}</text
                  ><text>⌄</text></view
                >
              </picker>
            </view>
          </template>
          <button class="water-button wide deposit-submit" @tap="submitDeposit"
            >提交{{ depositForm.mode === 'waive' ? '免缴' : depositName(depositForm.mode) }}申请</button
          >
        </view>
        <view class="water-panel">
          <text class="water-subtitle">保证金审批记录</text>
          <text v-if="!state.deposit.requests.length" class="water-empty">暂无路径申请</text>
          <view
            v-for="item in state.deposit.requests"
            :key="item.id"
            class="business-record water-rule"
          >
            <view class="water-row"
              ><text class="record-name">{{ depositName(item.mode) }} · {{ item.id }}</text
              ><text class="water-tag">{{ label(item.status) }}</text></view
            >
            <text v-if="item.evidence" class="water-muted">{{ item.evidence }}</text>
            <text v-if="item.scope" class="water-muted water-paragraph"
              >适用 {{ item.scope }} · 到期 {{ item.expiry }}</text
            >
            <text v-if="item.note" class="water-muted water-paragraph"
              >审核说明 {{ item.note }}</text
            >
            <view v-if="item.status === 'pending'" class="water-actions">
              <button class="water-button small" @tap="approve('deposit', item)"
                >模拟审核通过</button
              >
              <button class="water-button small ghost" @tap="openReview('deposit', item)"
                >驳回</button
              >
            </view>
          </view>
        </view>
        <view class="water-panel">
          <text class="water-subtitle">保证金台账</text>
          <text v-if="!state.deposit.ledger.length" class="water-empty">暂无保证金流水</text>
          <view
            v-for="item in state.deposit.ledger"
            :key="item.id"
            class="water-row business-record water-rule"
          >
            <view class="water-stack"
              ><text>{{ item.description }}</text
              ><text class="water-muted">{{ item.id }}</text></view
            >
            <text class="record-name">{{ businessMoney(item.amount) }}</text>
          </view>
        </view>
      </template>
    </view>

    <su-popup :show="!!review" round="18" @close="review = null">
      <view v-if="review" class="water-sheet">
        <text class="water-title">{{ review.title }}</text>
        <view class="water-field">
          <textarea
            v-model.trim="review.note"
            class="water-input long"
            maxlength="200"
            placeholder="填写处理依据"
          />
        </view>
        <button class="water-button wide" @tap="submitReview">保存处理结果</button>
      </view>
    </su-popup>
    <su-popup :show="!!disputeForm" round="18" @close="disputeForm = null">
      <view v-if="disputeForm" class="water-sheet">
        <text class="water-title">提交对账异议</text>
        <text class="water-muted water-paragraph"
          >当前可冻结 {{ businessMoney(disputeForm.item.available) }} · 截止
          {{ disputeForm.deadline }}</text
        >
        <view class="water-field">
          <text class="water-field-label">异议金额（元）</text>
          <input
            v-model="disputeForm.amount"
            class="water-input"
            type="digit"
            placeholder="填写争议部分金额"
          />
        </view>
        <view class="water-field">
          <text class="water-field-label">原因及凭证编号</text>
          <input
            v-model.trim="disputeForm.reason"
            class="water-input"
            maxlength="200"
            placeholder="例如签收数量有差异"
          />
          <input
            v-model.trim="disputeForm.evidence"
            class="water-input deposit-submit"
            maxlength="120"
            placeholder="填写模拟凭证号"
          />
        </view>
        <view class="water-field">
          <text class="water-field-label">模拟提交日期</text>
          <picker
            mode="date"
            :value="disputeForm.date"
            :start="disputeForm.item.receivedDate"
            :end="disputeForm.deadline"
            @change="disputeForm.date = $event.detail.value"
          >
            <view class="water-select"
              ><text>{{ disputeForm.date }}</text
              ><text>⌄</text></view
            >
          </picker>
        </view>
        <button class="water-button wide" @tap="submitDispute">提交异议并冻结该部分</button>
      </view>
    </su-popup>
  </s-layout>
</template>

<script setup>
  import { computed, ref } from 'vue';
  import { onLoad, onShow } from '@dcloudio/uni-app';
  import {
    businessModes,
    businessMoney,
    businessStatuses,
    businessToday,
    depositCap,
    depositModes,
    licenseTypes,
    merchantBusiness as flow,
    signatureMethods,
    workingDateAfter,
  } from '@/mock/business.js';
  import { waterConfirm, waterToast } from './waterUi.js';

  const tabs = [
    { name: '档案合同' },
    { name: '证照品控' },
    { name: '结算对账' },
    { name: '保证金' },
  ];
  const profileFields = [
    { key: 'name', name: '商家名称' },
    { key: 'contact', name: '联系人' },
    { key: 'phone', name: '联系电话' },
    { key: 'category', name: '主营商品' },
  ];
  const billFields = [
    { key: 'itemPaid', name: '商品实付（元）' },
    { key: 'platformCoupon', name: '平台券补贴（元）' },
    { key: 'freight', name: '运费（元）' },
    { key: 'refunds', name: '商品退款（元）' },
    { key: 'deductions', name: '其他扣减（元）' },
  ];
  const billFilters = [
    { id: 'all', name: '全部状态' },
    { id: 'scheduled', name: '待记账' },
    { id: 'frozen', name: '含冻结' },
    { id: 'posted', name: '已记账' },
  ];
  const reviewTitles = {
    contract: '驳回合同',
    license: '驳回证照',
    inspection: '登记不合格及整改要求',
    deposit: '驳回保证金申请',
    release: '复核放行',
    deduct: '复核扣减',
  };
  const reviewActions = {
    contract: flow.reviewContract,
    license: flow.reviewLicense,
    inspection: flow.reviewInspection,
    deposit: flow.reviewDeposit,
  };
  const today = businessToday();
  const state = ref(flow.read());
  const profile = ref({ ...state.value.profile });
  const profileOpen = ref(!state.value.profile.name);
  const tab = ref(0);
  const filterIndex = ref(0);
  const feedback = ref('');
  const feedbackError = ref(false);
  const contractForm = ref({ mode: 'supply', product: '', unitCost: '', evidence: '' });
  const qualityForm = ref('');
  const licenseForm = ref({ type: 'license', number: '', expiry: '' });
  const inspectionForm = ref({ contractId: '', lot: '', sampleDate: today, report: '' });
  const billOpen = ref(false);
  const billForm = ref({
    contractId: '',
    number: '',
    date: today,
    time: '10:30',
    signedBy: 'customer',
    qty: 1,
    itemPaid: '',
    platformCoupon: '',
    freight: '',
    refunds: '',
    deductions: '',
  });
  const depositForm = ref({ mode: 'withhold', evidence: '', reason: '', scope: '', expiry: '' });
  const review = ref(null);
  const disputeForm = ref(null);
  const approved = computed(() =>
    state.value.contracts.filter((item) => item.status === 'approved'),
  );
  const visibleBills = computed(() => {
    const filter = billFilters[filterIndex.value].id;
    return state.value.bills.filter(
      (item) =>
        filter === 'all' || (filter === 'frozen' ? item.frozen > 0 : item.status === filter),
    );
  });

  onLoad((query) => {
    const requested = { profile: 0, quality: 1, settlement: 2, deposit: 3 }[query?.tab];
    if (requested !== undefined) tab.value = requested;
  });
  onShow(() => {
    state.value = flow.read();
  });

  function indexOf(list, id) {
    return Math.max(
      0,
      list.findIndex((item) => item.id === id),
    );
  }
  function nameOf(list, id) {
    return list.find((item) => item.id === id)?.name || '';
  }
  function modeName(id) {
    return nameOf(businessModes, id);
  }
  function depositName(id) {
    return nameOf(depositModes, id);
  }
  function label(status) {
    return businessStatuses[status];
  }
  function contractProduct(id) {
    return approved.value.find((item) => item.id === id)?.product || '请先审核通过一份商品合同';
  }
  function changeTab(event) {
    tab.value = event.index;
    feedback.value = '';
  }
  function cents(value) {
    const text = String(value ?? '').trim();
    if (!text) return 0;
    if (!/^\d{1,8}(\.\d{1,2})?$/.test(text)) throw new Error('金额请填写非负数字，最多两位小数');
    return Math.round(Number(text) * 100);
  }
  function run(task, message) {
    try {
      const result = task();
      state.value = flow.read();
      feedback.value = message;
      feedbackError.value = false;
      waterToast(message);
      return result;
    } catch (error) {
      feedback.value = error.message;
      feedbackError.value = true;
      waterToast(error.message);
    }
  }
  function fillProfile() {
    profile.value = {
      name: '澧沄示例商家',
      contact: '示例联系人',
      phone: '13800000000',
      category: '地方特产、天然山泉',
    };
  }
  function saveProfile() {
    if (run(() => flow.saveProfile(profile.value), '商家档案已保存')) profileOpen.value = false;
  }
  function fillContract() {
    const supply = contractForm.value.mode === 'supply';
    contractForm.value = {
      mode: contractForm.value.mode,
      product: supply ? '张家界莓茶 250g' : '澧沄天然山泉水 18.9L',
      unitCost: supply ? '24.00' : '',
      evidence: supply ? 'DEMO-CAIGOU-01' : 'DEMO-FUWU-01',
    };
  }
  function submitContract() {
    if (
      run(
        () =>
          flow.submitContract({
            ...contractForm.value,
            unitCost: cents(contractForm.value.unitCost),
          }),
        '商品合同已提交',
      )
    ) {
      contractForm.value = { ...contractForm.value, product: '', unitCost: '', evidence: '' };
    }
  }
  function toggleQuality(kind) {
    qualityForm.value = qualityForm.value === kind ? '' : kind;
    if (kind === 'inspection' && !inspectionForm.value.contractId)
      inspectionForm.value.contractId = approved.value[0]?.id || '';
  }
  function submitLicense() {
    if (run(() => flow.submitLicense(licenseForm.value), '证照已提交核验')) {
      licenseForm.value.number = '';
      qualityForm.value = '';
    }
  }
  function submitInspection() {
    if (run(() => flow.submitInspection(inspectionForm.value), '批次已登记')) {
      inspectionForm.value.lot = '';
      inspectionForm.value.report = '';
      qualityForm.value = '';
    }
  }
  function toggleBill() {
    billOpen.value = !billOpen.value;
    if (!billForm.value.contractId) billForm.value.contractId = approved.value[0]?.id || '';
  }
  function fillBill() {
    billForm.value = {
      ...billForm.value,
      contractId: billForm.value.contractId || approved.value[0]?.id || '',
      number: 'DEMO-' + Date.now().toString(36).toUpperCase(),
      qty: 4,
      itemPaid: '160.00',
      freight: '8.00',
      platformCoupon: '10.00',
      refunds: '0.00',
      deductions: '2.00',
    };
  }
  function submitBill() {
    const request = () => {
      const form = billForm.value;
      const amounts = Object.fromEntries(
        billFields.map((field) => [field.key, cents(form[field.key])]),
      );
      return flow.createBill({ ...form, ...amounts, signedAt: form.date + 'T' + form.time });
    };
    if (run(request, '账单已记录，可在下方对账')) {
      billForm.value.number = '';
      filterIndex.value = 0;
      billOpen.value = false;
    }
  }
  function submitDeposit() {
    if (run(() => flow.requestDeposit(depositForm.value), '保证金路径已提交审批')) {
      depositForm.value = { ...depositForm.value, evidence: '', reason: '', scope: '', expiry: '' };
    }
  }
  function addWaiverProduct(product) {
    const selections = depositForm.value.scope
      .split(/[,，、]/)
      .map((item) => item.trim())
      .filter(Boolean);
    depositForm.value.scope = [...new Set([...selections, product])].join('、');
  }
  async function approve(kind, item) {
    if (!(await waterConfirm('模拟平台审核', '确认将该记录标记为通过？'))) return;
    run(() => reviewActions[kind](item.id, true), '模拟审核已保存');
  }
  function openReview(kind, item) {
    review.value = { kind, item, note: '', title: reviewTitles[kind] };
  }
  function submitReview() {
    const { kind, item, note } = review.value;
    const operation = () =>
      reviewActions[kind]
        ? reviewActions[kind](item.id, false, note)
        : flow.resolveDispute(item.id, kind, note);
    if (run(operation, '处理结果已保存')) review.value = null;
  }
  async function postBill(item) {
    const date = today < item.dueDate ? item.dueDate : today;
    if (
      !(await waterConfirm(
        '登记模拟记账',
        '模拟时间 ' + date + ' 18:00，记录 ' + businessMoney(item.available) + '。此操作不会划款。',
      ))
    )
      return;
    run(() => flow.postBill(item.id, date), '模拟记账已保存');
  }
  function confirmReconcile(item) {
    const date = today < item.receivedDate ? item.receivedDate : today;
    run(() => flow.confirmBill(item.id, date), '对账已标记为核对');
  }
  function openDispute(item) {
    const deadline = workingDateAfter(item.receivedDate, 3);
    disputeForm.value = {
      item,
      deadline,
      date: today < item.receivedDate ? item.receivedDate : today > deadline ? deadline : today,
      reason: '',
      evidence: '',
      amount: '',
    };
  }
  function submitDispute() {
    const form = disputeForm.value;
    if (
      run(
        () => flow.raiseDispute(form.item.id, { ...form, amount: cents(form.amount) }),
        '争议已提交，仅冻结异议金额',
      )
    )
      disputeForm.value = null;
  }
</script>

<style scoped lang="scss">
  @import './water.scss';

  .business-hero {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16rpx;
    padding: 27rpx 24rpx;
    border-radius: 25rpx;
    color: #f1fff8;
    background: radial-gradient(ellipse at 88% 0%, #52a78f, transparent 57%),
      linear-gradient(132deg, #114d46, #24776a);
  }
  .hero-caption {
    color: #d7eee5;
    font-size: 23rpx;
  }
  .hero-title {
    font-size: 43rpx;
    font-weight: 700;
    line-height: 1.17;
    overflow-wrap: anywhere;
  }
  .hero-metric {
    display: flex;
    flex: none;
    flex-direction: column;
    align-items: center;
    color: #e8fff4;
    font-size: 20rpx;
  }
  .hero-metric text:first-child {
    font-size: 47rpx;
    font-weight: 750;
    line-height: 1.1;
  }
  .mode-grid,
  .money-grid {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 12rpx;
  }
  .mode-grid {
    margin: 18rpx 0 5rpx;
  }
  .mode-card {
    margin: 0;
    width: 100%;
    min-width: 0;
    padding: 16rpx;
    box-sizing: border-box;
    color: var(--ink);
    line-height: 1.4;
    text-align: left;
    background: #f5faf7;
    border: 1px solid var(--line);
    border-radius: 16rpx;
  }
  .mode-card::after {
    border: 0;
  }
  .mode-card.selected {
    background: #e3f4ec;
    border-color: #91c8b7;
  }
  .mode-name,
  .mode-info {
    display: block;
  }
  .mode-name,
  .record-name {
    overflow-wrap: anywhere;
    font-size: 27rpx;
    font-weight: 700;
  }
  .mode-info {
    color: var(--mute);
    font-size: 23rpx;
    margin-top: 6rpx;
  }
  .business-record {
    margin-top: 14rpx;
  }
  .split-picker {
    flex: 1;
    min-width: 0;
  }
  .bill-dates {
    display: flex;
    justify-content: space-between;
    gap: 10rpx;
    margin: 13rpx 0 10rpx;
    padding: 9rpx 12rpx;
    border-radius: 10rpx;
    background: #eaf4ee;
    color: #326257;
    font-size: 23rpx;
  }
  .bill-values {
    display: flex;
    flex-direction: column;
    gap: 5rpx;
    color: #395e54;
    font-size: 24rpx;
  }
  .bill-total {
    margin-top: 8rpx;
    padding-top: 8rpx;
    border-top: 1px solid #e1eee6;
    font-weight: 750;
    color: #096d5f;
  }
  .deposit-option,
  .deposit-submit {
    margin-top: 13rpx;
  }
  .deposit-meter {
    height: 13rpx;
    border-radius: 100rpx;
    overflow: hidden;
    background: #daeae1;
  }
  .deposit-meter view {
    background: #1c937b;
    height: 100%;
  }
</style>
