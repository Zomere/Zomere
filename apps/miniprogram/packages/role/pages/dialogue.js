// M4 NPC 对话引擎 v3（W-004 + W-006 + XM-1 垂直切片）
// 支持：8 位 NPC 表情 / 旁白与系统提示 / 生活选项分支
// 新增：条件节点（if/else）、状态赋值（set/bond/pose）、余波体感小字（whisper）、
//       隐藏选项（选项带 if）、事件完成标记（补看/调度依据）、温和提示可延后
// 数据源：mock/story/（锁定定稿原文），量产稿到达整文件替换
const EVENTS = require('../../../mock/story/events.js');
const hd = require('../../../utils/hd.js');
const NODES = {
  EVT_W01: require('../../../mock/story/dialogue_w01.js'),
  EVT_W02: require('../../../mock/story/dialogue_w02.js'),
  EVT_W03: require('../../../mock/story/dialogue_w03.js'),
  EVT_XM1_P: require('../../../mock/story/dialogue_xm1.js').EVT_XM1_P,
  EVT_XM1_P2: require('../../../mock/story/dialogue_xm1.js').EVT_XM1_P2,
  EVT_XM1_A: require('../../../mock/story/dialogue_xm1.js').EVT_XM1_A,
  EVT_XM1_A3: require('../../../mock/story/dialogue_xm1.js').EVT_XM1_A3,
  EVT_XM1_B: require('../../../mock/story/dialogue_xm1.js').EVT_XM1_B,
  EVT_XM1_E: require('../../../mock/story/dialogue_xm1.js').EVT_XM1_E,
  EVT_XM1_F: require('../../../mock/story/dialogue_xm1.js').EVT_XM1_F,
  EVT_XM1_SAFE: require('../../../mock/story/dialogue_xm1.js').EVT_XM1_SAFE
};
const npc = require('../../../utils/npc.js');
const bond = require('../../../utils/bond.js');
const npcQuizTool = require('../../../utils/npc-quiz.js');
const story = require('../../../utils/story-state.js');
const adaptive = require('../../../utils/adaptive.js');
const api = require('../../../utils/api.js');

// 兜底登记表（npc.js 未覆盖的旁白/系统/临时角色）
const FALLBACK = {
  narrator: { name: '', role: '' },
  system: { name: '系统', role: '' },
  whisper: { name: '', role: '' },
  you: { name: '', role: '' },
  // 阿柚：XM-1 临时配角，无永久立绘、不常驻（垂直切片 §1.1）
  ayou: { name: '阿柚', role: '咖啡帮工 · 临时' }
};

const bgm = require('../../../utils/bgm.js');
const UI = require('../../../utils/ui-assets.js');

// 对话情绪曲映射（role 包 6 首）：按节点表情换轨，未命中保持当前曲
const EMOTION_TRACK = {
  happy: 'dlg_joy', surprised: 'dlg_joy', smile: 'dlg_joy',
  sad: 'dlg_sad', cry: 'dlg_sad',
  angry: 'dlg_tense', serious: 'dlg_tense', tense: 'dlg_tense',
  mystery: 'dlg_mystery', shy: 'dlg_romance', blush: 'dlg_romance'
};

function faceOf(speaker, expression) {
  if (!npc.NPCS[speaker]) return '';
  const local = npc.faceOf(speaker, expression);
  // HD 远程优先：清晰立绘/表情存后端 static/hd/npc/，失败由 onFaceError 回落包内
  return hd.url(local.replace('/packages/role/assets/', '')) || local;
}

