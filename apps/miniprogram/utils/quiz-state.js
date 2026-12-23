// 星塔试炼 · 答题规则与记录（对齐客户两次需求确认口径，2026-12-02）：
//   1. 暂时不允许重答（B9）：每道题仅有一次作答机会，答对答错均计为已答；
//   2. 同一题不重复推送、一人仅一次（C10）；过期不可补答（C8，服务端拦截）；
//   3. 星星按答对计数：答完该星全部塔内题（当前 13 道）即计为本星试炼完成，
//      答对数进学习记录与报表；二期 NPC 题（每星 7 道）入库后升级为「全部完成
//      且答对 16/20 才判定通过」（交付包 Qiguang_Tower_Release_V1）；
//   4. 断点续答：每题作答立即落库，中途退出后再次进入自动跳过已答题；
//   5. 羁绊奖励只在「本星首次全部作答完成」时发放一次（防刷题）；
//   6. 记录仅存本机 + 服务端同步，呈现给学生个人（不做班级统计）。
const KEY = 'qiguang_quiz_state_v2';

// 塔内题每星题数（交付包 V1：TOWER_CONTENT_ONLY 阶段 13 道/星；
// NPC 题入库后改 20，并通过判定改为答对 ≥16）
const TOWER_PER_STAR = 13;

function load() {
  let s = null;
  try { s = wx.getStorageSync(KEY); } catch (e) { s = null; }
  return s && typeof s === 'object' && s.answers ? s : { answers: {}, stars: {}, log: [] };
}

function save(s) {
  try { wx.setStorageSync(KEY, s); } catch (e) { /* 存储失败不阻断 */ }
}

function doneCount(s) {
  s = s || load();
  return Object.keys(s.stars).length;
}

// D5：答对星数（该星至少答对一题），与服务端 score_service._solved_stars 同口径；
// 原 solvedCount 别名实为 doneCount（完成数），命名反义已纠正，调用方按语义选 doneCount / correctStarCount。
function correctStarCount(s) {
  s = s || load();
  const terms = {};
  Object.keys(s.answers).forEach((q) => {
    const a = s.answers[q];
    if (a && a.correct) terms[a.term] = true;
  });
  return Object.keys(terms).length;
}

// D4：已完成整星试炼的 term 集合（doneAt 标记），供塔身/手帐/徽章读取真实进度，
// 替代 app.globalData.litStars 硬编码 demo 常量；远程进度经 syncFromRemote 补齐 doneAt。
// 题库与服务器记录的 term 为两位编号（'01'…'14'），塔身/地图按 slug 比对，此处统一映射为 slug。
const TERM_SLUGS = ['01_self_awareness','02_emotion_management','03_stress_coping','04_interpersonal_communication',
  '05_values_and_meaning','06_learning_and_growth','07_career_development','08_positive_psychology',
  '09_mind_body_health','10_critical_thinking','11_social_responsibility','12_creativity_and_aesthetics',
  '13_adversity_and_resilience','14_integration_and_action'];
function doneSlugs() {
  return Object.keys(load().stars).map((k) => (/^\d{2}$/.test(k) ? TERM_SLUGS[parseInt(k, 10) - 1] : k)).filter(Boolean);
}

// 记录一次作答（每题仅一次；重复调用不覆盖首次结果，与服务端 DUP 拦截一致）
// 返回 { firstAnswered, starFirstDone, totalDone }
function recordAnswer(term, qId, correct, name) {
  const s = load();
  if (!qId || s.answers[qId]) return { firstAnswered: false, starFirstDone: false, totalDone: doneCount(s) };
  s.answers[qId] = { term, correct: !!correct, at: Date.now() };
  s.log.unshift({ term, qId, name: name || '', correct: !!correct, at: Date.now() });
  if (s.log.length > 60) s.log.length = 60;   // 日记只留最近 60 条
  // 该星塔内题全部作答 → 标记本星试炼完成（星星按答对计数：完成＝答完全部题）
  const answeredN = Object.keys(s.answers).filter((k) => s.answers[k].term === term).length;
  let starFirstDone = false;
  if (answeredN >= TOWER_PER_STAR && !(s.stars[term] && s.stars[term].doneAt)) {
    s.stars[term] = { doneAt: Date.now() };
    starFirstDone = true;
  }
  save(s);
  return { firstAnswered: true, starFirstDone, totalDone: doneCount(s) };
}

// 星进度：answered/correct 已作答与答对数，allAnswered 是否全部答完
function starProgress(term, total) {
  total = total || TOWER_PER_STAR;
  const s = load();
  const rows = Object.keys(s.answers).filter((k) => s.answers[k].term === term);
  const correct = rows.filter((k) => s.answers[k].correct).length;
  const allAnswered = !!(s.stars[term] && s.stars[term].doneAt) || rows.length >= total;
  return { answered: rows.length, correct, total, allAnswered };
}

// 该星已作答的题目 id 集合（供题库过滤，实现断点续答）
function answeredQids(term) {
  const s = load();
  return new Set(Object.keys(s.answers).filter((k) => s.answers[k].term === term));
}

// 兼容旧调用（tower.js 详情卡）：该星是否已全部作答完成
function isSolved(term) {
  return starProgress(term).allAnswered;
}

// F-6：从服务端拉答题记录，把远程作答合并进本地（换设备/清缓存后进度不归零）。
// 服务端记录为按题粒度（qId + correct），与本地 v2 模型一致。
function syncFromRemote() {
  const api = require('./api.js');
  if (!api.BASE_URL || typeof wx === 'undefined' || !wx.request) return Promise.resolve(false);
  return api.ensureAuth()
    .then(() => api.get('/quiz/records/mine'))
    .then((d) => {
      const rows = Array.isArray(d) ? d : (d && (d.list || d.items)) || [];
      if (!rows.length) return api.get('/progress/mine');
      return { quizRecords: rows };
    })
    .then((d) => {
      if (!d) return false;
      const s = load();
      let touched = false;
      (d.quizRecords || []).forEach((r) => {
        const qId = String(r.qId || r.q_id || '');
        const term = String(r.term_id || r.termId || r.term || '');
        if (!qId || !term || s.answers[qId]) return;   // 本地已有以本地为准
        s.answers[qId] = { term, correct: !!(r.correct === true || r.passed === true), at: Date.now() };
        touched = true;
      });
      // 远程记录补齐各星完成标记
      Object.keys(s.answers).forEach((qId) => {
        const a = s.answers[qId];
        const answeredN = Object.keys(s.answers).filter((k) => s.answers[k].term === a.term).length;
        if (answeredN >= TOWER_PER_STAR && !(s.stars[a.term] && s.stars[a.term].doneAt)) {
          s.stars[a.term] = { doneAt: Date.now() };
          touched = true;
        }
      });
      if (touched) { save(s); }
      return touched;
    })
    .catch(() => false);
}

// 学习日记（时间倒序），供手帐「我的学习记录」呈现
function diary() {
  return load().log;
}

module.exports = { syncFromRemote, load, recordAnswer, starProgress, answeredQids, isSolved, doneCount, correctStarCount, doneSlugs, diary, TOWER_PER_STAR };
