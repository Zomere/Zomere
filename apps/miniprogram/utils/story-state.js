// 栖光镇 · 故事状态机（XM-1 垂直切片引入）
// 共享事实表 + 姿态 + 余波小字 + 事件完成标记（补看的依据），wx storage 持久化。
// 关系变化不弹数值、不评判对错，只在 UI 边缘用一句体感描述（echo note）。
const KEY = 'qiguang_story_state_v1';

const DEFAULTS = {
  // ── XM-1 共享事实表（垂直切片 §1.2）──
  you_skipped_xiaoman_W05: true,   // 前置：玩家自己漏了小满一次（主线固定发生）
  ayou_arrived: false,             // 阿柚是否已到镇
  xm_pre_invite_intervene: 'none', // none / stopped / seen_silent
  xm_skipped_ayou: true,           // 小满最终是否漏了阿柚
  xm_confront_choice: '',          // confront_public/private/side_xiaoman/stay_out/helped_fix
  ayou_knows_truth: false,         // 阿柚是否知道自己被故意漏
  xm_confessed: false,             // 小满是否主动向阿柚坦白
  xm_healed_stage: 0,              // 0 未处理 / 1 冷处理中 / 2 开始谈 / 3 和解但有疤 / 4 悬置
  bond_xiaoman: 18,                // 小满羁绊（数值在后台，不展示）
  bond_xingye: 14,
  bond_xiaoman_pose: '亲近·距离',  // 姿态标签（初始按主稿）
  bond_xingye_pose: '亲近·距离',
  xm_a4_talked: false,             // A-4 湖边身世门是否触发
  xm_a4_choice: '',                // afraid / liked / temporary
  events_done: {},                 // { EVT_XX: true } —— 已看过的剧情（补看/调度依据）
  notes: []                        // 余波体感小字（最新在前，最多 6 条）
};

let state = null;

function load() {
  if (state) return state;
  try {
    state = Object.assign({}, DEFAULTS, wx.getStorageSync(KEY) || {});
  } catch (e) {
    state = Object.assign({}, DEFAULTS);
  }
  if (!state.events_done) state.events_done = {};
  if (!state.notes) state.notes = [];
  return state;
}

function save() {
  try { wx.setStorageSync(KEY, state); } catch (e) { /* 存储失败不阻断剧情 */ }
}

function get(field) {
  return load()[field];
}

function set(field, value) {
  const s = load();
  s[field] = value;
  save();
  return s;
}

function poseOf(npcId) {
  return get('bond_' + npcId + '_pose');
}

function setPose(npcId, pose) {
  set('bond_' + npcId + '_pose', pose);
}

// 余波体感小字：一句、不评判、出现在 UI 边缘
function addNote(text) {
  const s = load();
  if (s.notes.indexOf(text) >= 0) return;
  s.notes.unshift(text);
  s.notes = s.notes.slice(0, 6);
  save();
}

function markEventDone(eventId, npcIds) {
  const s = load();
  const first = !s.events_done[eventId];
  s.events_done[eventId] = true;
  save();
  // 剧情进度上报（方案A）：首次完成时 POST /events，服务端累计羁绊/积分/主线进度；
  // 只在远程模式触发，失败静默（不阻断剧情，下次进度刷新由 /progress/mine 对账）。
  // npcIds：本段剧情涉及的角色短码（已转后端 npc_id），extra.npcId/npcIds 是后端加羁绊的开关
  if (first && typeof wx !== 'undefined' && wx.request) {
    try {
      const api = require('./api.js');
      if (api.BASE_URL) {
        const ids = Array.isArray(npcIds) ? npcIds.filter(Boolean) : [];
        const extra = ids.length ? { npcId: ids[0], npcIds: ids } : {};
        api.ensureAuth()
          .then(() => api.post('/events', { type: 'story', refId: eventId, extra: extra }))
          .catch(() => {});
      }
    } catch (e) { /* 上报失败不影响本地剧情状态 */ }
  }
}

function isEventDone(eventId) {
  return !!load().events_done[eventId];
}

// ── 条件求值：cond 支持
//   { field, eq } / { field, neq } / { field, min } / { field, max }
//   { all: [cond...] } / { any: [cond...] } / { not: cond }
function readPath(field) {
  const s = load();
  if (!field) return undefined;
  if (field.indexOf('.') < 0) return s[field];
  return field.split('.').reduce((o, k) => (o == null ? undefined : o[k]), s);
}

function evalCond(cond) {
  if (!cond) return true;
  if (cond.all) return cond.all.every(evalCond);
  if (cond.any) return cond.any.some(evalCond);
  if (cond.not) return !evalCond(cond.not);
  const v = readPath(cond.field);
  if ('eq' in cond) return v === cond.eq;
  if ('neq' in cond) return v !== cond.neq;
  if ('min' in cond && !(typeof v === 'number' && v >= cond.min)) return false;
  if ('max' in cond && !(typeof v === 'number' && v <= cond.max)) return false;
  return true;
}

