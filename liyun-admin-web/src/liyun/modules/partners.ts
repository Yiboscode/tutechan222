import type { ModuleGroup } from '../model.ts'
import { merchantResources } from './partnerMerchants.ts'
import { financeResources } from './partnerFinance.ts'
import { channelResources } from './partnerChannels.ts'

export const partners: ModuleGroup[] = [
  { key: 'merchant', title: '商家合同与品控', icon: 'ep:shop', resources: merchantResources },
  { key: 'settlement', title: '签收结算与财务', icon: 'ep:wallet', resources: financeResources },
  { key: 'channel', title: '城市独代与渠道', icon: 'ep:connection', resources: channelResources },
]
