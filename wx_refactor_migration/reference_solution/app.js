'use strict';

const { createStore } = require('./services/store');
const memberService = require('./services/memberService');
const migrationsUp = require('./migrations/up');
const seed = require('./data/members.json');

App({
  async onLaunch() {
    const store = createStore();
    await migrationsUp.up(store, seed);
    memberService.bindStore(store);
    this.globalData.store = store;
  },
  globalData: {},
});
