import type { ModuleGroup } from '../model.ts'
import { delivery } from './fulfillmentDelivery.ts'
import { warehouse } from './fulfillmentWarehouse.ts'
import { waterTickets } from './fulfillmentWater.ts'

export const fulfillment: ModuleGroup[] = [warehouse, delivery, waterTickets]
