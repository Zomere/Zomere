// M3 十四星塔 · 塔内场景版（用户定稿 tower_interior_approved_concept）
// 进入即"走进塔内"：金色大厅全屏背景，十四颗能力星沿中央星链自下而上排布，
// 点击任意一颗星弹出纸卡详细介绍。星名采用 UI V3 定稿，禁止自行改名。
const app = getApp();
const adaptive = require('../../../utils/adaptive.js');
const bgm = require('../../../utils/bgm.js');
const bond = require('../../../utils/bond.js');
const quiz = require('../quiz-bank.js');
const quizState = require('../../../utils/quiz-state.js');
const api = require('../../../utils/api.js');
const imgfix = require('../../../utils/imgfix.js');
const UI = require('../../../utils/ui-assets.js');

const STARS = [
  { name: '自我认知', symbol: '枝叶', npc: '小林',
    desc: '看清"一次表现"和"全部的我"的区别。枝叶会生长，也会落叶，但树还是那棵树。' },
  { name: '情绪管理', symbol: '书页', npc: '星野',
    desc: '情绪不是错误，是信使。翻到哪一页都可以读，不必撕掉。' },
  { name: '压力应对', symbol: '新芽', npc: '知远',
    desc: '压力来的时候，先照顾好土和水。新芽不需要一夜长高。' },
  { name: '人际沟通', symbol: '爱心', npc: '星野',
    desc: '把感受说出口，也接住别人说出口的感受。' },
  { name: '价值与意义', symbol: '罗盘', npc: '闻山先生',
    desc: '罗盘不指路，只指方向。走得慢，也可以是对的。' },
  { name: '学习与成长', symbol: '打开的书本', npc: '阿哲',
    desc: '每一次搞砸，都是一页还没读完的书。' },
  { name: '生涯发展', symbol: '帆船', npc: '南乔',
    desc: '船不急着靠岸。风变的时候，学着自己调帆。' },
  { name: '积极心理', symbol: '太阳', npc: '小满',
    desc: '积极不是假装开心，是允许自己不开心。' },
  { name: '身心健康', symbol: '叶片', npc: '小满',
    desc: '身体最先知道你累了。叶子蔫的时候，浇水比加油有用。' },
  { name: '批判性思维', symbol: '天平', npc: '小林',
    desc: '事实放一端，感受放另一端，再慢慢称。' },
  { name: '社会责任', symbol: '握手', npc: '南乔',
    desc: '灯是大家一起点的，也要一起看着它不灭。' },
  { name: '创造与审美', symbol: '调色盘', npc: '知远',
    desc: '不一样的颜色放在一起，才像栖光镇的灯会。' },
  { name: '困境与韧性', symbol: '灯塔', npc: '闻山先生',
    desc: '塔不会被浪推走。它只是站在那里，等天亮。' },
  { name: '整合与行动', symbol: '树木', npc: '阿哲',
    desc: '知道，然后做到。根扎得深，枝叶才伸得远。' }
].map((s, i) => ({ id: String(i + 1).padStart(2, '0'), ...s }));

// 塔内单屏铺满：直接用原画 900×1200（cover 等比铺满屏高），不再做横向虚化延展。
// 坐标为原画百分比，一一对位原画中实际画出的 12 颗六芒星 + 2 颗悬空支链星，
// 按"自下而上点亮"排布：底部大星=01 自我认知，顶阁=12，13/14 为顶阁两侧悬空星。
const POS = [
  { x: 50.0, y: 69, s: 62 }, { x: 50.0, y: 50 },
  { x: 50.0, y: 40 }, { x: 64.4, y: 34 },
  { x: 32.4, y: 35 }, { x: 50.0, y: 31 },
  { x: 64.4, y: 26 }, { x: 32.4, y: 26 },
  { x: 50.0, y: 23 }, { x: 50.0, y: 16 },
  { x: 50.0, y: 9 },  { x: 50.0, y: 3, s: 38 },
  { x: 59.6, y: 12, s: 36 }, { x: 40.4, y: 12, s: 36 }
];

const LABELS = { lit: '试炼完成', current: '进行中', locked: '未解锁' };

