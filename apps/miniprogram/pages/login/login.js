// 登录 / 启程页：选主角、起名字，再进栖光镇
// 实名注册（B2/B3 整改）：学号+真实姓名仅在首次注册时经 /auth/register 提交后端做名册校验；
// 昵称与主角头像只是展示信息，身份标识以后端下发的 user.id 为准（本地仅缓存，不再用头像编号当 id）。
const api = require('../../utils/api.js');
const imgfix = require('../../utils/imgfix.js');
const UI = require('../../utils/ui-assets.js');
const HERO_IDS = ['f01', 'f02', 'f03', 'f04', 'f05', 'f06', 'm01', 'm02', 'm03', 'm04', 'm05', 'm06'];
const PROFILE_KEY = 'qiguang_profile_v1';

Page({
  data: {
    ui: UI,
    imgH: {},
    heroes: [],
    picked: 'm01',
    nick: '',
    nickTouched: false,   // 用户是否手动改过昵称；没改过就跟着真实姓名走
    studentNo: '',
    realName: '',
    classId: 'DEMO-01',
    classes: [],        // 公开班级目录 [{classId,name}]
    classIndex: -1,     // 下拉选中下标；-1 表示手输
    className: '',
    manualClass: false, // 手动输入班级代码模式
    agreed: false,
    hasProfile: false,
    ready: false,
    canStart: false,   // 学号+姓名都填了才置真，用于档案卡提示语
    sat: 20,
    sab: 0
  },

  onLoad(query) {
    const sys = wx.getWindowInfo ? wx.getWindowInfo() : (wx.getSystemInfoSync ? wx.getSystemInfoSync() : {});
    const sat = (sys.safeArea && sys.safeArea.top) || 20;
    const sab = sys.screenHeight && sys.safeArea ? Math.max(0, sys.screenHeight - sys.safeArea.bottom) : 0;
    const heroes = HERO_IDS.map((id, i) => ({
      id,
      no: i + 1,
      tag: String(i + 1).padStart(2, '0'),
      avatar: `/assets/heroes/hero_${id}_avatar_travel_v3.jpg`
    }));

    let saved = null;
    try { saved = wx.getStorageSync(PROFILE_KEY); } catch (e) { saved = null; }
    // ?switch=1：从菜单「换一位主角」进来，预填上次选择，但按新档案处理
    const isSwitch = query && query.switch === '1';

    this.setData({
      heroes,
      sat,
      sab,
      picked: (saved && saved.id) || 'm01',
      nick: (saved && saved.nick) || '',
      // 上次档案里昵称就是姓名的复刻 → 视为没自定义过，本次继续跟着姓名走
      nickTouched: !!(saved && saved.nick && saved.realName && saved.nick !== saved.realName),
      studentNo: (saved && saved.studentNo) || '',
      realName: (saved && saved.realName) || '',
      classId: (saved && saved.classId) || 'DEMO-01',
      hasProfile: !!saved && !isSwitch,
      canStart: !!((saved && saved.studentNo) && (saved && saved.realName)),
      ready: true
    });

    // 班级目录（公开接口，免登录）：下拉显示班级名、提交班级代码；拉不到就手输兜底
    api.get('/public/classes')
      .then((d) => {
        const list = (d && d.list) || [];
        const idx = list.findIndex((c) => c.classId === this.data.classId);
        this.setData({
          classes: list,
          classIndex: idx,
          className: idx >= 0 ? list[idx].name : ''
        });
      })
      .catch(() => { /* 目录失败不阻断：手输班级代码兜底 */ });
  },

  onImgFix(e) {
    const d = e.currentTarget.dataset;
    imgfix.apply(this, e, d.sel, d.key);
  },

  onNick(e) {
    this.setData({ nick: e.detail.value.slice(0, 8), nickTouched: true });
  },

  onClassId(e) {
    this.setData({ classId: (e.detail.value || '').trim().slice(0, 32), className: '', classIndex: -1 });
  },

  onClassPick(e) {
    const idx = Number(e.detail.value);
    const c = this.data.classes[idx];
    if (!c) return;
    this.setData({ classIndex: idx, classId: c.classId, className: c.name, manualClass: false });
  },

  toggleManualClass() {
    this.setData({ manualClass: !this.data.manualClass });
  },

  onStudentNo(e) {
    const studentNo = (e.detail.value || '').trim().slice(0, 12);
    this.setData({ studentNo, canStart: !!studentNo && !!this.data.realName });
  },

  onRealName(e) {
    const realName = (e.detail.value || '').trim().slice(0, 12);
    // 昵称没被手动改过 → 跟着真实姓名走，避免「上面填名字、下面还是旧称呼」的困惑
    const patch = { realName, canStart: !!realName && !!this.data.studentNo };
    if (!this.data.nickTouched) patch.nick = realName;
    this.setData(patch);
  },

  pickHero(e) {
    this.setData({ picked: e.currentTarget.dataset.id });
  },

  toggleAgree() {
    this.setData({ agreed: !this.data.agreed });
  },

  start() {
    if (!this.data.agreed) {
      wx.showToast({ title: '先勾一下那句小字', icon: 'none' });
      return;
    }
    const hero = this.data.heroes.find((h) => h.id === this.data.picked) || this.data.heroes[0];
    const studentNo = (this.data.studentNo || '').trim();
    const realName = (this.data.realName || '').trim();
    // 昵称留空就用真实姓名兜底（和后端注册逻辑一致），避免出现「致 旅人」
    const nick = (this.data.nick || '').trim() || realName || '旅人';
    if (!studentNo || !realName) {
      wx.showToast({ title: '请填写学号和真实姓名', icon: 'none' });
      return;
    }
    const classId = (this.data.classId || '').trim();
    if (!classId) {
      wx.showToast({ title: '请填写班级代码（辅导员发放）', icon: 'none' });
      return;
    }
    const profile = { id: hero.id, no: hero.no, nick, studentNo, realName, classId, since: Date.now() };
    try { wx.setStorageSync(PROFILE_KEY, profile); } catch (e) { /* 存储失败不阻断进入 */ }
    // 实名注册/登录（远程模式）：成功后用服务端 user.id 做身份标识；
    // 失败（1003 名册校验不通过等）明确提示，不进小镇；纯本地模式直接进。
    const enter = (serverId) => {
      const app = getApp();
      app.globalData.player = { id: serverId || hero.id, heroId: hero.id, label: `主角 ${hero.tag}`, nick };
      this.recordConsent();
      wx.reLaunch({ url: '/packages/map/pages/world/world' });
    };
    if (!api.BASE_URL) { enter(null); return; }
    wx.showLoading({ title: '正在核对名册…' });
    api.ensureAuth()
      .then((d) => {
        wx.hideLoading();
        const serverId = d && (d.user_id || (d.user && d.user.id));
        if (serverId) {
          profile.serverId = serverId;
          try { wx.setStorageSync(PROFILE_KEY, profile); } catch (e) { /* 忽略 */ }
        }
        enter(serverId);
      })
      .catch((err) => {
        wx.hideLoading();
        const code = err && err.code;
        let msg = (err && (err.errMsg || err.msg)) || '注册失败，请检查网络后重试';
        if (code === 1003) {
          msg = `学号 ${studentNo} 与姓名「${realName}」不在班级名册内。\n请核对是否与老师登记的一致（注意全角空格、同音字）。`;
        } else if (code === 401) {
          msg = '这个学号还没有入场记录，且核名册未通过。请确认学号与姓名是否与老师登记的一致。';
        } else if (code === 1002) {
          msg = '该学号已注册过，正在尝试登录，若持续失败请联系老师重置账号。';
        }
        wx.showModal({ title: '无法进入栖光镇', content: msg, showCancel: false });
      });
  },

  // K8 隐私同意留痕：首次启程记录「何时同意了哪一版」；失败不阻断进场，下次再补
  recordConsent() {
    if (!api.BASE_URL) return;
    let done = false;
    try { done = !!wx.getStorageSync('qiguang_consent_v1'); } catch (e) { done = false; }
    if (done) return;
    api.post('/profile/privacy/consent', { version: 'v1' })
      .then(() => { try { wx.setStorageSync('qiguang_consent_v1', { version: 'v1', at: Date.now() }); } catch (e) { /* 忽略 */ } })
      .catch(() => { /* 留痕失败不阻断 */ });
  },

  // 已有档案时的一条捷径：默认不改任何东西直接回镇；但输入框里改过的昵称/姓名也要生效
  continueTrip() {
    const app = getApp();
    let saved = null;
    try { saved = wx.getStorageSync(PROFILE_KEY); } catch (e) { saved = null; }
    if (!saved) return;
    // 输入框当前值优先（用户可能改了昵称再点继续，不能吞掉）
    const nick = (this.data.nick || '').trim() || saved.nick || '旅人';
    const studentNo = (this.data.studentNo || '').trim() || saved.studentNo || '';
    const realName = (this.data.realName || '').trim() || saved.realName || '';
    const heroId = this.data.picked || saved.id;
    const hero = this.data.heroes.find((h) => h.id === heroId) || this.data.heroes[0];
    saved = Object.assign({}, saved, { id: hero.id, no: hero.no, nick, studentNo, realName, classId: (this.data.classId || '').trim() || saved.classId || 'DEMO-01' });
    if (this.data.agreed) this.recordConsent();
    try { wx.setStorageSync(PROFILE_KEY, saved); } catch (e) { /* 忽略 */ }
    app.globalData.player = { id: hero.id, heroId: hero.id, label: `主角 ${hero.tag}`, nick };
    // 昵称等有变化时静默同步后端（失败不阻断进场），保证节气卡等远程内容用的是新昵称
    api.ensureAuth().catch(() => { });
    wx.reLaunch({ url: '/packages/map/pages/world/world' });
  }
});
