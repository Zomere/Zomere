// NPC 对话内嵌答题（教师端需求 C 类）：
//   · 题目挂在剧情节点上，走到该节点弹出情境选择题（不与星塔试炼混用）
//   · 当周有效：推送后 3 周内（教师端 C8 口径：2~3 周，这里取 3 周）可答，过期不可补答
//   · 同一题只推送一次给学生，不重复统计（C10）
//   · 计入平时分的方式：算作能力星获得条件，最终以星数为评分依据（C9 口径）
//   · 教师端可查看：推送时间、当周状态、是否已答、所选答案、对错、关联剧情（C1~C7）
// 数据存本机，后端接入时把 load/save 换成接口即可。
const KEY = 'qiguang_npc_quiz_v1';
const VALID_DAYS = 21;            // 当周有效 3 周（C8）

// 情境题库：挂在剧情节点上（node = 对话节点的 node_id；后续老师可在后台补录）
const NPC_QUIZ = [
  {
    id: 'npcq_xm_a5',
    event: 'EVT_XM1_A',
    node: 'XM1_A_05',
    npc: 'xiaoman',
    npcName: '小满',
    scene: 'lake',
    topic: '人际沟通',
    question: '小满说"阿柚好像不太想理我"。你手上还拿着自己没做完的事，你会怎么接？',
    options: [
      '先问一句"你俩之间发生什么了？"，听她讲完',
      '说"别想太多，她不至于"，先把事情带过去',
      '说"我自己的事也忙不完"，转身去做自己的',
      '什么也不说，等她自己缓过来'
    ],
    answer: 0,
    explain: '先听她把事情讲完，等于告诉她"你的感受我接住了"。急着安慰或急着走开，都会让她觉得这件事不值得被认真对待。'
  },
  {
    id: 'npcq_xingye_c2',
    event: 'EVT_XM1_E',
    node: 'XM1_E_02',
    npc: 'xingye',
    npcName: '星野',
    scene: 'cafe',
    topic: '情绪管理',
    question: '星野说"我今天其实特别累，可还是先给客人做了咖啡"。你听出了什么？',
    options: [
      '她在抱怨客人太多',
      '她在用照顾别人的方式，绕开自己的累',
      '她只是随口说说，不必在意',
      '她希望你替她做完剩下的活'
    ],
    answer: 1,
    explain: '习惯性照顾别人，有时是在回避照顾自己。听见这一层，比给建议更有用。'
  },
  {
    id: 'npcq_wenshan_b3',
    event: 'EVT_XM1_B',
    node: 'XM1_B_03',
    npc: 'wenshan',
    npcName: '闻山',
    scene: 'bookhouse',
    topic: '价值与意义',
    question: '闻山说"那封信我写了三年都没寄"。你觉得他没寄出去，最可能卡在哪一步？',
    options: [
      '不知道地址怎么写',
      '怕寄出去以后，关系就真的定了形',
      '觉得写信这件事已经过时了',
      '只是想留个借口继续念着'
    ],
    answer: 1,
    explain: '不寄出去，关系就还留着"也许还能变好"的可能。这是很常见的自我保护，值得被理解，也值得被看见。'
  }
];

function load() {
  let s = null;
  try { s = wx.getStorageSync(KEY); } catch (e) { s = null; }
  return s && typeof s === 'object' ? s : {};
}

function save(s) {
  try { wx.setStorageSync(KEY, s); } catch (e) { /* 忽略 */ }
}

const DAY = 86400000;

// 该节点的题（有则返回；已推送过的仍返回，用于显示"已答/已过期"）
function quizAtNode(event, nodeId) {
  const item = NPC_QUIZ.find((q) => q.event === event && q.node === nodeId);
  if (!item) return null;
  const st = load()[item.id];
  const pushedAt = st ? st.pushedAt : Date.now();
  const expired = !st || (Date.now() - pushedAt > VALID_DAYS * DAY);
  return {
    ...item,
    pushedAt,
    answered: !!(st && st.answered),
    picked: st ? st.picked : null,
    correct: st ? !!st.correct : null,
    expired: expired && !(st && st.answered),
    validDays: VALID_DAYS
  };
}

// 首次推送到该节点时登记推送时间（C1 推送时间）
function markPushed(id) {
  const all = load();
  if (!all[id]) {
    all[id] = { pushedAt: Date.now(), answered: false, picked: null, correct: null };
    save(all);
  }
}

// 作答记录（C3/C4；过期不可答 C8）
function answer(id, picked) {
  const all = load();
  const st = all[id];
  const item = NPC_QUIZ.find((q) => q.id === id);
  if (!item) return { ok: false, reason: 'not_found' };
  if (st && st.answered) return { ok: false, reason: 'done', correct: st.correct };
  if (st && Date.now() - st.pushedAt > VALID_DAYS * DAY) return { ok: false, reason: 'expired' };
  const correct = picked === item.answer;
  all[id] = { pushedAt: (st && st.pushedAt) || Date.now(), answered: true, picked, correct, at: Date.now() };
  save(all);
  return { ok: true, correct, explain: item.explain };
}

// 教师端/学生端共用的汇总（C2 有效期、C6 过期未答）
function summary() {
  const all = load();
  return NPC_QUIZ.map((q) => {
    const st = all[q.id];
    const expired = st ? Date.now() - st.pushedAt > VALID_DAYS * DAY : false;
    return {
      id: q.id,
      npcName: q.npcName,
      topic: q.topic,
      pushed: !!st,
      answered: !!(st && st.answered),
      correct: st ? !!st.correct : null,
      expired,
      overdue: !!(st && !st.answered && expired)
    };
  });
}

module.exports = { NPC_QUIZ, VALID_DAYS, quizAtNode, markPushed, answer, summary };
