// ═══════════════════════════════════════════════════════════════
// 十四星塔 · 星塔试炼（答题）题库接口
// ═══════════════════════════════════════════════════════════════
//
// 【老师导入题目】只需修改下方 QUIZ_BANK 和 QUIZ_META：
//
//   1. 把题目按以下格式追加到 QUIZ_BANK 数组（term 对应星星编号 01~14）：
//      {
//        term: '01',              // 所属能力星编号（01 自我认知 … 14 整合与行动）
//        question: '题目文本？',
//        options: ['选项A', '选项B', '选项C', '选项D'],
//        answer: 1,               // 正确答案的下标（从 0 开始）
//        explain: '答对后的鼓励语 / 解析'
//      }
//
//   2. 导入完成后把 QUIZ_META.open 改为 true，学生即可在塔内答题。
//      open: false 时塔内显示「题目录入中」，入口保留但不开放作答。
//
// 【后端对接（可选）】老师后台就绪后，把 QUIZ_API 填成真实接口地址：
//   GET  {QUIZ_API}  →  { open: true, questions: [同上格式] }
//   拉取成功会覆盖本地 QUIZ_BANK；失败时自动回退本地题库，不影响体验。
//   答题结果上报：POST {QUIZ_API}/submit  body: { openId, term, picked, correct }
//
const QUIZ_BANK = [
  // ── 示例题（老师可直接替换；open=false 时学生看不到） ──
  {
    term: '01',
    question: '（示例）看清"一次表现"和"全部的我"，下面哪种说法更接近自我认知？',
    options: ['一次考砸说明我什么都不行', '一次考砸只是一次没考好', '我永远不可能进步'],
    answer: 1,
    explain: '一次表现只是枝叶上的一片叶，树还是那棵树。'
  }
];

const QUIZ_META = {
  midtermOpen: false, // 期中定时题库考核开关：老师到期中节点改为 true 并下发题库
  open: false,          // ← 老师导入题目并核对后，改为 true 开放答题
  title: '星塔试炼',
  version: 1,
  api: ''               // 后端题库接口地址，留空则只用本地 QUIZ_BANK
};

function localBank() {
  return { open: QUIZ_META.open, questions: QUIZ_BANK, source: 'local' };
}

// 远程题库优先，失败回退本地（demo 沙盒里通常走本地）
// 三条路：QUIZ_META.api 手工指定接口（老入口）→ utils/api.js 走 /quiz/bank?type=tower（联调主路）→ 本地题库兜底
function load() {
  return new Promise((resolve) => {
    const local = localBank();
    if (typeof wx === 'undefined' || !wx.request) { resolve(local); return; }
    if (QUIZ_META.api) {
      wx.request({
        url: QUIZ_META.api,
        method: 'GET',
        timeout: 6000,
        success: (res) => {
          const d = res.data || {};
          if (Array.isArray(d.questions)) resolve({ open: !!d.open, questions: d.questions, source: 'remote' });
          else resolve(local);
        },
        fail: () => resolve(local)
      });
      return;
    }
    const api = require('../../utils/api.js');
    if (!api.BASE_URL) { resolve(local); return; }
    api.ensureAuth()
      .then(() => api.get('/quiz/bank?type=tower'))
      .then((d) => {
        if (d && Array.isArray(d.questions) && d.questions.length) {
          resolve({ open: d.open !== false, questions: d.questions, source: 'remote' });
        } else resolve(local);
      })
      .catch(() => resolve(local));
  });
}

module.exports = { QUIZ_META, QUIZ_BANK, load };
