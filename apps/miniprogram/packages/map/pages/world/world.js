// World 场景壳：整个小程序是一个持续存在的栖光镇世界
// 三个主视图（镇上地图 / 主角手帐 / 星光回响墙）用 wx:if 叠加切换，无跳转、无原生导航、无 tabBar
const config = require('../../../../utils/map-config.js');
const npc = require('../../../../utils/npc.js');
const bond = require('../../../../utils/bond.js');
const score = require('../../../../utils/score.js');
const npcQuiz = require('../../../../utils/npc-quiz.js');
const notices = require('../../../../mock/notices.js');
const quizState = require('../../../../utils/quiz-state.js');
const assignments = require('../../../../mock/assignments.js');
const story = require('../../../../utils/story-state.js');
const adaptive = require('../../../../utils/adaptive.js');
const api = require('../../../../utils/api.js');
const solarTerms = require('../../../../utils/solar-terms.js');
const termCard = require('../../../../utils/term-card.js');
const LETTERS = require('../../../../mock/story/letters.js');
const QUOTES = require('../../../../mock/story/quotes.js');
const XM1 = require('../../../../mock/story/dialogue_xm1.js');
const bgm = require('../../../../utils/bgm.js');
const nav = require('../../../../utils/nav.js');
const imgfix = require('../../../../utils/imgfix.js');
const UI = require('../../../../utils/ui-assets.js');
const hd = require('../../../../utils/hd.js');

const app = getApp();

const HERO_IDS = ['m01', 'm02', 'm03', 'm04', 'm05', 'm06', 'f01', 'f02', 'f03', 'f04', 'f05', 'f06'];
const SCENE_IDS = ['home', 'lake', 'bookhouse', 'cafe', 'tower', 'square', 'workshop', 'traveler', 'echo_wall'];

const SAYERS = { 小林: 'xiaolin', 阿哲: 'azhe', 星野: 'xingye', 南乔: 'nanqiao', 知远: 'zhiyuan', 小满: 'xiaoman', 闻山先生: 'wenshan', 闻山: 'wenshan' };
const MOOD_KEYS = ['calm', 'restless', 'low', 'wronged', 'hopeful'];

// 交付母图 2660x1576 的三张切片实际像素（886/887/887）——按真实比例排布才能像素连续
// 夜景为美术交付的同几何夜版切片（开发组件 night_1~3），点击右上角日月切换
const SLICES = [
  { w: 1151, h: 2048, src: hd.url('pkg/map/assets/scroll/day_1.webp') || '/packages/map/assets/scroll/day_1.webp', nightSrc: hd.url('pkg/map/assets/scroll/night_1.webp') || '/packages/map/assets/scroll/night_1.webp' },
  { w: 1151, h: 2048, src: hd.url('pkg/map/assets/scroll/day_2.webp') || '/packages/map/assets/scroll/day_2.webp', nightSrc: hd.url('pkg/map/assets/scroll/night_2.webp') || '/packages/map/assets/scroll/night_2.webp' },
  { w: 1151, h: 2048, src: hd.url('pkg/map/assets/scroll/day_3.webp') || '/packages/map/assets/scroll/day_3.webp', nightSrc: hd.url('pkg/map/assets/scroll/night_3.webp') || '/packages/map/assets/scroll/night_3.webp' }
];

