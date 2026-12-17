import type { ModuleGroup } from '../model.ts'
import { approvalResources } from './office-approvals.ts'
import { collaborationResources } from './office-collaboration.ts'
import { communicationResources } from './office-communication.ts'
import { financeResources } from './office-finance.ts'
import { peopleResources } from './office-people.ts'

export const office: ModuleGroup[] = [
  { key: 'office', title: '办公协同', icon: 'OfficeBuilding', resources: collaborationResources },
  { key: 'approvals', title: '审批中心', icon: 'Tickets', resources: approvalResources },
  { key: 'people', title: '组织人事', icon: 'User', resources: peopleResources },
  { key: 'finance', title: '内部财务', icon: 'Wallet', resources: financeResources },
  { key: 'communications', title: '企业沟通', icon: 'Message', resources: communicationResources },
]
