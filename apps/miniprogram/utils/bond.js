// 羁绊值系统：8 位居民的羁绊成长、四级等级（对齐成长徽章 badge_level_1~4）
// 数据层复用 story-state 的 bond_{id} 存储（对话/剧情已在使用），本模块提供：
//   getBonds()        → 手帐羁绊面板数据（含等级/进度/下一级差值）
//   addBond(id, n)    → 剧情与答题加羁绊，自动判升级
// 后端接入时，只需把 getBonds 的读取换成接口返回，写入换成 addBond 上报。
const npc = require('./npc.js');
const store = require('./story-state.js');

// 四级等级：0-19 初识 · 20-44 熟识 · 45-69 挚友 · 70-100 同行者
const LEVELS = [
  { lv: 1, name: '初识', min: 0, badge: 1 },
  { lv: 2, name: '熟识', min: 20, badge: 2 },
  { lv: 3, name: '挚友', min: 45, badge: 3 },
  { lv: 4, name: '同行者', min: 70, badge: 4 }
];
const MAX = 100;

function levelOf(bond) {
  let cur = LEVELS[0];
  let next = null;
  for (let i = 0; i < LEVELS.length; i++) {
    if (bond >= LEVELS[i].min) cur = LEVELS[i];
    else { next = LEVELS[i]; break; }
  }
  return { ...cur, next };
}

function readBond(id) {
  // story-state.get(field)：与剧情模块同一份存储，保证数值一致；未写入时用档案初值
  const fallback = (npc.NPCS[id] && npc.NPCS[id].bond) || 0;
  const raw = store.get('bond_' + id);
  const v = raw == null ? fallback : Number(raw);
  return Math.max(0, Math.min(MAX, isNaN(v) ? fallback : v));
}

function getBonds() {
  return Object.keys(npc.NPCS).map((id) => {
    const n = npc.NPCS[id];
    const bond = readBond(id);
    const { lv, name, badge, next } = levelOf(bond);
    return {
      id,
      name: n.name,
      role: n.role,
      avatar: npc.avatarOf(id),
      bond,
      percent: Math.round((bond / MAX) * 100),
      lv,
      lvName: name,
      badge,
      nextAt: next ? next.min : MAX,
      nextName: next ? next.name : '',
      toNext: next ? Math.max(0, next.min - bond) : 0
    };
  });
}

// 远程羁绊（第二批接入）：服务端累计的羁绊值优先（对话/答题/打卡事件上报的权威值），
// 拉取成功后与本地 NPC 静态信息合并回调；失败保持本地值。字段映射以后端 /docs 为准微调。
function getBondsRemote(cb) {
  if (typeof wx === 'undefined' || !wx.request || typeof cb !== 'function') return;
  const api = require('./api.js');
  if (!api.BASE_URL) return;
  const locals = getBonds();
  const byId = {};
  locals.forEach((b) => { byId[b.id] = b; });
  api.ensureAuth()
    .then(() => api.get('/bonds/mine'))
    .then((d) => {
      const rows = Array.isArray(d) ? d : (d && d.bonds) || [];
      const merged = locals.map((b) => {
        const row = rows.find((r) => r.npcId === b.id || r.npc_id === b.id || r.id === b.id);
        if (!row || row.value == null || row.bond == null) return b;
        const remote = Math.max(0, Math.min(MAX, Number(row.value != null ? row.value : row.bond)));
        // 服务端羁绊由 /events(extra.npcId) 逐笔累计，历史本地值尚未入库；
        // 取两者较大值：既不被服务端 0 清空本地存量，服务端追上后自然成为展示值
        const v = Math.max(remote, b.bond || 0);
        const { lv, name, badge, next } = levelOf(v);
        return Object.assign({}, b, {
          bond: v,
          percent: Math.round((v / MAX) * 100),
          lv, lvName: name, badge,
          nextAt: next ? next.min : MAX,
          nextName: next ? next.name : '',
          toNext: next ? Math.max(0, next.min - v) : 0
        });
      });
      if (merged.length) cb(merged);
    })
    .catch(() => {});
}

// 加羁绊：delta 可为负；返回 { bond, before, leveledUp, lvName }
function addBond(id, delta) {
  const before = readBond(id);
  const bond = Math.max(0, Math.min(MAX, before + Number(delta || 0)));
  store.set('bond_' + id, bond);
  const lb = levelOf(before);
  const la = levelOf(bond);
  return {
    id,
    before,
    bond,
    leveledUp: la.lv > lb.lv,
    lv: la.lv,
    lvName: la.name,
    toNext: la.next ? Math.max(0, la.next.min - bond) : 0
  };
}

module.exports = { LEVELS, MAX, levelOf, getBonds, getBondsRemote, addBond, readBond };