Page({
  data: {
    ui: UI,
    imgH: {},
    view: 'map',            // map=镇上地图 journal=主角手帐 wall=星光回响墙
    menuPop: false,         // 悬浮菜单弹层（替代底部 dock）
    journalTab: 'me',       // me / residents / growth

    // ── 节气手记卡开屏 ──
    termPop: false,
    term: null,
    termPlayer: null,

    // ── 地图 ──
    night: false, // onLoad 里按系统时间自动设置（autoDayNight）
    hintGone: false,
    screens: [],            // [{src, w}] 每屏按视口高换算的 px 宽
    filmW: 0,               // 长卷总宽 px
    mapH: 600,              // 视口高 px
    spots: [],              // 热区：film 内绝对 px 定位

    // ── 手帐 ──
    heroes: [],
    badges: [],
    player: {},
    litCount: 0,
    litPercent: 0,
    residents: [],
    tasks: [],

    // ── 回响墙 ──
    quotes: [],
    letters: [],
    openLetter: null,

    // ── 故事线 ──
    storyLine: [],
    signWeeks: [],
    signTip: '',
    storyDone: 0,
    storyTotal: 0,

    // ── HUD ──
    heroAvatar: '',
    heroName: '旅人',
    bgmOff: false           // BGM 开关状态（bgm.js 持久化）
  },

  onImgFix(e) {
    const d = e.currentTarget.dataset;
    imgfix.apply(this, e, d.sel, d.key);
  },

  onLoad(options) {
    // 登录守卫：没有本机档案就先回启程页（档案只读本机，不上报）
    let profile = null;
    try { profile = wx.getStorageSync('qiguang_profile_v1'); } catch (e) { profile = null; }
    if (!profile) {
      wx.reLaunch({ url: '/pages/login/login' });
      return;
    }
    if (options && ['map', 'journal', 'wall'].indexOf(options.view) >= 0) {
      this.setData({ view: options.view });
    }
    if (!app.globalData.player) {
      app.globalData.player = {
        id: profile.id || 'm01',
        label: `主角 ${String(profile.no || 1).padStart(2, '0')}`,
        nick: profile.nick || '旅人'
      };
    }

    // 故事线计数：进入即算好，HUD 与菜单都要用（不必等切到该视图）
    this.refreshStoryLine();

    // 屏幕适配：把 JS 实测的安全区下发给根节点 CSS 变量（--sat / --sab）
    this.setData({ safeStyle: adaptive.styleVars() });

    // 地图图在 packages/map 分包：就绪后再铺（预载失败也照常构建，裂图时 onSliceError 有可见提示）
    this.ensureMapPackage(() => this.buildMap());

    // 日夜模式：由系统按真实时间自动决定（18:00–06:00 夜间）
    this.setData({ night: this.autoDayNight() });

    // 节气手记卡：当天首次进入自动弹出（一天一次，主角之家保留入口可回看）
    this.maybeShowTermCard();

    // 小满信件的称呼与附言随故事状态分叉（正文一字不改）
    const letters = LETTERS.map((l) => {
      const out = {
        ...l,
        label: `${npc.NPCS[l.id] ? npc.NPCS[l.id].name : l.id} 的来信`,
        avatar: npc.avatarOf(l.id)
      };
      if (l.id === 'xiaoman') out.text = this.xiaomanLetterText(l.text);
      return out;
    });

    this.setData({
      letters,
      quotes: QUOTES.map((q) => {
        const m = q.match(/^([^：]+)：(.+)$/);
        const id = m ? (SAYERS[m[1]] || '') : '';
        return { text: q, who: m ? m[1] : '', say: m ? m[2] : q, avatar: npc.avatarOf(id) };
      }),
      residents: bond.getBonds(),
      heroes: HERO_IDS.map((id, i) => ({ id, label: `主角 ${String(i + 1).padStart(2, '0')}` }))
    });
    // 第二批远程接入：服务端数据到达后覆盖刷新（失败保持本地数据）
    bond.getBondsRemote((merged) => this.setData({ residents: merged }));
    this.refreshEchoPublic();
    this.refreshLetters();
    this.refreshNotices();
    this.refreshProfile();
    this.hintTimer = setTimeout(() => this.setData({ hintGone: true }), 5000);
  },

  // 回响墙公开沉淀（S-I-04/05）：/echo/public 双排序，本地 QUOTES 作为离线兜底
  refreshEchoPublic(sort) {
    const api = require('../../../../utils/api.js');
    if (!api.BASE_URL || typeof wx === 'undefined' || !wx.request) return;
    api.ensureAuth()
      .then(() => api.get('/echo/public?sort=' + (sort || 'time')))
      .then((d) => {
        const rows = Array.isArray(d) ? d : (d && (d.list || d.items)) || [];
        if (!rows.length) return;
        this.setData({
          quotes: rows.map((r) => {
            const who = r.author_nick || r.authorNick || r.author || '';
            const id = who && npc.NPCS[who] ? who : '';
            const say = r.content || r.text || '';
            return { text: `${who}：${say}`, who, say, avatar: id ? npc.avatarOf(id) : '' };
          })
        });
      })
      .catch(() => { /* 公开列表拉取失败，保持本地示例语 */ });
  },

  // NPC 来信（S-B-04）：/letters/mine 服务端下发，未读数本地合并；失败保持本地定稿来信
  refreshLetters() {
    const api = require('../../../../utils/api.js');
    if (!api.BASE_URL || typeof wx === 'undefined' || !wx.request) return;
    api.ensureAuth()
      .then(() => api.get('/letters/mine'))
      .then((d) => {
        const rows = Array.isArray(d) ? d : (d && (d.list || d.items)) || [];
        if (!rows.length) return;
        const letters = rows.map((l) => {
          const id = l.npcId || l.npc_id || '';
          const n = npc.NPCS[id];
          return {
            ...l,
            serverId: l.id,
            label: (n ? n.name : (l.title || '来信')) + ' 的来信',
            avatar: id ? npc.avatarOf(id) : '',
            text: l.content || l.text || ''
          };
        });
        this.setData({ letters });
      })
      .catch(() => { /* 保持本地来信 */ });
  },

  // 公告栏（S-B-05）：/notices?classId= 按班下发；失败保持本地公告
  refreshNotices() {
    const api = require('../../../../utils/api.js');
    if (!api.BASE_URL || typeof wx === 'undefined' || !wx.request) return;
    api.ensureAuth()
      .then(() => api.get('/notices'))
      .then((d) => {
        const rows = Array.isArray(d) ? d : (d && (d.list || d.items)) || [];
        if (!rows.length) return;
        this.setData({ notices: rows.map((n) => ({ id: n.id, title: n.title || '', body: n.body || n.content || '', at: n.at || n.created_at || '' })) });
      })
      .catch(() => { /* 保持本地公告 */ });
  },

  onUnload() {
    if (this.hintTimer) clearTimeout(this.hintTimer);
  },

  onShow() {
    this.refreshProfile();
    if (this.data.view === 'story') this.refreshStoryLine();
    // 地图/手帐用镇上曲，回响墙有专属曲（11_星光回响墙）；从场景返回时在这里切回
    bgm.request(this.data.view === 'wall' ? 'echo' : 'town');
    this.setData({ bgmOff: bgm.isOff() });
  },

  // HUD 音乐开关（状态持久化在 bgm.js）
  toggleBgm() {
    this.setData({ bgmOff: bgm.toggle() });
    wx.showToast({ title: bgm.stateText(), icon: 'none', duration: 1200 });
  },

  refreshProfile() {
    if (!this.data.storyLine.length) this.refreshStoryLine();
    const player = app.globalData.player || {};
    const lit = quizState.doneSlugs();
    this.setData({
      player,
      heroAvatar: (player.heroId || player.id) ? `/assets/heroes/hero_${player.heroId || player.id}_avatar_travel_v3.jpg` : '',
      heroName: player.nick || (player.label || '旅人').replace('主角', '人生主角'),
      heroNo: player.label || '主角 01',
      badges: [1, 2, 3, 4].map((n) => ({ n, unlocked: n <= (app.globalData.badgeLevel || 1) })),
      litCount: lit.length,
      litPercent: Math.round((lit.length / 14) * 100),
      storyDigest: story.journalDigest(),
      // "今天的一件小事"与真实游玩进度联动：说给湖听过心情 / 和镇民聊过天 / 写过一年之约
      tasks: [
        { name: '去心绪湖边走一段路', place: 'lake', done: MOOD_KEYS.some((k) => story.isEventDone('MOOD_' + k)) },
        { name: '和一位镇民聊上几句', place: 'cafe', done: Object.keys(story.get('events_done') || {}).some((e) => /^(W\d{2}\.S\d+|EVT_)/.test(e)) },
        { name: '回手帐写下今天的心情', place: 'home', done: !!(() => { try { return wx.getStorageSync('pledge_annual'); } catch (e) { return false; } })() }
      ],
      // 老师端作业（个人呈现）：老师发布 → 我提交 → 老师人工审核
      assignments: assignments.view(),
      // 我的学习记录：星塔试炼日记（时间倒序，仅本人可见）
      quizSolved: quizState.doneCount(),
      // 平时分（个人展示）：星数 30% + 剧情签到 40% + 作业 30%（远程模式由 /scores/mine 覆盖）
      score: score.compute(),
      // NPC 内嵌答题（当周有效）：已答 / 过期未答
      npcQuizList: npcQuiz.summary().filter((q) => q.pushed),
      // 公告栏（S-B-05）与学习进度概览（S-K-02）
      notices: notices.NOTICES,
      progress: (function () {
        const line = story.storyLine();
        const done = line.filter((e) => e.state === 'done').length;
        const hw = assignments.view();
        const hwDone = hw.filter((a) => a.submitted).length;
        return {
          story: { done: done, total: line.length, percent: line.length ? Math.round(done * 100 / line.length) : 0 },
          quiz: { done: quizState.doneCount(), total: 14, percent: Math.round(quizState.doneCount() * 100 / 14) },
          hw: { done: hwDone, total: hw.length, percent: hw.length ? Math.round(hwDone * 100 / hw.length) : 0 }
        };
      })(),
      learnLog: quizState.diary().map((d) => ({
        ...d,
        timeText: this.fmtTime(d.at),
        text: `${d.name || ('能力星 ' + d.term)} · ${d.correct ? '答对' : '答错'}（每题仅一次作答机会）`
      }))
    });
    // 远程作业（教师端真实发布）：本地视图先渲染，服务端数据回来后覆盖刷新
    assignments.view((remoteHw) => {
      const hwDone = remoteHw.filter((a) => a.submitted).length;
      this.setData({
        assignments: remoteHw,
        'progress.hw': { done: hwDone, total: remoteHw.length, percent: remoteHw.length ? Math.round(hwDone * 100 / remoteHw.length) : 0 }
      });
    });
    // 服务端计分（/scores/mine）到达后覆盖本地口径
    score.compute((s) => this.setData({ score: s }));
    // 成长徽章（校方 2026-11-25 确认稿 4.2）：/badges/mine 的四级成长徽章覆盖本地档位估算
    if (api.BASE_URL) {
      api.ensureAuth()
        .then(() => api.get('/badges/mine'))
        .then((d) => {
          const g = d && d.growth;
          if (!g || !Array.isArray(g.list) || !g.list.length) return;
          this.setData({
            badges: g.list.map((st) => ({ n: st.level, unlocked: st.unlocked != null ? !!st.unlocked : st.level <= g.level })),
            badgeLevelText: g.name || ''
          });
          app.globalData.badgeLevel = g.level;
        })
        .catch(() => { /* 保持本地档位 */ });
    }
    // 学习进度概览（S-K-02）：/progress/mine 服务端口径覆盖（字段映射联调时按 /docs 微调）
    api.ensureAuth()
      .then(() => api.get('/progress/mine'))
      .then((d) => {
        if (!d) return;
        const storyPct = d.story_percent != null ? d.story_percent : (d.story && d.story.percent);
        const quizPct = d.task_percent != null ? d.task_percent : (d.weekly && d.weekly.percent);
        const hwPct = d.assignment_percent != null ? d.assignment_percent : (d.homework && d.homework.percent);
        if (storyPct == null && quizPct == null && hwPct == null) return;
        this.setData({
          progress: {
            story: storyPct != null ? { percent: Math.round(storyPct) } : this.data.progress.story,
            quiz: quizPct != null ? { percent: Math.round(quizPct) } : this.data.progress.quiz,
            hw: hwPct != null ? { percent: Math.round(hwPct) } : this.data.progress.hw
          }
        });
      })
      .catch(() => { /* 保持本地口径 */ });
  },

  fmtTime(ts) {
    if (!ts) return '';
    const d = new Date(ts);
    const p = (n) => String(n).padStart(2, '0');
    return `${d.getMonth() + 1}/${d.getDate()} ${p(d.getHours())}:${p(d.getMinutes())}`;
  },

  // 作业提交：弹输入框 → 存本机 → 进入「待老师审核」
  submitHw(e) {
    const id = e.currentTarget.dataset.id;
    const isEdit = !!e.currentTarget.dataset.edit;
    const hw = this.data.assignments.find((a) => a.id === id);
    if (!hw) return;
    wx.showModal({
      title: (isEdit ? '修改提交 · ' : '提交作业 · ') + hw.title,
      editable: true,
      placeholderText: '写下你的回答（300 字以内）',
      confirmText: '交 给 老 师',
      cancelText: '再想想',
      success: (res) => {
        if (!res.confirm) return;
        const text = (res.content || '').trim();
        if (!text) {
          wx.showToast({ title: '还没写内容哦', icon: 'none' });
          return;
        }
        assignments.submit(id, text, '', () => {
          this.refreshProfile();
          wx.showToast({ title: '已交给老师审核', icon: 'none' });
        });
      }
    });
  },

  // 图片类作业提交：拍照或相册 → 存本地路径 → 待老师审核
  submitHwPhoto(e) {
    const id = e.currentTarget.dataset.id;
    wx.chooseMedia({
      count: 1,
      mediaType: ['image'],
      sourceType: ['camera', 'album'],
      sizeType: ['compressed'],
      success: (res) => {
        const file = (res.tempFiles && res.tempFiles[0]) || null;
        const path = file && (file.tempFilePath || file.path);
        if (!path) return;
        // 长期可用的本地副本（临时路径会被清理）
        const fs = wx.getFileSystemManager && wx.getFileSystemManager();
        const save = (p) => {
          assignments.submit(id, '', p, () => {
            this.refreshProfile();
            wx.showToast({ title: '照片已交给老师', icon: 'none' });
          });
        };
        if (fs) {
          const target = `${wx.env.USER_DATA_PATH}/hw_${id}_${Date.now()}.jpg`;
          fs.saveFile({ tempFilePath: path, filePath: target, success: (r) => save(r.savedFilePath || target), fail: () => save(path) });
        } else {
          save(path);
        }
      },
      fail: () => wx.showToast({ title: '没有选到照片', icon: 'none' })
    });
  },

  previewShot(e) {
    const src = e.currentTarget.dataset.src;
    if (src) wx.previewImage({ urls: [src], current: src });
  },

  // ══════════ XM-1 信件附言（垂直切片 §10：四态称呼 + 附言） ══════════
  xiaomanLetterText(fixedBody) {
    const L = XM1.XM1_LETTER;
    const stage = story.get('xm_healed_stage') || 0;
    const bond = story.get('bond_xiaoman') || 0;
    const usedHidden = story.get('xm_confront_choice') === 'confront_private'
      && story.get('you_skipped_xiaoman_W05') === true
      && bond >= 60; // 用过隐藏回应且关系已深
    let greeting = L.greetingNormal;
    let post = L.postNormal;
    if (bond < 20 && stage === 0) {
      greeting = L.greetingStranger;
      post = L.postStranger;
    } else if ((stage === 1 || stage === 4) && bond < 60) {
      greeting = L.greetingScar;
      post = L.postScar;
    } else if (usedHidden && bond >= 85 && stage >= 3) {
      greeting = L.greetingDeep;
      post = L.postDeep;
    }
    let text = fixedBody;
    if (greeting !== L.greetingNormal) {
      // 替换信件开头的称呼行
      text = text.replace(/^嘿，亲爱的旅人！/, greeting);
    }
    if (post) {
      text += '\n\n　　── 附言 ──\n\n　　' + post;
    }
    return text;
  },

  // ── 视图切换（无跳转，场景内过渡） ──
  switchView(e) {
    const v = e.currentTarget.dataset.view;
    if (v !== this.data.view) { this.setData({ view: v, openLetter: null }); bgm.request(v === 'wall' ? 'echo' : 'town'); }
  },

  // ══════════ 悬浮菜单（替代底部 dock） ══════════
  toggleMenu() {
    this.setData({ menuPop: !this.data.menuPop });
  },

  goMenu(e) {
    const v = e.currentTarget.dataset.view;
    this.setData({ menuPop: false });
    if (v === 'story') { this.openStoryLine(); return; }
    if (v !== this.data.view) { this.setData({ view: v, openLetter: null }); bgm.request(v === 'wall' ? 'echo' : 'town'); }
  },

  noop() {},

  // 换一位主角：回启程页（档案与进度都留在本机，不清理）
  switchHero() {
    this.setData({ menuPop: false });
    wx.reLaunch({ url: '/pages/login/login?switch=1' });
  },

  // ══════════ 镇上地图：三屏连续长卷 ══════════
  // ══════════ 节气手记卡（当天首次进入自动弹出）══════════
  maybeShowTermCard() {
    const d = new Date();
    const today = d.getFullYear() + '-' + (d.getMonth() + 1) + '-' + d.getDate();
    let shown = '';
    try { shown = wx.getStorageSync('term_card_shown') || ''; } catch (e) { /* 存储异常按未弹过处理 */ }
    if (shown === today) return;

    const player = app.globalData.player || { id: 'm01', label: '主角 01' };
    const term = solarTerms.personalize(solarTerms.currentTerm(d), (player.id || 'guest') + '|' + today);
    this.setData({
      termPop: true,
      term,
      termPlayer: {
        nickname: player.nick || (player.label || '旅人').replace('主角', '人生主角'),
        avatar: (player.heroId || player.id) ? '/assets/heroes/hero_' + (player.heroId || player.id) + '_avatar_travel_v3.jpg' : '',
        date: d.getFullYear() + ' 年 ' + (d.getMonth() + 1) + ' 月 ' + d.getDate() + ' 日'
      },
      // 远程成品卡：默认无，异步拿到后刷新为服务端合成的新版大图
      termRemoteUrl: ''
    });
    // 远程优先：后端渲染器出的 1086×1448 成品卡（带"致 昵称"）；失败回退 Canvas 兜底
    api.ensureAuth()
      .then(() => api.get('/solar-terms/today'))
      .then((data) => {
        if (!this.data.termPop) return; // 用户已关闭弹层
        if (data && data.cardImageUrl && String(data.cardImageUrl).indexOf('fallback:') !== 0) {
          const url = String(data.cardImageUrl);
          const full = url.indexOf('http') === 0 ? url : api.BASE_URL.replace('/api','') + url;
          this.setData({ termRemoteUrl: full, term: Object.assign({}, term, data.term || {}) });
          return;
        }
        // 未渲染出图（fallback）→ 领一次触发服务端渲染，再取 URL
        api.post('/solar-terms/claim-today')
          .then((c) => {
            if (c && c.cardImageUrl && String(c.cardImageUrl).indexOf('fallback:') !== 0) {
              const url = String(c.cardImageUrl);
              const full = url.indexOf('http') === 0 ? url : api.BASE_URL.replace('/api','') + url;
              this.setData({ termRemoteUrl: full, term: Object.assign({}, term, c.term || {}) });
            }
          })
          .catch(() => { /* 渲染不可用，保持 Canvas 兜底 */ });
      })
      .catch(() => { /* 后端不可达：Canvas 兜底，体验不受影响 */ });
    // Canvas 兜底绘制立即启动（远程图没就绪前先显示它，不会白屏）
    setTimeout(() => this.drawTermCard(), 300);
  },

  drawTermCard() {
    const query = wx.createSelectorQuery().in(this);
    query.select('#termCardPop').fields({ node: true, size: true }).exec((res) => {
      if (!res || !res[0] || !res[0].node) return;
      this._cardCanvas = res[0].node;
      // 绘制完成后生成临时文件：点卡片即可调起微信原生大图预览（支持双指缩放）
      termCard.paint(res[0].node, res[0].width, res[0].height, this.data.term, this.data.termPlayer, () => {
        termCard.toTempFile(this._cardCanvas, (p) => { this._cardTemp = p; });
      });
    });
  },

  // 点卡片 → 微信原生图片预览（可双指缩放、长按保存）
  previewTermCard() {
    if (!this._cardTemp) {
      wx.showToast({ title: '卡片生成中，稍候再点', icon: 'none' });
      return;
    }
    wx.previewImage({ urls: [this._cardTemp] });
  },

  // 点远程成品卡：直接预览服务端高清大图（可双指缩放、长按保存到相册）
  previewRemoteCard() {
    if (!this.data.termRemoteUrl) return;
    wx.previewImage({ urls: [this.data.termRemoteUrl] });
  },

  // 远程图加载失败（后端断开等）→ 自动回退 Canvas 兜底，绝不让用户看到破图
  onRemoteCardError() {
    this.setData({ termRemoteUrl: '' });
    setTimeout(() => this.drawTermCard(), 100);
  },

  saveTermCard() {
    // 屏上展示的若是后端成品卡（新版高清卡面），保存的必须也是它，避免"看新版存旧版"
    if (this.data.termRemoteUrl) { termCard.saveUrl(this.data.termRemoteUrl); return; }
    termCard.save(this._cardCanvas);
  },

  closeTermPop() {
    // 记录"今天已弹过"，明天再弹（日期格式与 maybeShowTermCard 一致：年-月-日）
    const d = new Date();
    try { wx.setStorageSync('term_card_shown', d.getFullYear() + '-' + (d.getMonth() + 1) + '-' + d.getDate()); } catch (e) { /* 忽略 */ }
    this.setData({ termPop: false });
  },

  buildMap() {
    const sys = wx.getWindowInfo ? wx.getWindowInfo() : wx.getSystemInfoSync();
    const H = sys.windowHeight;
    // 整数宽度 + 相邻 1px 重叠：真机布局按物理像素取整时也不会露出缝
    const screens = SLICES.map((s) => ({ src: s.src, nightSrc: s.nightSrc, w: Math.round(H * s.w / s.h) }));
    // 相邻切片 1px 重叠，吞掉所有取整误差（重合处画面连续，肉眼不可见）
    const OVERLAP = 1;
    const filmW = screens.reduce((a, s) => a + s.w, 0) - OVERLAP * (screens.length - 1);

    // 热区：map-config 的坐标为「整卷归一化」（0~1）
    // box = 建筑轮廓矩形（点屋顶/墙面/门都算点这栋楼）；x/y = 木牌锚点（纯展示，同在热区内，点它也跳转）
    const spots = (config.hotspots || [])
      .filter((h) => typeof h.x === 'number')
      .map((h) => {
        const b = h.box || { x0: h.x - 0.05, x1: h.x + 0.05, y0: h.y - 0.1, y1: h.y + 0.1 };
        const left = Math.round(b.x0 * filmW);
        const top = Math.round(b.y0 * H);
        return {
          id: h.id,
          name: h.name,
          left,
          top,
          bw: Math.max(44, Math.round((b.x1 - b.x0) * filmW)),
          bh: Math.max(44, Math.round((b.y1 - b.y0) * H)),
          // 木牌相对热区矩形的偏移（木牌中心锚在 h.x/h.y）
          plaqLeft: Math.round(h.x * filmW) - left,
          plaqTop: Math.round(h.y * H) - top,
          enterable: SCENE_IDS.indexOf(h.id) >= 0
        };
      });

    // 塔身 14 星（顶阁1 + 中7 + 左3 + 右3）：完成整星试炼后金色发光，未完成灰暗
    const TOWER_SLUGS = ['01_self_awareness','02_emotion_management','03_stress_coping','04_interpersonal_communication',
      '05_values_and_meaning','06_learning_and_growth','07_career_development','08_positive_psychology',
      '09_mind_body_health','10_critical_thinking','11_social_responsibility','12_creativity_and_aesthetics',
      '13_adversity_and_resilience','14_integration_and_action'];
    const lit = quizState.doneSlugs();
    const tb = (config.hotspots.find((h) => h.id === 'tower') || {}).box;
    let towerStars = [];
    if (tb) {
      const rl = tb.x0 * filmW, rt = tb.y0 * H, rw = (tb.x1 - tb.x0) * filmW, rh = (tb.y1 - tb.y0) * H;
      const REL = [
        [0.5, 0.10],                                     // 顶阁 1
        [0.5, 0.18], [0.5, 0.24], [0.5, 0.30], [0.5, 0.36], [0.5, 0.42], [0.5, 0.48], [0.5, 0.54], // 中 7
        [0.462, 0.30], [0.462, 0.38], [0.462, 0.46],     // 左 3
        [0.538, 0.30], [0.538, 0.38], [0.538, 0.46]      // 右 3
      ];
      towerStars = REL.map((r, i) => ({
        left: Math.round(rl + r[0] * rw),
        top: Math.round(rt + r[1] * rh),
        lit: lit.indexOf(TOWER_SLUGS[i]) >= 0
      }));
    }

    this.setData({ screens, filmW, mapH: H, spots, towerStars });
  },

  // 地图长卷放在 packages/map 分包（主包体积所限）：首屏前显式预载，加载完再铺地图
  ensureMapPackage(cb) {
    if (!wx.loadSubpackage) return cb();
    wx.loadSubpackage({
      root: 'packages/map',
      success: cb,
      fail: cb,
      complete: () => {}
    });
  },

  onMapScroll(e) {
    if ((e.detail.scrollLeft || 0) > 40 && !this.data.hintGone) this.setData({ hintGone: true });
  },

  // 真机诊断：地图切片加载失败时给出可见反馈（devtools 正常但真机异常时能立刻定位）
  onSliceError(e) {
    const src = (e.currentTarget && e.currentTarget.dataset.src) || '';
    console.error('[world] 地图切片加载失败:', src);
    if (!this._sliceErrShown) {
      this._sliceErrShown = true;
      wx.showToast({ title: '地图资源加载失败，请重新进入', icon: 'none', duration: 2500 });
    }
  },

  // ── 日夜模式：由系统按真实时间决定（规则：18:00–06:00 为夜间）──
  // demo 规则在前端；正式上线由后端下发当日日夜配置（DATE_NIGHT config），前端只是执行
  // 右上角 ☀/☾ 按钮保留为手动预览，方便白天演示夜景
  autoDayNight() {
    const h = new Date().getHours();
    return h >= 18 || h < 6;
  },

  toggleDayNight() {
    this.setData({ night: !this.data.night });
  },

  // ── 跳转诊断面板：列出最近 10 次跳转失败的真实原因 + 页面栈深度 + 基础库版本 ──
  showNavDiag() {
    const logs = (wx.getStorageSync('qiguang_navlog_v1') || []).slice(0, 10);
    const stack = (typeof getCurrentPages === 'function' && getCurrentPages()) || [];
    let sdk = '';
    try { sdk = (wx.getAppBaseInfo && wx.getAppBaseInfo().SDKVersion) || ''; } catch (e) { /* 旧基础库无此 API */ }
    const lines = logs.map((l, i) => {
      const d = new Date(l.t);
      const hh = ('0' + d.getHours()).slice(-2) + ':' + ('0' + d.getMinutes()).slice(-2);
      return (i + 1) + '. ' + hh + ' ' + l.url.replace(/^\/packages\//, '') + (l.reason ? ' · ' + l.reason : '');
    });
    wx.showModal({
      title: '跳转诊断',
      content:
        '页面栈 ' + stack.length + '/10 层' + (sdk ? ' · 基础库 ' + sdk : '') +
        (lines.length
          ? '\n\n最近失败：\n' + lines.join('\n')
          : '\n\n最近没有跳转失败记录。如果现在进不去，点一次目标建筑，再回来看这里。'),
      showCancel: false,
      confirmText: '知道了'
    });
  },

  // 点木牌（牌子自己的点击态）→ 与点建筑同样跳转
  onPlaqueTap(e) {
    this.onHotspotTap(e);
  },

  // ── 分包跳转统一入口：逻辑统一收口在 utils/nav.js（栈满防护 + 分包预载 + 兜底） ──
  navTo(url, title) {
    nav.navTo(url, title);
  },

  onHotspotTap(e) {
    const { id, name } = e.currentTarget.dataset;
    if (SCENE_IDS.indexOf(id) < 0) {
      wx.showModal({
        title: name,
        content: '这里还在布置中，素材到位后开放～',
        showCancel: false,
        confirmText: '好的'
      });
      return;
    }
    // 星塔不进外景页：直接推开塔门（用户定稿：点塔 = 进塔内看十四星）
    if (id === 'tower') {
      this.navTo('/packages/tower/pages/tower', '塔门暂时推不开');
      return;
    }
        this.navTo(`/packages/scene/pages/scene?id=${id}`, name);
  },

  // ══════════ 故事线（全部已写剧本的唯一总入口）══════════
  openStoryLine() {
    this.setData({ view: 'story', menuPop: false });
    this.refreshStoryLine();
  },

  // 本周签到条：签到 = 当周剧情完成（不另设签到动作）
  refreshSign() {
    const line = this.data.storyLine.length ? this.data.storyLine : story.storyLine();
    const weeks = [];
    line.forEach((e) => {
      const w = String(e.week || '').replace(/[^0-9]/g, '') || '—';
      if (weeks.some((x) => x.week === w)) return;
      weeks.push({ week: w, state: e.state });
    });
    const done = weeks.filter((x) => x.state === 'done').length;
    this.setData({
      // 只展示到“当前开放周”为止，后面的周不提前铺
      signWeeks: weeks.slice(0, Math.max(1, weeks.findIndex((x) => x.state === 'open') + 1)),
      signTip: weeks.length
        ? `已签到 ${done} 周 · 走完当周剧情即算签到，不需要另外打卡`
        : '还没有开启的周次'
    });
  },

  refreshStoryLine() {
    const line = story.storyLine();
    const doneCount = line.filter((e) => e.state === 'done').length;
    this.setData({ storyLine: line, storyDone: doneCount, storyTotal: line.length });
    this.refreshSign();
  },

  goStoryEvent(e) {
    const { event, state } = e.currentTarget.dataset;
    if (state === 'locked') {
      wx.showToast({ title: '先走完前一段剧情', icon: 'none' });
      return;
    }
    this.navTo(`/packages/role/pages/dialogue?event=${event}`, '剧情加载中');
  },

  goStoryLineHome() {
    this.setData({ view: 'map', openLetter: null });
    bgm.request('town');
  },

  // ══════════ 主角手帐 ══════════
  setJournalTab(e) {
    this.setData({ journalTab: e.currentTarget.dataset.tab });
  },

  pickHero(e) {
    const id = e.currentTarget.dataset.id;
    const label = this.data.heroes.find((h) => h.id === id).label;
    // 换形象保留昵称，并同步回本机档案（合并写入，别把学号/姓名抹掉，否则下次同步后端会失败）
    const nick = (app.globalData.player && app.globalData.player.nick) || '旅人';
    app.globalData.player = { id, label, nick, heroId: id };
    try {
      const prev = wx.getStorageSync('qiguang_profile_v1') || {};
      wx.setStorageSync('qiguang_profile_v1', Object.assign({}, prev, { id, no: Number(label.replace(/\D/g, '')) || 1, nick, since: Date.now() }));
    } catch (err) { /* storage 失败不影响本次体验 */ }
    this.refreshProfile();
    wx.showToast({ title: `已选择${label}`, icon: 'none' });
  },

  // 点居民名片 → 羁绊详情（点数、四级进度、一起经历过的事）
  openBond(e) {
    const id = e.currentTarget.dataset.id;
    this.navTo('/pages/bond/bond?id=' + id, '羁绊手记');
  },

  goResident(e) {
    this.navTo(`/packages/scene/pages/scene?id=${e.currentTarget.dataset.place}`);
  },

  goPlace(e) {
    const place = e.currentTarget.dataset.place;
    this.navTo(`/packages/scene/pages/scene?id=${place || 'home'}`);
  },

  goTower() {
    this.navTo('/packages/tower/pages/tower', '塔门暂时推不开');
  },

  // ══════════ 星光回响墙 ══════════
  openLetter(e) {
    const letter = this.data.letters[e.currentTarget.dataset.index];
    this.setData({ openLetter: letter });
    // F-5 读信：取服务端正文 + 标已读（未读数才会随阅读减少）
    const id = letter && letter.serverId;
    // 本地定稿来信没有服务端 id，不能再用本地短码请求 /letters/:id 造成 404。
    if (!id || !api.BASE_URL) return;
    api.ensureAuth()
      .then(() => api.get('/letters/' + id))
      .then((d) => {
        if (!d) return;
        const body = d.body || d.content || d.text;
        if (body) this.setData({ 'openLetter.text': body });
      })
      .catch(() => { /* 保持列表摘要 */ });
    api.ensureAuth()
      .then(() => api.put('/letters/' + id, { read: true }))
      .catch(() => { /* 下次打开再标 */ });
  },

  closeLetter() {
    this.setData({ openLetter: null });
  }
});
