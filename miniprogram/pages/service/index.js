const legal = require('../../data/legal');
const privacy = require('../../utils/privacy');
const platform = require('../../utils/platform');
Page({
  data: { tab: 'service', service: legal.service(), privacy: legal.privacy(), isApp: false, error: '' },
  onLoad(query) { this.setData({ tab: query.tab === 'privacy' ? 'privacy' : 'service', isApp: platform.isApp() }); },
  switch(e) { this.setData({ tab: e.currentTarget.dataset.tab }); },
  openContract() { privacy.openContract().catch((e) => this.setData({ error: e.message })); },
});
