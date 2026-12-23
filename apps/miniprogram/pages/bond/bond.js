// 羁绊详情页（学生端）：点居民名片进入
// 展示：羁绊值 / 四级等级进度 / 一起经历过的事（共同记忆）/ 已完成整星试炼数 / 下次升级
const bond = require('../../utils/bond.js');
const npc = require('../../utils/npc.js');
const store = require('../../utils/story-state.js');
const quizState = require('../../utils/quiz-state.js');
const nav = require('../../utils/nav.js');
const bgm = require('../../utils/bgm.js');
const UI = require('../../utils/ui-assets.js');

// 每位居民：星塔里能完成哪颗星的试炼（答题试炼）与一句话关系注脚
const STAR_OF = {
  ada: { star: '', note: '第一次见到的引路人' },
  xiaolin: { star: '', note: '一起把手册改了很多遍' },
  azhe: { star: '', note: '一起在工坊里失败又重来' },
  xiaoman: { star: '心绪湖 · 心绪星', note: '在微小幸福花园放了木牌' },
  nanqiao: { star: '', note: '一起把栖光节的灯挂起来' },
  wenshan: { star: '', note: '读书屋里聊过的勇气' },
  xingye: { star: '', note: '咖啡馆里替你留的位置' },
  zhiyuan: { star: '十四星塔 · 知远星', note: '地图上没有终点的那条路' }
};

Page({
  data: {
    ui: UI,
    npc: null,
    bond: 0,
    percent: 0,
    lv: 1,
    lvName: '',
    badge: 1,
    nextName: '',
    toNext: 0,
    nextAt: 100,
    maxed: false,
    levels: [],
    diary: [],
    star: '',
    note: '',
    backTop: 24
  },

  onLoad(options) {
    const id = options.id || 'ada';
    const info = npc.NPCS[id];
    if (!info) {
      wx.navigateBack();
      return;
    }
    const navTop = (wx.getWindowInfo ? wx.getWindowInfo().statusBarHeight : 20) || 20;
    this.id = id;
    this.info = info;
    this.setData({ backTop: navTop + 8 });
    this.refresh();
  },

  onShow() {
    bgm.request('town');   // 从镇上进入的详情页，延续镇上主题轨
    if (this.id) this.refresh();
    // 服务端羁绊值（远程模式）权威累计：拉到后回写本地存储，refresh 即用新值
    const id = this.id;
    bond.getBondsRemote((merged) => {
      const row = merged.find((b) => b.id === id);
      if (row && row.bond !== bond.readBond(id)) {
        store.set('bond_' + id, row.bond);
        this.refresh();
      }
    });
  },

  refresh() {
    const id = this.id;
    const info = this.info;
    const b = bond.readBond(id);
    const lv = bond.levelOf(b);
    // 与这位居民相关的往事：手帐里带 TA 名字的体感记录（story-state.notes，最新在前）
    const diary = (store.get('notes') || [])
      .filter((n) => String(n).indexOf(info.name) >= 0)
      .slice(0, 6)
      .map((text) => ({ text }));
    // 星塔：知远是答题引导人；其他人按题库里出现过的本星名匹配
    const meta = STAR_OF[id] || { star: '', note: '' };
    const solved = quizState.doneCount();
    this.setData({
      npc: { id, name: info.name, role: info.role, avatar: npc.avatarOf(id), desc: info.desc, place: info.place },
      bond: b,
      percent: Math.round((b / bond.MAX) * 100),
      lv: lv.lv,
      lvName: lv.name,
      badge: lv.badge,
      nextName: lv.next ? lv.next.name : '',
      nextAt: lv.next ? lv.next.min : bond.MAX,
      toNext: lv.next ? Math.max(0, lv.next.min - b) : 0,
      maxed: !lv.next,
      levels: bond.LEVELS.map((l) => ({ ...l, reached: b >= l.min })),
      diary,
      star: meta.star,
      starSolved: solved,
      note: meta.note
    });
  },

  goPlace() {
    nav.navTo('/packages/scene/pages/scene?id=' + this.info.place, '正在去 ' + (this.data.npc.name || 'TA') + ' 常在的地方');
  },

  goBack() {
    wx.navigateBack({ fail: () => wx.reLaunch({ url: '/packages/map/pages/world/world?view=journal' }) });
  }
});