Page({
  data: { ui: UI, imgH: {}, stars: [], selected: -1, sel: null, safeStyle: '', bgmOff: false, panW: 0, panH: 0, panScrollLeft: 0, panScrollable: false,
    // 星塔试炼（答题）弹层状态
    quizOpen: false, quizLoading: false, quizReady: false, quizOpenFlag: false,
    quizTotal: 0, quizIndex: 0, quizItem: null, quizPicked: -1, quizResult: null,
    quizDone: false, quizCorrect: 0, quizBonus: null,
    // 选项标 A/B/C/D：WXML 不支持 'ABCD'[index] 这种字符串下标写法（会整包编译失败），
    // 必须用数组按变量取值（WXML 支持），这里全局放一份
    quizKeys: ['A', 'B', 'C', 'D'] },

  onImgFix(e) {
    const d = e.currentTarget.dataset;
    imgfix.apply(this, e, d.sel, d.key);
  },

  onLoad() {
    // 塔内单屏铺满：按屏高等比铺原画（900×1200），超出屏宽的部分可轻拖微调
    const m = adaptive.metrics();
    const panW = Math.max(Math.round(m.windowH * 900 / 1200), m.screenW);
    // 初始滚动到长卷中央：第一眼就是完整原图，左右虚化延展区只有拖动时才会看到
    const panScrollLeft = Math.max(0, Math.round((panW - m.screenW) / 2));
    this.setData({
      safeStyle: adaptive.styleVars(),
      bgmOff: bgm.isOff(),
      panH: m.windowH,
      panW,
      panScrollable: panW > m.screenW + 4
    });
    // scroll-left 在长卷宽度尚未完成布局时会被 scroll-view 忽略（导致停在黑边），
    // 必须等首次渲染完成后再赋值一次（0 → X 的变化才会被应用）
    this._panTarget = panScrollLeft;
  },

  onReady() {
    setTimeout(() => {
      if (this._panTarget != null) {
        this.setData({ panScrollLeft: this._panTarget });
        this._panTarget = null;
      }
    }, 160);
  },

  onShow() {
    this.refresh();
    // 塔内切换到塔主题轨（《栖光镇小曲》），返回镇上由 world 页 onShow 切回
    bgm.request('tower');
    // F-6：服务端答题记录同步（换设备/清缓存后星塔进度不归零）
    quizState.syncFromRemote().then((touched) => { if (touched) this.refresh(); });
  },

  toggleBgm() {
    this.setData({ bgmOff: bgm.toggle() });
  },

  refresh() {
    const lit = quizState.doneSlugs();
    const slugs = ['01_self_awareness','02_emotion_management','03_stress_coping','04_interpersonal_communication',
      '05_values_and_meaning','06_learning_and_growth','07_career_development','08_positive_psychology',
      '09_mind_body_health','10_critical_thinking','11_social_responsibility','12_creativity_and_aesthetics',
      '13_adversity_and_resilience','14_integration_and_action'];
    // 三态：lit=试炼完成；列表中第一颗未完成的为 current（进行中）；其余 locked
    let currentMarked = false;
    const stars = STARS.map((s, i) => {
      const isLit = lit.includes(slugs[i]);
      let state = 'lit';
      if (!isLit) {
        state = currentMarked ? 'locked' : 'current';
        currentMarked = true;
      }
      const p = POS[i];
      return {
        ...s,
        slug: slugs[i],
        isLit,
        state,
        stateLabel: LABELS[state],
        img: `/packages/tower/assets/stars_v3/star_${s.id}_${state}.png`,
        left: p.x,
        top: p.y,
        size: p.s || 46
      };
    });
    const litCount = stars.filter((s) => s.isLit).length;
    this.setData({ stars, litCount, litPercent: Math.round((litCount / 14) * 100) });
  },

  tapStar(e) {
    const idx = Number(e.currentTarget.dataset.index);
    const star = this.data.stars[idx];
    if (!star) return;
    // 轻震动反馈：真机上"点没点中"手上立刻有感觉，不再靠猜
    if (wx.vibrateShort) wx.vibrateShort({ type: 'light', fail: () => {} });
    // 答题规则（客户口径 2026-12：暂时不允许重答）：每题仅一次作答机会；
    // 该星全部塔内题答完＝本星试炼完成，详情卡不再给试炼入口
    const prog = quizState.starProgress(star.id);
    this.setData({
      selected: idx,
      sel: {
        num: `STAR · ${star.id} / 14`,
        name: star.name,
        symbol: star.symbol,
        guardian: star.npc,
        desc: star.desc,
        img: star.img,
        stateLabel: star.stateLabel,
        stateClass: star.state === 'lit' ? 'complete' : star.state,
        quizSolved: prog.allAnswered,
        quizAnswered: prog.answered,
        quizCorrectN: prog.correct,
        showQuiz: !prog.allAnswered,
        quizTerm: star.id
      }
    });
  },

  // 从星星详情进入「本星试炼」：十四道题的唯一路径（term 过滤题库）
  openStarQuiz() {
    const term = this.data.sel && this.data.sel.quizTerm;
    if (!term) return;
    this.setData({ selected: -1, sel: null });
    this.openQuiz(term);
  },

  closeCard() {
    this.setData({ selected: -1, sel: null });
  },

  noop() { /* 挡住卡片冒泡 */ },

  // ══════════ 星塔试炼（答题接口） ══════════
  // term 传星编号（'01'~'14'）＝本星试炼（唯一路径）；不传＝全题库漫游（练习模式）。
  // 学期定时题库考核（S-D-03）：期中节点由老师开放，前端留接口位
  openMidterm() {
    if (!quiz.QUIZ_META.midtermOpen) {
      wx.showModal({
        title: '期中题库考核',
        content: '考核还未开放。期中节点老师开放后，这里会自动出现题目，请在开放期内完成，过期不可补答。',
        showCancel: false,
        confirmText: '好的'
      });
      return;
    }
    this.openQuiz('midterm');
  },

  // 常驻"星塔试炼"按钮入口：wxml bindtap 会把事件对象当首参传入，
  // 必须经此包装转成空串（全塔模式），不能直接绑 openQuiz。
  openMainQuiz() {
    this.openQuiz('');
  },

  openQuiz(term) {
    // 防御：非字符串入参（如误绑事件对象）一律按全塔模式处理
    term = typeof term === 'string' ? term : '';
    this._starFirstDone = false; // 新一次试炼会话：羁绊标记复位（由本题会话内 starFirstDone 重新判定）
    this.setData({ quizOpen: true, quizLoading: true, quizDone: false, quizResult: null, quizBonus: null, quizTerm: term || '' });
    quiz.load().then(({ open, questions, source }) => {
      const all = (questions || []).filter((q) => q && q.question && Array.isArray(q.options) && q.options.length >= 2);
      const qs = term ? all.filter((q) => q.term === term) : all;
      // 断点续答（客户口径：每题仅一次作答机会）：过滤已作答的题，从未答题继续
      const done = term ? quizState.answeredQids(term) : quizState.answeredQids('');
      const qidOf = (q) => String(q.qId || q.id || q.question);
      const left = term ? qs.filter((q) => !done.has(qidOf(q))) : qs;
      const totalN = qs.length || quizState.TOWER_PER_STAR;
      const alreadySolved = term ? left.length === 0 && qs.length > 0 : false;
      this.setData({
        quizLoading: false,
        quizOpenFlag: !!open && left.length > 0 && !alreadySolved,
        quizAlreadySolved: alreadySolved,
        quizAnsweredN: term ? (qs.length - left.length) : 0,
        quizReady: true,
        quizTotal: left.length,
        quizIndex: 0,
        quizItem: open && left.length && !alreadySolved ? this.decorate(left[0], 0) : null,
        quizPicked: -1
      });
      this._bank = open ? left : [];
      this._bankAll = open ? qs : [];
      this._bankSource = source || '';
    });
  },

  decorate(q, i) {
    return {
      ...q,
      no: i + 1,
      starName: (STARS.find((s) => s.id === q.term) || {}).name || '能力星',
      answered: false, right: false
    };
  },

  pickOption(e) {
    const idx = Number(e.currentTarget.dataset.index);
    const { quizItem, quizPicked } = this.data;
    if (!quizItem || quizItem.answered || quizPicked === idx) return;
    // 本地题库：answer 随题下发，前端直接判；
    // 远程题库（服务端防作弊不下发 answer）：先锁选项，等服务端判分后回填对错与解析。
    const localJudge = quizItem.answer != null;
    if (localJudge) {
      const right = idx === quizItem.answer;
      this.setData({
        quizPicked: idx,
        quizItem: { ...quizItem, picked: idx, answered: true, right }
      });
      if (right) this.setData({ quizCorrect: this.data.quizCorrect + 1 });
      // 本地题库：答完立即落库（每题仅一次，断点续答）
      const rec = quizState.recordAnswer(quizItem.term, String(quizItem.qId || quizItem.id || quizItem.question), right, quizItem.starName);
      if (rec.starFirstDone) this._starFirstDone = true;
    } else {
      this.setData({
        quizPicked: idx,
        quizItem: { ...quizItem, picked: idx, answered: true, right: false, judging: true }
      });
    }
    // 答题上报（失败静默）：
    // 服务端题库（有题目 id）→ POST /quiz/answer 由服务端判分计分；
    // 本地题库（无服务端题目 id）→ POST /events 走通用行为上报累计。
    if (!api.BASE_URL) return;
    if (this._bankSource === 'remote' && (quizItem.qId || quizItem.id)) {
      api.post('/quiz/answer', { questionId: quizItem.qId || quizItem.id, picked: idx, term: quizItem.term })
        .then((res) => {
          const right = !!(res && res.correct);
          const patch = {
            judging: false,
            right,
            // 回填正确选项标记与解析（服务端答题后才下发）
            answer: res && res.answer != null ? res.answer : quizItem.answer,
            explain: (res && res.explain) || quizItem.explain || ''
          };
          if (right) this.setData({ quizCorrect: this.data.quizCorrect + 1 });
          this.setData({ quizItem: { ...this.data.quizItem, ...patch } });
          // 远程判分成功才落库（失败不记，下次进入可重新作答该题）
          const rec = quizState.recordAnswer(quizItem.term, String(quizItem.qId || quizItem.id || quizItem.question), right, quizItem.starName);
          if (rec.starFirstDone) this._starFirstDone = true;
        })
        .catch(() => {
          // 判分请求失败：按答错展示（不扣分、不落库——服务端没有该题记录，
          // 下次进入此题仍会出现，避免学生因网络问题永久失去作答机会）
          this.setData({ quizItem: { ...this.data.quizItem, judging: false, right: false } });
        });
    } else {
      api.post('/events', { type: 'quiz', refId: 'tower_' + quizItem.term, extra: { correct: !!(localJudge && quizItem.answer === idx), npcId: '' } })
        .catch(() => {});
    }
  },

  quizNext() {
    const bank = this._bank || [];
    const item = this.data.quizItem;
    if (item && item.judging) return; // 服务端判分中，等回填后再翻题
    const next = this.data.quizIndex + 1;
    if (next < bank.length) {
      this.setData({ quizIndex: next, quizItem: this.decorate(bank[next], next), quizPicked: -1 });
      return;
    }
    // 收官（客户口径 2026-12：暂时不允许重答）：
    // 每题作答时已即时落库（断点续答），收官只做完成判定与羁绊结算；
    // 本星全部塔内题答完＝试炼完成（星星按答对计数，答对数进报表）；
    // 不提供重试入口。NPC 题（每星 7 道）入库后升级为「答对 16/20 判定通过」。
    const correct = this.data.quizCorrect;
    const totalAll = (this._bankAll || bank).length || bank.length;
    const answeredAll = bank.length === 0 || (this.data.quizAnsweredN || 0) + bank.length >= totalAll;
    let bonus = '';
    // 羁绊奖励只在「本星首次全部作答完成」时发一次（recordAnswer 的 starFirstDone，
    // 跨会话也不重复——doneAt 标记落库后不会再触发）
    if (this._starFirstDone) {
      const r = bond.addBond('zhiyuan', 5);
      bonus = r.leveledUp ? `羁绊提升！知远升为「${r.lvName}」` : `知远的羁绊 +5`;
    }
    const bankState = wx.getStorageSync('qiguang_quiz_v1') || { rounds: 0, totalCorrect: 0 };
    wx.setStorageSync('qiguang_quiz_v1', { rounds: bankState.rounds + 1, totalCorrect: bankState.totalCorrect + correct });
    this.setData({
      quizDone: true,
      quizResult: { correct, total: bank.length, passed: answeredAll, percent: Math.round(correct * 100 / Math.max(1, bank.length)), solvedAll: quizState.doneCount() },
      quizBonus: bonus
    });
    this.refresh();
  },

  closeQuiz() {
    this.setData({ quizOpen: false });
  },

  goBack() {
    wx.navigateBack({
      fail: () => wx.reLaunch({ url: '/packages/map/pages/world/world?view=map' })
    });
  }
});
