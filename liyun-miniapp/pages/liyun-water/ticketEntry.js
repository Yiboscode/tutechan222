import { waterOffers } from '../../mock/waterFixtures.js';
import { onlinePage } from '../mall-mode.js';

export const ticketTabs = ['card', 'ticket', 'group', 'mine'];

// A shared offline link can open a local offer only in preview mode. Online
// visitors always select the store and its available tickets in the customer page.
export function ticketEntry(query, connected) {
  const requested = Math.max(0, ticketTabs.indexOf(query?.tab));
  if (connected) {
    return query?.tab === 'mine' ? { url: onlinePage('ticket') } : { tab: requested };
  }
  const offer = waterOffers.find((item) => item.id === query?.offer);
  return offer ? { tab: ticketTabs.indexOf(offer.category), offer } : { tab: requested };
}