Page({
  data: {
    ui: UI,
    current: {},
    npcQuiz: null,      // NPC 内嵌情景题（当周有效）
    finished: false,
    pendingChoice: null, // 选项后的 NPC 回应
    npc: null,
    faceSrc: '',
    textDone: true,
    eventTitle: '',
    isWhisper: false,
    endTitle: '',
    endNote: '',
    starFx: false,
    safeStyle: ''
  },

  onLoad(options) {
    bgm.request('dlg_warm');   // 对话开场默认温馨轨，之后按节点表情换轨
    // 顶部/底部安全区（真机 env() 常为 0，用 JS 实测值下发）
    this.setData({ safeStyle: adaptive.styleVars() });
    const weekEngine = require('../story/engine.js');
    let nodes = null;
    if (weekEngine.segOf(options.event)) {
      // 52 周全量剧情（V2.3 定稿）：由紧凑数据动态展开成节点链
      this.eventId = options.event;
      const built = weekEngine.build(this.eventId);
      this.nodes = built.nodes;
      this.setData({ eventTitle: EVENTS[this.eventId].title });
      this.showById(built.entry);
      return;
    }
    this.eventId = EVENTS[options.event] ? options.event : 'EVT_W01';
    this.nodes = NODES[this.eventId] || [];
    const meta = EVENTS[this.eventId];
    this.setData({ eventTitle: meta.title });
    this.showById(meta.entry);
  },

  // ── NPC 内嵌答题：当周有效（3 周），同一题只推一次，答过不再打扰 ──
  maybeQuiz(node) {
    const q = npcQuizTool.quizAtNode(this.eventId, node.node_id);
    if (!q) return;
    npcQuizTool.markPushed(q.id);
    if (q.answered || q.expired) return;
    this.setData({ npcQuiz: { ...q, picked: null, result: null } });
  },

  pickNpcQuiz(e) {
    const idx = Number(e.currentTarget.dataset.idx);
    const q = this.data.npcQuiz;
    if (!q || q.result) return;
    this.setData({ 'npcQuiz.picked': idx });
  },

  submitNpcQuiz() {
    const q = this.data.npcQuiz;
    if (!q || q.picked == null || q.result) return;
    const r = npcQuizTool.answer(q.id, q.picked);
    if (!r.ok) {
      this.setData({ npcQuiz: null });
      wx.showToast({ title: r.reason === 'expired' ? '这道题已经过期了' : '这题已经答过', icon: 'none' });
      return;
    }
    // 答对计入能力星（C9 口径）：给对应 NPC 加羁绊，作为星数评分的辅助记录
    if (r.correct) {
      bond.addBond(q.npc, 4);
      // 同步服务端羁绊累计（extra.npcId 是后端加羁绊的开关），失败静默
      if (api.BASE_URL) {
        api.ensureAuth()
          .then(() => api.post('/events', { type: 'dialogue', refId: 'npc_' + q.id, extra: { npcId: q.npc } }))
          .catch(() => {});
      }
    }
    this.setData({
      'npcQuiz.result': { correct: r.correct, explain: r.explain, answer: q.answer }
    });
  },

  closeNpcQuiz() {
    this.setData({ npcQuiz: null });
  },

  // 条件跳转：节点 if 不满足时走 else（无 else 则沿 next 链继续找）
  showById(nodeId) {
    let id = nodeId;
    let guard = 0;
    while (id && guard++ < 64) {
      const i = this.nodes.findIndex((n) => n.node_id === id);
      if (i < 0) break;
      const node = this.nodes[i];
      if (node.if && !story.evalCond(node.if)) {
        id = node.else || node.next;
        continue;
      }
      this.show(i);
      return;
    }
    this.setData({ finished: true });
  },

  // 节点上的状态写入：set/bond/pose
  applyEffects(node) {
    (node.set || []).forEach((op) => {
      const kind = op[0];
      if (kind === 'set') story.set(op[1], op[2]);
      else if (kind === 'bond') story.shiftBond(op[1], op[2]);
      else if (kind === 'pose') story.setPose(op[1], op[2]);
    });
    if (node.note) story.addNote(node.note);
  },

  show(i) {
    const node = this.nodes[i];
    if (!node) return;
    const app = getApp();
    const nickname = (app.globalData.player && app.globalData.player.label) || '旅人';
    const npcInfo = npc.NPCS[node.speaker] || FALLBACK[node.speaker] || { name: node.speaker, role: '' };
    const hasFace = !!faceOf(node.speaker, node.expression);
    this.idx = i;
    this.lastNode = node;
    this.applyEffects(node);
    // 情绪配乐：进入对话默认暖曲，后续节点按表情换轨（未命中不切歌）
    const emoTrack = EMOTION_TRACK[node.expression];
    if (emoTrack) bgm.request(emoTrack);
    else if (this._emoApplied !== true) { bgm.request('dlg_warm'); this._emoApplied = true; }
    // 选项按条件过滤（隐藏选项：带 if 的选项只在条件满足时出现）
    const choices = (node.choices || []).filter((c) => !c.if || story.evalCond(c.if));
    const fullText = node.text.replace(/\{\{player_nickname\}\}/g, nickname);
    this.setData({
      finished: false,
      pendingChoice: null,
      isWhisper: node.speaker === 'whisper',
      faceSrc: faceOf(node.speaker, node.expression),
      textDone: false,
      npc: {
        id: node.speaker,
        name: npcInfo.name,
        role: npcInfo.role,
        hasFace,
        avatar: npc.avatarOf(node.speaker),
        // 羁绊一律走 bond 模块（统一上限 100 / 四级等级），不再只对小满、星野生效
        bond: bond.readBond(node.speaker),
        lvName: bond.levelOf(bond.readBond(node.speaker)).name
      },
      current: { ...node, choices, text: fullText, displayText: '' }
    });
    // NPC 对话内嵌答题（教师端 C 类）：走到挂题的节点时，登记推送时间并弹出情境题
    this.maybeQuiz(node);
    this.startTyping(fullText);
  },

  // ── 打字机：台词逐字浮现（点击台词区可跳过），选项与按钮在台词放完后出现 ──
  startTyping(fullText) {
    clearInterval(this._typeTimer);
    if (!fullText) { this.setData({ textDone: true }); return; }
    let pos = 0;
    this._typeTimer = setInterval(() => {
      pos += 2; // 每次 2 字，长台词也不会拖太久
      if (pos >= fullText.length) {
        clearInterval(this._typeTimer);
        this._typeTimer = null;
        this.setData({ 'current.displayText': fullText, textDone: true });
      } else {
        this.setData({ 'current.displayText': fullText.slice(0, pos) });
      }
    }, 30);
  },

  skipTyping() {
    if (this.data.textDone) return;
    clearInterval(this._typeTimer);
    this._typeTimer = null;
    this.setData({ 'current.displayText': this.data.current.text, textDone: true });
  },

  // 点选项 → 展示 NPC 回应，再由回应跳到分支下一节点
  tapChoice(e) {
    const choiceId = e.currentTarget.dataset.id;
    const node = this.data.current;
    const choice = node.choices.find((c) => c.choice_id === choiceId);
    if (!choice) return;
    const app = getApp();
    const nickname = (app.globalData.player && app.globalData.player.label) || '旅人';
    (choice.set || []).forEach((op) => {
      const kind = op[0];
      if (kind === 'set') story.set(op[1], op[2]);
      else if (kind === 'bond') story.shiftBond(op[1], op[2]);
      else if (kind === 'pose') story.setPose(op[1], op[2]);
    });
    this.setData({
      pendingChoice: {
        text: (choice.response || '').replace(/\{\{player_nickname\}\}/g, nickname),
        face: faceOf(node.speaker, choice.response_expression),
        next: choice.next
      }
    });
  },

  continueAfterChoice() {
    const next = this.data.pendingChoice && this.data.pendingChoice.next;
    if (next) this.showById(next);
    else this.finishEvent(); // 选项即收尾（next: null）时不能卡在回应页
  },

  nextNode() {
    if (this.data.finished) return;
    const next = this.data.current.next;
    if (!next) {
      this.finishEvent();
      return;
    }
    this.showById(next);
  },

  finishEvent() {
    clearInterval(this._typeTimer);
    this._typeTimer = null;
    const counted = this.lastNode && this.lastNode.mark_done !== false;
    if (counted) {
      // 从本段剧情台词提取涉及角色（speaker 为后端 npc_id 规范名，直接上报供服务端累计羁绊）。
      // 自审修正：剧情节点是 {speaker, text} 对象而非数组，后端 npc_id 只有 8 位居民，
      // ayou/you=玩家、narrator/whisper/system=旁白系统音，均不计羁绊。
      const VALID = ['ada', 'xiaolin', 'azhe', 'xiaoman', 'nanqiao', 'wenshan', 'xingye', 'zhiyuan'];
      const npcIds = [];
      (this.nodes || []).forEach((nd) => {
        const id = nd && nd.speaker;
        if (VALID.indexOf(id) >= 0 && npcIds.indexOf(id) < 0) npcIds.push(id);
      });
      story.markEventDone(this.eventId, npcIds);
    }
    const digest = story.journalDigest();
    this.setData({
      finished: true,
      pendingChoice: null,
      endNote: digest.latestNote || '',
      endTitle: EVENTS[this.eventId].title,
      // 星光收束动画：星芒从面板中央绽起，收向左上（HUD 星数方向）
      starFx: !!counted
    });
    if (counted) {
      clearTimeout(this._starFxTimer);
      this._starFxTimer = setTimeout(() => this.setData({ starFx: false }), 1700);
    }
  },

  onUnload() {
    clearTimeout(this._starFxTimer);
    clearInterval(this._typeTimer);
  },

  onHide() {
    clearTimeout(this._starFxTimer);
    clearInterval(this._typeTimer);
    // 离开页面（回场景/回镇上）时把没放完的台词补齐，回来不残缺
    if (!this.data.finished && this.data.current && this.data.current.text) {
      this.setData({ 'current.displayText': this.data.current.text, textDone: true });
    }
  },

  // 表情图缺失时兜底：远程 HD 失败先回落包内同表情，再兜底 neutral
  onFaceError() {
    const cur = this.data.faceSrc || '';
    if (hd.isHd(cur)) {
      const local = '/packages/role/assets/' + cur.split('/static/hd/')[1];
      this.setData({ faceSrc: local });
      return;
    }
    const fallback = npc.faceOf(this.data.current.speaker, 'neutral');
    if (fallback && fallback !== cur) this.setData({ faceSrc: fallback });
  },

  goBack() {
    wx.navigateBack({
      fail: () => wx.reLaunch({ url: '/packages/map/pages/world/world?view=map' })
    });
  }
});
