// 场景内页：一处建筑 = 一张外景图 + 世界观介绍 + 在场居民 + 功能入口
const { SCENES, NOTICES, MOODS, ECHO_BOARD } = require('./scene-data.js');
const QUOTES = require('../../../mock/story/quotes.js');
const solarTerms = require('../../../utils/solar-terms.js');
const termCard = require('../../../utils/term-card.js');
const npc = require('../../../utils/npc.js');
const story = require('../../../utils/story-state.js');
const scoreMod = require('../../../utils/score.js');
const bond = require('../../../utils/bond.js');
const quizState = require('../../../utils/quiz-state.js');
const nav = require('../../../utils/nav.js');
const api = require('../../../utils/api.js');
const adaptive = require('../../../utils/adaptive.js');
const bgm = require('../../../utils/bgm.js');
const UI = require('../../../utils/ui-assets.js');
const hd = require('../../../utils/hd.js');

Page({
  data: {
    ui: UI,
    scene: null,
    residents: [],
    bg: '',
    bgList: [],
    storyEntries: [],
    nextHint: null,
    navTop: 48,
    headPad: 96,
    // ── 沉浸式面板：默认收起，让内景/外景全屏呈现 ──
    panelOpen: false,
    // ── 场景小功能浮层 ──
    feature: null,        // { type: pledge|sit|coffee|notice|board, title }
    pledgeText: '',
    pledgeSaved: null,    // { text, date }
    sitLeft: 0,
    sitDone: false,
    quote: '',
    notices: [],
    boardTasks: [],
    // ── 心绪湖 · 心情回应 ──
    moods: MOODS,
    moodSel: null,
    // ── 新功能弹层（徽章墙/时间胶囊/基板值/微行动打卡/正念） ──
    badges: [], capsuleText: '', capsuleSaved: null, baseline: null,
    yearbook: [], yearbookReady: false,
    checkinText: '', checkinList: [], mindfulLeft: 60, mindfulDone: false,
    // ── 节气手记卡 ──
    term: null,
    termPlayer: null,
    // ── BGM 开关 ──
    bgmOff: false,
    // ── 内景横向长卷 ──
    panorama: false,
    panW: 0,
    panH: 0,
    screenW: 375,
    panHintLeft: false,
    panHintRight: false
  },

  onLoad(options) {
    const scene = SCENES[options.id] || SCENES.traveler;
    this.sceneId = scene.id;
    // 多内景轮播：美术在 scene-data 里给场景加 interiorPages: ['id_interior', 'id_interior_2', ...]
    // 未配 interiorPages 的内景场景默认单张 {id}_interior；无内景的场景显示外景单张
    let bgList;
    if (scene.interior) {
      const pages = (scene.interiorPages && scene.interiorPages.length)
        ? scene.interiorPages
        : [`${scene.id}_interior`];
      bgList = pages.map(n => hd.url('scenes/' + n + '.webp') || `/packages/scene/assets/scenes_final/${n}.webp`);
    } else {
      bgList = [hd.url('scenes/' + scene.id + '.webp') || `/packages/scene/assets/scenes_final/${scene.id}.webp`];
    }
    this.setData({
      scene,
      bg: bgList[0],
      bgList,
      residents: npc.residentsOf(scene.id),
      panelOpen: false
    });
    this.layoutNav();
    this.layoutPan();
    this.refreshStory();
  },

  // ── 内景横向长卷：按原图宽高比铺满屏高，多出来的部分靠左右拖动看 ──
  layoutPan() {
    if (!this.data.scene || !this.data.scene.interior) {
      this.setData({ panorama: false });
      return;
    }
    const m = adaptive.metrics();
    const H = m.windowH;
    // 已知宽高比表（交付图的真实像素比），避免 onLoad 时拿不到 naturalSize
    // 已换装为「定稿类」官方内景（1150×862 / 书屋 800×1000 / 回响墙 1280×820）
    const RATIO = {
      home_interior: 1150 / 862,
      traveler_interior: 1150 / 862,
      cafe_interior: 1150 / 862,
      workshop_interior: 1150 / 862,
      bookhouse_interior: 800 / 1000,
      echo_wall: 1122 / 1402
    };
    const key = (this.data.bg.split('/').pop() || '').replace('.webp', '');
    const ratio = RATIO[key] || 4 / 3;
    const panW = Math.max(Math.round(H * ratio), m.screenW);
    this.setData({
      panorama: true,
      panH: H,
      panW,
      panScrollLeft: 0,
      panHintLeft: false,
      panHintRight: panW > m.screenW + 4,
      screenW: m.screenW
    });
  },

  onPanScroll(e) {
    const left = e.detail.scrollLeft || 0;
    const max = Math.max(0, this.data.panW - this.data.screenW);
    const hintLeft = left > 8;
    const hintRight = left < max - 8;
    if (hintLeft !== this.data.panHintLeft || hintRight !== this.data.panHintRight) {
      this.setData({ panHintLeft: hintLeft, panHintRight: hintRight });
    }
  },

  onBgError() {
    // 远程 HD 加载失败（后端未启动/断网）→ 回落包内压缩版，保证不白屏
    const cur = this.data.bg || '';
    const name = cur.split('/').pop();
    const local = '/packages/scene/assets/scenes_final/' + name;
    if (hd.isHd(cur)) {
      this.setData({ bg: local });
      return;
    }
    console.error('[scene] 场景图加载失败:', cur);
  },

  // 顶部/底部安全区：统一走 adaptive（胶囊按钮实测，不依赖 env()）
  layoutNav() {
    const m = adaptive.metrics();
    this.setData({
      navTop: m.headTop,          // 返回键与胶囊顶部对齐
      headPad: m.contentTop,      // 地点名牌从胶囊下方开始
      safeStyle: adaptive.styleVars()
    });
  },

  // 看完一段剧情回到场景时，入口要立刻消失/换下一段 —— 所以 onShow 也要刷
  onShow() {
    if (this.sceneId) this.refreshStory();
    // 每个场景有专属曲（资产库 BGM 01~08/11）；返回世界壳时由 world 页切回
    const SCENE_TRACK = {
      home: 'home', lake: 'lake', bookhouse: 'bookhouse', cafe: 'cafe',
      tower: 'tower', square: 'square', workshop: 'workshop',
      traveler: 'traveler', echo_wall: 'echo'
    };
    bgm.request(SCENE_TRACK[this.sceneId] || 'town');
    this.setData({ bgmOff: bgm.isOff() });
  },

  toggleBgm() {
    this.setData({ bgmOff: bgm.toggle() });
    wx.showToast({ title: bgm.stateText(), icon: 'none', duration: 1200 });
  },

  onHide() {
    if (this._sitTimer) { clearInterval(this._sitTimer); this._sitTimer = null; }
  },

  onUnload() {
    if (this._sitTimer) { clearInterval(this._sitTimer); this._sitTimer = null; }
  },

  refreshStory() {
    // 剧情调度：这里"正在发生的事"由状态机决定（已看过的不再出现，有前置的按前置出现）
    const storyEntries = story.sceneEvents(this.sceneId).map((e) => ({
      label: e.label,
      type: 'navigateTo',
      url: `/packages/role/pages/dialogue?event=${e.event}`
    }));
    // 本场景暂时没有可进入的剧情时，给出"下一段在哪"的预告，不让玩家以为没内容
    const next = storyEntries.length ? null : story.nextEventOf(this.sceneId);
    this.setData({
      storyEntries,
      nextHint: next ? { title: next.title, week: next.week, state: next.stateLabel } : null
    });
  },

  // ══════════ 场景小功能浮层 ══════════
  openFeature(key) {
    if (key === 'pledge') {
      const saved = wx.getStorageSync('pledge_annual') || null;
      this.setData({
        feature: { type: 'pledge', title: '一年之约' },
        pledgeSaved: saved,
        pledgeText: saved ? saved.text : '',
        pledgeScore: saved ? saved.score : 5
      });
    } else if (key === 'sit') {
      this.setData({ feature: { type: 'sit', title: '湖边静坐' }, sitLeft: 60, sitDone: false });
      this._sitTimer = setInterval(() => {
        const left = this.data.sitLeft - 1;
        if (left <= 0) {
          this.finishSit();
        } else {
          this.setData({ sitLeft: left });
        }
      }, 1000);
    } else if (key === 'coffee') {
      const q = QUOTES[Math.floor(Math.random() * QUOTES.length)];
      this.setData({ feature: { type: 'coffee', title: '和星野坐一会儿' }, quote: q });
      if (!story.isEventDone('FEAT_COFFEE_SIT')) {
        story.markEventDone('FEAT_COFFEE_SIT');
        story.addNote('在星光咖啡和星野坐了一会儿');
      }
    } else if (key === 'badges') {
      const got = story.allMarks ? story.allMarks() : {};
      const starN = quizState.doneCount();
      const quizN = quizState ? quizState.correctStarCount() : 0;
      const badges = [
        { icon: '✦', name: '启程纪念章', desc: '完成入场引导', got: true },
        { icon: '★', name: '能力之星 · ' + starN + '/14', desc: '完成整星试炼', got: starN > 0 },
        { icon: '◆', name: '试炼答者', desc: '答对一道星塔题目', got: quizN > 0 },
        { icon: '❋', name: '同行者', desc: '任一居民羁绊达「同行者」', got: Object.keys(got).length > 6 },
        { icon: '✧', name: '微行动家', desc: '累计打卡 7 次', got: (wx.getStorageSync('qiguang_checkin_v1') || []).length >= 7 },
        { icon: '☾', name: '时光旅人', desc: '写下时间胶囊', got: !!wx.getStorageSync('qiguang_capsule_v1') }
      ];
      this.setData({ feature: { type: 'badges', title: '徽章墙' }, badges });
      // 远程模式：校方 2026-11-25 确认稿 4.2 —— 四级成长徽章（初入小镇/稳步前行/逐光而上/光的旅人）
      // + 十四颗能力星承载分类成果；旧六类三级勋章已取消。读 /badges/mine 的 growth，失败保持本地
      if (api.BASE_URL) {
        api.ensureAuth()
          .then(() => api.get('/badges/mine'))
          .then((d) => {
            if (!d) return;
            const ICONS = ['✦', '★★', '★★★', '✷'];
            const g = d.growth || {};
            let rows = Array.isArray(g.list) && g.list.length
              ? g.list.map((st, i) => ({
                  icon: ICONS[i % ICONS.length],
                  name: st.name || ('成长阶段 ' + st.level),
                  desc: '整体完成度达 ' + Math.round((st.minRatio || 0) * 100) + '% 解锁' + (st.level === g.level ? ' · 当前阶段' : ''),
                  got: st.unlocked != null ? !!st.unlocked : st.level <= (g.level || 1)
                }))
              : (Array.isArray(d) ? d : (d.badges || [])).map((r, i) => ({
                  icon: ICONS[i % ICONS.length],
                  name: r.name || r.title || '徽章',
                  desc: r.desc || r.description || '',
                  got: r.got != null ? !!r.got : !!r.earned
                }));
            if (!rows.length) return;
            this.setData({ badges: rows });
          })
          .catch(() => { /* 保持本地徽章估算 */ });
      }
    } else if (key === 'capsule') {
      const saved = wx.getStorageSync('qiguang_capsule_v1') || null;
      this.setData({ feature: { type: 'capsule', title: '时间胶囊' }, capsuleSaved: saved, capsuleText: saved ? saved.text : '' });
      // 远程模式：回看服务端封存的胶囊（跨设备）；失败保持本地
      if (api.BASE_URL) {
        api.ensureAuth()
          .then(() => api.get('/capsule'))
          .then((d) => {
            const row = Array.isArray(d) ? d[d.length - 1] : d;
            if (!row) return;
            const rec = {
              text: row.content || row.text || '',
              date: row.saved_at || row.savedAt || row.created_at || '',
              openAt: row.open_at || row.openAt || (row.openable ? '已可打开' : '一年后再打开')
            };
            if (rec.text) this.setData({ capsuleSaved: rec, capsuleText: rec.text });
          })
          .catch(() => { /* 保持本地胶囊 */ });
      }
    } else if (key === 'baseline') {
      // 基板值：星数 30% + 剧情 40% + 作业 30% 同口径，仅本人可见
      const score = scoreMod.compute();
      this.setData({ feature: { type: 'baseline', title: '我的基板值' }, baseline: score });
    } else if (key === 'yearbook') {
      // HERO 年度成长手札（S-H-07）：平时展示本年足迹预告，学年结束由服务端生成完整版
      const starN = quizState.doneCount();
      const done = Object.keys((story.get && story.get('events_done')) || {}).length;
      const capsule = wx.getStorageSync('qiguang_capsule_v1');
      const pledge = wx.getStorageSync('pledge_annual');
      this.setData({
        feature: { type: 'yearbook', title: 'HERO 年度成长手札' },
        yearbookReady: false,
        yearbook: [
          { label: '已完成整星试炼', value: starN + ' / 14' },
          { label: '走完的剧情', value: done + ' 段' },
          { label: '一年之约', value: pledge ? '已写下 · ' + pledge.date : '还没写' },
          { label: '时间胶囊', value: capsule ? '已封存 · ' + capsule.date : '还没封存' }
        ]
      });
      // 远程模式：学年结束 /api/yearbook 生成后覆盖预告
      if (api.BASE_URL) {
        api.ensureAuth()
          .then(() => api.get('/yearbook'))
          .then((d) => {
            if (!d) return;
            let rows = [];
            if (Array.isArray(d)) rows = d;
            else if (d && (d.list || d.items)) rows = d.list || d.items;
            else if (d && d.stats) {
              // 后端年册返回 {stats:{键:值}}：映射成展示行（自审补齐，此前远程年册一直空）
              const LABELS = { stars: '知识试炼已答对星', starTotal: '能力星总数', segmentsDone: '完成剧情段', weeksDone: '完成周数', quizAnswered: '答题次数', quizCorrect: '答对次数', hwSubmitted: '提交作业', hwApproved: '通过作业', checkins: '微行动打卡', echoPublished: '上墙回响', totalScore: '平时分' };
              rows = Object.keys(d.stats).map((k) => ({ label: LABELS[k] || k, value: d.stats[k] }));
            }
            // O1 修复：统计值为 0 时不得被 falsy 吞成空串（年册预告空白根因）
            const items = rows.map((r) => ({ label: r.label || r.title || '', value: r.value != null ? r.value : (r.text || '') }));
            if (items.length) this.setData({ yearbook: items, yearbookReady: d.ready !== false });
          })
          .catch(() => { /* 保持本地足迹预告 */ });
      }
    } else if (key === 'checkin') {
      this.setData({ feature: { type: 'checkin', title: '微行动打卡' }, checkinText: '', checkinList: (wx.getStorageSync('qiguang_checkin_v1') || []).slice().reverse().slice(0, 12) });
    } else if (key === 'mindful') {
      this.setData({ feature: { type: 'mindful', title: '正念练习' }, mindfulLeft: 60, mindfulDone: false });
      this._mindfulTimer = setInterval(() => {
        const left = this.data.mindfulLeft - 1;
        if (left <= 0) {
          clearInterval(this._mindfulTimer);
          this.setData({ mindfulLeft: 0, mindfulDone: true });
          // F-3 正念练习时长上报（服务端同时计入打卡足迹）
          if (api.BASE_URL) {
            api.ensureAuth()
              .then(() => api.post('/mindful', { seconds: 60, note: '湖边呼吸练习' }))
              .catch(() => { /* 忽略，本地已完成 */ });
          }
        }
        else this.setData({ mindfulLeft: left });
      }, 1000);
    } else if (key === 'moods') {
      this.setData({ feature: { type: 'moods', title: '把心情说给湖听' }, moodSel: null });
    } else if (key === 'term') {
      const player = getApp().globalData.player || { id: 'm01', label: '人生主角' };
      const term = solarTerms.currentTerm(new Date());
      const d = new Date();
      this.setData({
        feature: { type: 'term', title: '节气手记卡' },
        // 按「玩家ID+日期」从诗词/寄语池稳定抽取：不同玩家不同卡，同人当天不跳变
        term: solarTerms.personalize(term, (player.id || 'guest') + '|' + d.getFullYear() + '-' + (d.getMonth() + 1) + '-' + d.getDate()),
        termPlayer: {
          nickname: player.nick || (player.label || '旅人').replace('主角', '人生主角'),
          avatar: (player.heroId || player.id) ? '/assets/heroes/hero_' + (player.heroId || player.id) + '_avatar_travel_v3.jpg' : '',
          date: d.getFullYear() + ' 年 ' + (d.getMonth() + 1) + ' 月 ' + d.getDate() + ' 日'
        },
        // 远程成品卡（后端渲染器合成）：默认空，异步取到后切换显示
        termRemoteUrl: ''
      });
      // 远程优先：取到就展示新版高清卡；失败回退 Canvas 兜底
      api.ensureAuth()
        .then(() => api.get('/solar-terms/today'))
        .then((data) => {
          if (!this.data.feature || this.data.feature.type !== 'term') return;
          if (data && data.cardImageUrl && String(data.cardImageUrl).indexOf('fallback:') !== 0) {
            const url = String(data.cardImageUrl);
            const full = url.indexOf('http') === 0 ? url : api.BASE_URL.replace('/api','') + url;
            this.setData({ termRemoteUrl: full, term: Object.assign({}, this.data.term, data.term || {}) });
            return;
          }
          api.post('/solar-terms/claim-today')
            .then((c) => {
              if (c && c.cardImageUrl && String(c.cardImageUrl).indexOf('fallback:') !== 0) {
                const url = String(c.cardImageUrl);
                const full = url.indexOf('http') === 0 ? url : api.BASE_URL.replace('/api','') + url;
                this.setData({ termRemoteUrl: full, term: Object.assign({}, this.data.term, c.term || {}) });
              }
            })
            .catch(() => { /* 保持 Canvas 兜底 */ });
        })
        .catch(() => { /* 后端不可达：Canvas 兜底 */ });
      // Canvas 兜底绘制立即启动（远程图没就绪前先显示它）
      setTimeout(() => this.drawTermCard(), 200);
    } else if (key === 'echo') {
      // 回响信箱：本地缓存先显示，服务端投稿状态到达后覆盖（F-4 全链路）
      let mine = null;
      try { mine = wx.getStorageSync('qiguang_echo_my_v1') || null; } catch (e) { /* 忽略 */ }
      this.setData({
        feature: { type: 'echo', title: '回响信箱' },
        echoBoard: ECHO_BOARD,
        echoText: '',
        echoMine: mine
      });
      if (api.BASE_URL) {
        api.ensureAuth()
          .then(() => api.get('/echo/mine'))
          .then((d) => {
            const row = Array.isArray(d) ? d[0] : (d && (d.list || d.items || d.echoes) ? (d.list || d.items || d.echoes)[0] : d);
            if (!row) return;
            const rec = {
              text: row.text || (mine && mine.text) || '',
              date: (row.created_at || row.createdAt || (mine && mine.date) || ''),
              status: row.status || 'draft',
              statusLabel: row.statusLabel || row.status_label || '仅自己可见',
              serverId: row.id || (mine && mine.serverId)
            };
            try { wx.setStorageSync('qiguang_echo_my_v1', rec); } catch (e) { /* 忽略 */ }
            this.setData({ echoMine: rec });
          })
          .catch(() => { /* 保持本地显示 */ });
      }
    } else if (key === 'notice') {
      this.setData({ feature: { type: 'notice', title: '广场公告栏' }, notices: NOTICES });
    } else if (key === 'board') {
      // 任务板：当前周各剧情段的完成情况（随剧情推进实时变化）
      const tasks = story.weekBoard();
      this.setData({
        feature: { type: 'board', title: '本周任务板' },
        boardTasks: tasks,
        boardAllDone: tasks.length === 0
      });
      // F-7：每周限时任务与倒计时（服务端下发，失效时间以服务端为准；本地任务板作兜底）
      if (api.BASE_URL) {
        api.ensureAuth()
          .then(() => api.get('/weekly-tasks'))
          .then((d) => {
            if (!d) return;
            const items = Array.isArray(d) ? d : (d.list || d.tasks || d.items || []);
            if (!items.length) return;
            const mapped = items.map((w) => ({
              name: w.title || w.name || '本周任务',
              desc: w.desc || w.description || '',
              done: w.done === true || w.completed === true,
              percent: w.percent != null ? w.percent : (w.done ? 100 : 0),
              leftText: (w.deadline || w.expire_at || w.endsAt) ? ('截止 ' + (w.deadline || w.expire_at || w.endsAt)) : ''
            }));
            this.setData({ weeklyTasks: mapped });
          })
          .catch(() => { /* 保持本地任务板 */ });
      }
    }
  },

  // 一年之约：保存到本地，并写进手帐体感
  onPledgeInput(e) {
    this.setData({ pledgeText: e.detail.value });
  },

  savePledge() {
    const text = (this.data.pledgeText || '').trim();
    if (!text) {
      wx.showToast({ title: '先写点什么吧', icon: 'none' });
      return;
    }
    const d = new Date();
    const date = d.getFullYear() + '.' + (d.getMonth() + 1) + '.' + d.getDate();
    const saved = { text, date, score: this.data.pledgeScore == null ? 5 : this.data.pledgeScore };
    wx.setStorageSync('pledge_annual', saved);
    story.addNote('写下了一年之约：' + (text.length > 12 ? text.slice(0, 12) + '…' : text));
    this.setData({ pledgeSaved: saved });
    wx.showToast({ title: '已收进成长手帐', icon: 'none' });
    // 远程模式（第三批）：同步到 /profile/goal（一年之约 + 自评 0-10，服务端保留历史版本）
    if (api.BASE_URL) {
      api.ensureAuth()
        .then(() => api.put('/profile/goal', { text: saved.text, selfScore: saved.score, savedAt: saved.date }))
        .catch(() => { /* 上报失败保留本地，下次保存覆盖 */ });
    }
  },

  // 一年之约 · 0-10 起点自评（S-A-04）
  onPledgeScore(e) {
    this.setData({ pledgeScore: Number(e.detail.value) });
  },

  // 时间胶囊（S-H-05）
  onCapsuleInput(e) { this.setData({ capsuleText: e.detail.value }); },
  saveCapsule() {
    const text = (this.data.capsuleText || '').trim();
    if (!text) { wx.showToast({ title: '给未来的自己写句话吧', icon: 'none' }); return; }
    const d = new Date();
    const rec = { text, date: d.getFullYear() + '.' + (d.getMonth() + 1) + '.' + d.getDate(), openAt: (d.getFullYear() + 1) + ' 年再打开' };
    wx.setStorageSync('qiguang_capsule_v1', rec);
    story.addNote('封存了一枚时间胶囊');
    this.setData({ capsuleSaved: rec });
    wx.showToast({ title: '已封存 ✓', icon: 'none' });
    // 远程模式（第三批）：胶囊封存上报 POST /capsule，服务端到期回看
    if (api.BASE_URL) {
      api.ensureAuth()
        .then(() => api.post('/capsule', { text: rec.text, savedAt: rec.date }))
        .catch(() => { /* 上报失败保留本地，下次封存覆盖 */ });
    }
  },

  // 微行动打卡（S-E-05/06）
  onCheckinInput(e) { this.setData({ checkinText: e.detail.value }); },
  saveCheckin() {
    const text = (this.data.checkinText || '').trim();
    if (!text) { wx.showToast({ title: '写下今天的小行动', icon: 'none' }); return; }
    const all = wx.getStorageSync('qiguang_checkin_v1') || [];
    const d = new Date();
    const rec = { text: text.slice(0, 60), date: d.getFullYear() + '.' + (d.getMonth() + 1) + '.' + d.getDate(), at: Date.now() };
    all.push(rec);
    wx.setStorageSync('qiguang_checkin_v1', all.slice(-200));
    story.addNote('微行动打卡：' + text.slice(0, 20));
    bond.addBond('azhe', 2);
    this.setData({ checkinList: all.slice().reverse().slice(0, 12), checkinText: '' });
    wx.showToast({ title: '打卡成功 ✓', icon: 'none' });
    // F-2 打卡上报服务端（换设备不丢，教师端可见参与度）
    if (api.BASE_URL) {
      api.ensureAuth()
        .then(() => Promise.all([
          api.post('/checkins', { text: rec.text }),
          // 羁绊同步：extra.npcId 是后端加羁绊的开关（checkin 类型每次 +1）
          api.post('/events', { type: 'checkin', refId: 'checkin_' + rec.date, extra: { npcId: 'azhe' } })
        ]))
        .catch(() => { /* 本地已留底，网络恢复后下次打卡不影响 */ });
    }
  },

  stopMindful() { if (this._mindfulTimer) { clearInterval(this._mindfulTimer); this._mindfulTimer = null; } },



  // ── 回响信箱：写下 → 待老师举荐 → （正式版）管理员上架 ──
  onEchoInput(e) {
    this.setData({ echoText: e.detail.value });
  },

  submitEcho() {
    const text = (this.data.echoText || '').trim();
    if (!text) {
      wx.showToast({ title: '先把心里那句话写下来', icon: 'none' });
      return;
    }
    const d = new Date();
    const mine = {
      text,
      date: d.getFullYear() + '.' + (d.getMonth() + 1) + '.' + d.getDate(),
      status: 'draft',
      statusLabel: '仅自己可见',
      applying: false
    };
    try { wx.setStorageSync('qiguang_echo_my_v1', mine); } catch (e) { /* 忽略 */ }
    story.addNote('往回响信箱投了一句心里话');
    this.setData({ echoMine: mine, echoText: '' });
    wx.showToast({ title: '已投进信箱', icon: 'none', duration: 2000 });
    // F-4 投稿上报：POST /echo → draft（默认仅自己可见），之后可申请公开
    if (!api.BASE_URL) return;
    api.ensureAuth()
      .then(() => api.post('/echo', { text }))
      .then((d2) => {
        const rec = Object.assign({}, mine, {
          serverId: d2 && (d2.id || (d2.echo && d2.echo.id)),
          status: (d2 && d2.status) || 'draft',
          statusLabel: (d2 && d2.statusLabel) || '仅自己可见'
        });
        try { wx.setStorageSync('qiguang_echo_my_v1', rec); } catch (e) { /* 忽略 */ }
        this.setData({ echoMine: rec });
      })
      .catch(() => { /* 本地已留底 */ });
  },

  // F-4 申请公开：状态 → pending_teacher（待教师推荐）
  applyEcho() {
    const mine = this.data.echoMine;
    if (!mine || !mine.serverId || mine.applying) return;
    this.setData({ echoMine: Object.assign({}, mine, { applying: true }) });
    api.ensureAuth()
      .then(() => api.post('/echo/' + mine.serverId + '/apply'))
      .then((d) => {
        const rec = Object.assign({}, mine, {
          applying: false,
          status: (d && d.status) || 'pending_teacher',
          statusLabel: (d && d.statusLabel) || '待教师推荐'
        });
        try { wx.setStorageSync('qiguang_echo_my_v1', rec); } catch (e) { /* 忽略 */ }
        this.setData({ echoMine: rec });
        wx.showToast({ title: '已申请公开，等老师推荐', icon: 'none' });
      })
      .catch(() => {
        this.setData({ echoMine: Object.assign({}, mine, { applying: false }) });
        wx.showToast({ title: '申请没发出去，稍后再试', icon: 'none' });
      });
  },

  // F-4 撤回已公开的回响
  withdrawEcho() {
    const mine = this.data.echoMine;
    if (!mine || !mine.serverId) return;
    api.ensureAuth()
      .then(() => api.post('/echo/' + mine.serverId + '/withdraw'))
      .then((d) => {
        const rec = Object.assign({}, mine, {
          status: (d && d.status) || 'draft',
          statusLabel: (d && d.statusLabel) || '仅自己可见'
        });
        try { wx.setStorageSync('qiguang_echo_my_v1', rec); } catch (e) { /* 忽略 */ }
        this.setData({ echoMine: rec });
        wx.showToast({ title: '已撤回', icon: 'none' });
      })
      .catch(() => wx.showToast({ title: '撤回没成功，稍后再试', icon: 'none' }));
  },

  // 湖边静坐：60 秒呼吸练习
  finishSit() {
    if (this._sitTimer) { clearInterval(this._sitTimer); this._sitTimer = null; }
    if (!this.data.sitDone) {
      story.addNote('在心绪湖边静坐了一分钟');
    }
    this.setData({ sitDone: true, sitLeft: 0 });
  },

  drawQuote() {
    const q = QUOTES[Math.floor(Math.random() * QUOTES.length)];
    this.setData({ quote: q });
  },

  // 心绪湖：选择心情，湖面以光色与话语回应
  onMoodTap(e) {
    const key = e.currentTarget.dataset.key;
    const mood = MOODS.find((m) => m.key === key);
    if (!mood) return;
    this.setData({ moodSel: mood });
    if (!story.isEventDone('MOOD_' + key)) {
      story.markEventDone('MOOD_' + key);
      story.addNote('在心绪湖，看见了「' + mood.label + '」的样子');
    }
    // F-1 情绪上报（仅本人可见，教师端接口不返回该数据——需求 K4 边界）
    if (api.BASE_URL) {
      api.ensureAuth()
        .then(() => api.post('/xuhu/moods', { moodKey: key }))
        .catch(() => { /* 上报失败不阻断湖面回应，本地记录已留 */ });
    }
  },

  // ══════════ 节气手记卡（Canvas 生成 + 存相册 + 点卡放大）═══════════
  drawTermCard() {
    const query = wx.createSelectorQuery().in(this);
    query.select('#termCard').fields({ node: true, size: true }).exec((res) => {
      if (!res || !res[0] || !res[0].node) return;
      this._cardCanvas = res[0].node;
      // 绘制完成后生成临时文件：点卡片调起原生大图预览（双指缩放）
      termCard.paint(res[0].node, res[0].width, res[0].height, this.data.term, this.data.termPlayer, () => {
        termCard.toTempFile(this._cardCanvas, (p) => { this._cardTemp = p; });
      });
    });
  },

  // 点卡片 → 微信原生图片预览
  previewTermCard() {
    if (!this._cardTemp) {
      wx.showToast({ title: '卡片生成中，稍候再点', icon: 'none' });
      return;
    }
    wx.previewImage({ urls: [this._cardTemp] });
  },

  // 点远程成品卡：预览服务端高清大图（双指缩放、长按保存）
  previewRemoteCard() {
    if (!this.data.termRemoteUrl) return;
    wx.previewImage({ urls: [this.data.termRemoteUrl] });
  },

  // 远程图加载失败 → 回退 Canvas 兜底
  onRemoteCardError() {
    this.setData({ termRemoteUrl: '' });
    setTimeout(() => this.drawTermCard(), 100);
  },

  saveTermCard() {
    // 屏上展示的若是后端成品卡（新版高清卡面），保存的必须也是它，避免"看新版存旧版"
    if (this.data.termRemoteUrl) { termCard.saveUrl(this.data.termRemoteUrl); return; }
    termCard.save(this._cardCanvas);
  },

  closeFeature() {
    if (this._sitTimer) { clearInterval(this._sitTimer); this._sitTimer = null; }
    this.setData({ feature: null });
  },

  noop() {},

  togglePanel() {
    this.setData({ panelOpen: !this.data.panelOpen });
  },

  goBack() {
    // 与 dialogue/tower 一致：优先原路返回（保留地图滑动位置），栈空才重建世界壳
    wx.navigateBack({
      fail: () => wx.reLaunch({ url: '/packages/map/pages/world/world?view=map' })
    });
  },

  goEntry(e) {
    const { type, url } = e.currentTarget.dataset;
    if (type === 'feature') {
      this.openFeature(e.currentTarget.dataset.feature);
    } else if (type === 'talk') {
      this.startTalk();
    } else if (type === 'home') {
      // 回到世界壳的对应视图（手帐/回响墙）
      wx.reLaunch({ url: '/packages/map/pages/world/world?view=' + (e.currentTarget.dataset.view || 'map') });
    } else if (type === 'navigateTo') {
      nav.navTo(url, this.data.scene.name);
    } else {
      // 未排期的功能：手帐风占位
      wx.showModal({
        title: this.data.scene.name,
        content: '「' + e.currentTarget.dataset.label + '」还在准备中，素材到位后开放～',
        showCancel: false,
        confirmText: '好的'
      });
    }
  },

  // 与镇民对话（动态路由）：本场景第一个未完成的周剧情段；全完成时提示而非重复
  startTalk() {
    const ev = story.talkEntryFor(this.sceneId) || story.lastDoneInScene(this.sceneId);
    if (ev) {
      nav.navTo('/packages/role/pages/dialogue?event=' + ev, '剧情加载中');
      return;
    }
    wx.showModal({
      title: this.data.scene.name,
      content: '这里的近况都聊过了。下一段故事在镇上别处等你——去看看「正在发生的事」吧。',
      showCancel: false,
      confirmText: '好的'
    });
  },

  goDialogue(e) {
    // 点居民头像：同样走动态剧情路由（不再写死 EVT_W01）
    this.startTalk();
  }
});