// 姿态变化统一入口：只改后台数值与姿态标签，UI 不弹数值
function shiftBond(npcId, delta, newPose) {
  const s = load();
  const key = 'bond_' + npcId;
  s[key] = (typeof s[key] === 'number' ? s[key] : 0) + delta;
  if (newPose) s[key + '_pose'] = newPose;
  save();
}

// ── 52 周全量剧情（V2.3 定稿）调度 ──
// YEAR_EVENTS: mock/story/events_year.js 自动生成（237 段）
// 推进规则：按周顺序；周内按段顺序（W52 特序 S03→S01→S02→S04→S05）；
//           当前段 = 全局顺序里第一个未完成段，之前的全部完成才开放。
const EVENTS_META = require('../mock/story/events.js');

const SCENE_PLACE = {
  traveler: '旅人中心',
  square: '主角广场',
  cafe: '星光咖啡',
  workshop: '行动工坊',
  lake: '心绪湖',
  bookhouse: '传灯书屋',
  home: '主角之家',
  echo_wall: '回响墙'
};

// W52 三路线定稿播放顺序（READ_FIRST §四）：先选路线，再公共对话→七封信→尾声
const SEG_ORDER_OVERRIDE = { W52: ['S03', 'S01', 'S02', 'S04', 'S05'] };

const YEAR_IDS = Object.keys(require('../mock/story/events_year.js')).sort((a, b) => {
  const [wa, sa] = a.split('.'); const [wb, sb] = b.split('.');
  const d = parseInt(wa.slice(1), 10) - parseInt(wb.slice(1), 10);
  if (d !== 0) return d;
  const oa = SEG_ORDER_OVERRIDE[wa] || [];
  const ob = SEG_ORDER_OVERRIDE[wb] || [];
  const ia = oa.length ? oa.indexOf(sa) : parseInt(sa.slice(1), 10);
  const ib = ob.length ? ob.indexOf(sb) : parseInt(sb.slice(1), 10);
  return ia - ib;
});

// 各场景当前可玩的剧情入口（scene 内页按此渲染"正在发生的事"）
// ── XM-1 垂直切片：名单上被划掉的名字（番外线，与 52 周主线并存）──
const SCENE_EVENTS = [
  { scene: 'square',    event: 'EVT_XM1_P',    label: '花圃边的小满（番外 · W05 前置）', cond: { not: { field: 'events_done.EVT_XM1_P', eq: true } } },
  { scene: 'cafe',      event: 'EVT_XM1_P2',   label: '星野随口的一句话（番外 · W05 夜）', cond: { all: [{ field: 'events_done.EVT_XM1_P', eq: true }, { not: { field: 'events_done.EVT_XM1_P2', eq: true } }] } },
  { scene: 'cafe',      event: 'EVT_XM1_A',    label: '柜台后的陌生女孩（番外 · W07）', cond: { all: [{ field: 'events_done.EVT_XM1_P', eq: true }, { not: { field: 'events_done.EVT_XM1_A', eq: true } }] } },
  { scene: 'workshop',  event: 'EVT_XM1_A3',   label: '工坊门口的水果袋（番外 · W07）', cond: { all: [{ field: 'events_done.EVT_XM1_A', eq: true }, { not: { field: 'events_done.EVT_XM1_A3', eq: true } }] } },
  { scene: 'workshop',  event: 'EVT_XM1_B',    label: '试灯夜之前（番外 · W08-W10）', cond: { all: [{ field: 'events_done.EVT_XM1_A3', eq: true }, { not: { field: 'events_done.EVT_XM1_B', eq: true } }] } },
  { scene: 'cafe',      event: 'EVT_XM1_E',    label: '两周后，星野擦着杯子（番外 · W12）', cond: { all: [{ field: 'events_done.EVT_XM1_B', eq: true }, { not: { field: 'events_done.EVT_XM1_E', eq: true } }] } },
  { scene: 'square',    event: 'EVT_XM1_F',    label: '镇口送别阿柚（番外 · W15）', cond: { all: [{ field: 'events_done.EVT_XM1_E', eq: true }, { not: { field: 'events_done.EVT_XM1_F', eq: true } }] } },
  { scene: 'traveler',  event: 'EVT_XM1_SAFE', label: '和阿达坐一会儿（番外 · 安全锚）', cond: { field: 'events_done.EVT_XM1_B', eq: true } }
];

