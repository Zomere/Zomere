// 平时分（学生端个人展示）：星数 30% + 剧情签到 40% + 作业 30%（校方确认口径 E5：334，剧情 4）
// 依据教师端需求确认单 E1~E9 / D13 / D14 / F14：
//   · 只做学生个人展示，不做班级排行与群体统计（E13/E14 校方勾选需要，但需后端数据，先留接口）
//   · 学生端与教师端显示一致 → 同一套 compute()，教师端接后端时复用此口径
const quizState = require('./quiz-state.js');
const story = require('./story-state.js');
const assignments = require('../mock/assignments.js');

const WEIGHTS = { star: 30, sign: 40, hw: 30 }; // 合计 100
const STAR_TOTAL = 14;   // 十四星塔共 14 颗星（每颗对应一次本星试炼）

function weightText() {
  return `星数 ${WEIGHTS.star}% · 剧情签到 ${WEIGHTS.sign}% · 作业 ${WEIGHTS.hw}%`;
}

// 各部分的完成度（0~1）与折算得分
function compute(cb) {
  // ① 星数部分：知识试炼已答对星数 / 14（D5：本地与远程 /scores/mine 同口径）
  const stars = Math.min(quizState.correctStarCount(), STAR_TOTAL);
  const starRatio = stars / STAR_TOTAL;

  // ② 剧情签到：按周完成数 / 应完成周数（当前开放到的周）
  const line = story.storyLine();
  const opened = line.filter((e) => e.state === 'done' || e.state === 'open');
  const doneWeeks = line.filter((e) => e.state === 'done').length;
  const signRatio = opened.length ? doneWeeks / opened.length : 0;

  // ③ 作业：已通过审核 / 已发布作业数（校方口径 A3：待批改不算分，批改通过后计满分）
  const hw = assignments.view();
  const hwTotal = hw.length || 1;
  let hwGot = 0;
  hw.forEach((a) => {
    if (a.review === 'approved') hwGot += 1;
    // pending（待批改）不计分，与后端 /scores/mine 口径一致
  });
  const hwRatio = Math.min(1, hwGot / hwTotal);

  const parts = [
    { key: 'star', label: '能力星', w: WEIGHTS.star, ratio: starRatio, got: Math.round(starRatio * WEIGHTS.star * 10) / 10,
      detail: `知识试炼已答对 ${stars}/${STAR_TOTAL} 星` },
    { key: 'sign', label: '剧情签到', w: WEIGHTS.sign, ratio: signRatio, got: Math.round(signRatio * WEIGHTS.sign * 10) / 10,
      detail: `完成 ${doneWeeks}/${opened.length} 周` },
    { key: 'hw', label: '作业', w: WEIGHTS.hw, ratio: hwRatio, got: Math.round(hwRatio * WEIGHTS.hw * 10) / 10,
      detail: `已通过 ${hw.filter((a) => a.review === 'approved').length}/${hw.length} 次` + (hw.filter((a) => a.review === 'pending').length ? ` · 待批改 ${hw.filter((a) => a.review === 'pending').length} 次` : '') }
  ];
  const total = Math.round(parts.reduce((s, p) => s + p.got, 0) * 10) / 10;
  parts.forEach((p) => { p.percent = Math.round(p.ratio * 100); });
  const local = { total, parts, weightText: weightText() };
  // 远程模式（第二批接入）：本地先算好保证页面即时渲染，随后拉 /scores/mine 用服务端口径覆盖；
  // 服务端字段对不上时保持本地结果，联调时以后端 /docs 实际响应为准微调映射。
  if (typeof wx !== 'undefined' && wx.request && typeof cb === 'function') {
    const api = require('./api.js');
    if (api.BASE_URL) {
      api.ensureAuth()
        .then(() => api.get('/scores/mine'))
        .then((d) => {
          if (!d || d.total == null) return cb(local);
          if (Array.isArray(d.parts) && d.parts.length) return cb({ total: d.total, parts: d.parts, weightText: weightText() });
          // 只有总分时：保留本地维度拆解的展示，总分用服务端口径
          cb(Object.assign({}, local, { total: d.total, fromServer: true }));
        })
        .catch(() => cb(local));
    }
  }
  return local;
}

module.exports = { WEIGHTS, STAR_TOTAL, compute, weightText };
