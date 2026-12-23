const bgm = require('./utils/bgm.js');

App({
  globalData: {
    // 当前选择的主角（profile 页设置，dialogue 页的 {{player_nickname}} 用它替换）
    player: null,
    // 已解锁徽章等级 1~4
    badgeLevel: 2
  },

  // 切后台暂停 BGM，回前台继续（循环播放由 bgm.js 管理）
  onHide() { bgm.pauseAll(); },
  onShow() { bgm.resume(); },

  // 路由安全网：任何页面路径不存在时回到镇上，不让用户卡死在黑屏
  onPageNotFound() {
    wx.reLaunch({ url: '/packages/map/pages/world/world' });
  }
});