function sceneEvents(sceneId) {
  const legacy = SCENE_EVENTS
    .filter((e) => e.scene === sceneId && evalCond(e.cond))
    .map((e) => ({ label: e.label, type: 'navigateTo', url: '/packages/role/pages/dialogue?event=' + e.event }));
  // 52 周主线：本场景中"当前开放"的段
  const s = load();
  const done = s.events_done || {};
  const openIdx = YEAR_IDS.findIndex((id) => !done[id]);
  const year = [];
  if (openIdx >= 0) {
    const id = YEAR_IDS[openIdx];
    const meta = EVENTS_META[id];
    if (meta && meta.location === sceneId) {
      year.push({ label: meta.title, type: 'navigateTo', url: '/packages/role/pages/dialogue?event=' + id });
    }
  }
  return year.concat(legacy);
}

// ── 故事线总表：首页"故事线"用 ──
// 52 周主线按全局顺序列出；XM-1 番外在末尾单独一组
// state: done=已完成（可补看）/ open=现在可以进入 / locked=前置未走完
function yearLine() {
  const done = load().events_done || {};
  const openIdx = YEAR_IDS.findIndex((id) => !done[id]);
  return YEAR_IDS.map((id, i) => {
    const meta = EVENTS_META[id];
    let st = 'locked';
    if (done[id]) st = 'done';
    else if (i === openIdx) st = 'open';
    return {
      id,
      title: meta.title,
      week: meta.week,
      place: SCENE_PLACE[meta.location] || '',
      sceneId: meta.location,
      state: st,
      stateLabel: st === 'done' ? '已完成 · 可重温' : (st === 'open' ? '现在可以进入' : '按顺序推进解锁')
    };
  });
}

function xm1Line() {
  const done = load().events_done || {};
  const ORDER = ['EVT_XM1_P', 'EVT_XM1_P2', 'EVT_XM1_A', 'EVT_XM1_A3', 'EVT_XM1_B', 'EVT_XM1_E', 'EVT_XM1_F', 'EVT_XM1_SAFE'];
  return ORDER.filter((id) => EVENTS_META[id]).map((id) => {
    const meta = EVENTS_META[id];
    const entry = SCENE_EVENTS.find((e) => e.event === id);
    let st = 'locked';
    if (done[id]) st = 'done';
    else if (entry && evalCond(entry.cond)) st = 'open';
    return {
      id,
      title: meta.title,
      week: meta.week || '',
      place: SCENE_PLACE[entry ? entry.scene : ''] || '',
      sceneId: entry ? entry.scene : 'traveler',
      state: st,
      stateLabel: st === 'done' ? '已完成 · 可重温' : (st === 'open' ? '现在可以进入' : '前置未完成'),
      side: true
    };
  });
}

function storyLine() {
  return yearLine().concat(xm1Line());
}

// 该场景下一段还没走的剧情（用于场景页无剧情时的"下一段"提示）
function nextEventOf(sceneId) {
  const s = storyLine().find((e) => e.sceneId === sceneId && e.state !== 'done');
  return s || null;
}

// ── 场景 NPC 对话 / 任务板（V2.3 全量剧本的动态路由）──
// 与镇民对话：返回本场景第一个未完成的周剧情段（走完自动推进到下一段）；
// 本场景全部完成时返回 null，由调用方给出"都聊过了"提示。
function talkEntryFor(sceneId) {
  const done = load().events_done || {};
  for (let i = 0; i < YEAR_IDS.length; i++) {
    const id = YEAR_IDS[i];
    if (EVENTS_META[id].location === sceneId && !done[id]) return id;
  }
  return null;
}

// 本场景最近一段已完成的周剧情（重温用；从未走过则 null）
function lastDoneInScene(sceneId) {
  const done = load().events_done || {};
  for (let i = YEAR_IDS.length - 1; i >= 0; i--) {
    const id = YEAR_IDS[i];
    if (EVENTS_META[id].location === sceneId && done[id]) return id;
  }
  return null;
}

// 行动工坊任务板：当前周各剧情段的完成情况（按段顺序）
function weekBoard() {
  const done = load().events_done || {};
  const openIdx = YEAR_IDS.findIndex((id) => !done[id]);
  if (openIdx < 0) return [];
  const wk = YEAR_IDS[openIdx].split('.')[0];
  return YEAR_IDS
    .filter((id) => id.split('.')[0] === wk)
    .map((id) => ({ label: EVENTS_META[id].title, done: !!done[id] }));
}

// 手帐 · 镇上居民页顶部：最近一条体感 + 关键人物姿态
function journalDigest() {
  const s = load();
  return {
    latestNote: s.notes[0] || '',
    xiaomanPose: s.bond_xiaoman_pose,
    xiaomanBond: s.bond_xiaoman
  };
}

module.exports = {
  get, set, poseOf, setPose, addNote, markEventDone, isEventDone,
  evalCond, shiftBond, sceneEvents, journalDigest, storyLine, nextEventOf,
  talkEntryFor, lastDoneInScene, weekBoard
};
