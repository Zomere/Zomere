// 老师端发布的作业（demo 用本地 mock；接后端后由老师端接口下发同构数据）
// 数据约定（老师端 → 学生端）：
//   { id, title, desc, term, due, status }
//     term  关联的能力星编号（'01'~'14'，可空＝通用作业）
//     due   截止时间字符串
//     status 老师侧状态：published（已发布）/ closed（已截止）
// 学生提交记录存本机 qiguang_hw_submit_v1：{ [hwId]: { text, at, review: 'pending'|'approved'|'rejected', note } }
// 提交后进入「待老师审核」，老师端人工审核后回写 review——前端只呈现，不做自动判分。
const ASSIGNMENTS = [
  {
    id: 'hw_w07',
    title: '写给一周后的自己',
    desc: '这一周你在栖光镇经历了什么？写 3~5 句话给一周后的自己，说说你想守住的一件小事。',
    term: '01',
    due: '本周末',
    status: 'published'
  },
  {
    id: 'hw_stress',
    title: '我的减压小实验',
    desc: '试一次你在「压力应对」课里学到的方法（比如先照顾好土和水），记录：做了什么、前后感受差多少。',
    term: '03',
    due: '下周四',
    status: 'published'
  },
  {
    id: 'hw_values',
    title: '我的罗盘时刻',
    desc: '最近一次"走得慢但方向是对的"的经历。描述当时的选择，以及它和你的价值观有什么关系。',
    term: '05',
    due: '两周内',
    status: 'published'
  }
];

const SUBMIT_KEY = 'qiguang_hw_submit_v1';

function submissions() {
  let s = null;
  try { s = wx.getStorageSync(SUBMIT_KEY); } catch (e) { s = null; }
  return s && typeof s === 'object' ? s : {};
}

// 学生提交（文本），进入待审核
// 图片作业（B5 整改）：远程模式下先走「预签名地址 → wx.uploadFile 上传 → 只回传 fileUrl」，
// 上传失败或纯本地模式仍存本地临时路径（联调期兜底，教师端本地批阅不受影响）。
function submit(hwId, text, image, cb) {
  const all = submissions();
  const api = require('../utils/api.js');
  const save = (img) => {
    const rec = {
      text: String(text || '').slice(0, 300),
      image: img || '',
      at: Date.now(),
      review: 'pending',
      note: ''
    };
    all[hwId] = rec;
    try { wx.setStorageSync(SUBMIT_KEY, all); } catch (e) { /* 忽略 */ }
    // 远程模式：提交上报 POST /assignments/:id/submit（文字必传，图片传 fileUrl 列表）
    if (api.BASE_URL) {
      api.ensureAuth()
        .then(() => api.post('/assignments/' + hwId + '/submit', { text: rec.text, imageUrls: img ? [img] : [] }))
        .catch(() => { /* 上报失败保留本地记录，下次提交覆盖 */ });
    }
    if (cb) cb(rec);
    return rec;
  };
  if (!image) return save('');
  if (!api.BASE_URL) return save(image);   // 纯本地模式：保持原行为
  api.ensureAuth()
    .then(() => api.post('/upload/presign', { filename: 'hw_' + hwId + '_' + Date.now() + '.jpg', scene: 'assignment' }))
    .then((d) => new Promise((resolve, reject) => {
      wx.uploadFile({
        url: d.upload_url,
        filePath: image,
        name: d.file_key || 'file',
        success: () => resolve(d.file_url),
        fail: reject
      });
    }))
    .then((fileUrl) => save(fileUrl))
    .catch(() => save(image));   // 上传失败回退本地临时路径
  return null;
}

// 老师审核结果回写（demo 里由后端/老师端触发；本地保留接口）
function review(hwId, review, note) {
  const all = submissions();
  if (!all[hwId]) return null;
  all[hwId].review = review;
  all[hwId].note = note || '';
  try { wx.setStorageSync(SUBMIT_KEY, all); } catch (e) { /* 忽略 */ }
  return all[hwId];
}

const REVIEW_LABEL = { pending: '待老师审核', approved: '老师已通过', rejected: '老师退回，可修改再交' };

// 手帐呈现视图：作业列表 + 我的提交状态
// 远程模式：同步先回本地视图（界面不空转），随后拉 /assignments + /assignments/mine，
// 成功后用服务端数据回调 cb（教师端发布的真实作业 + 审核状态）；失败保持本地视图。
function view(cb) {
  const localView = localViewOf();
  const api = require('../utils/api.js');
  if (api.BASE_URL && typeof wx !== 'undefined' && wx.request && typeof cb === 'function') {
    api.ensureAuth()
      .then(() => Promise.all([api.get('/assignments'), api.get('/assignments/mine')]))
      .then(([list, mine]) => {
        // 服务端契约为 {list/items, total, ...} 对象（也兼容纯数组），
        // 只认 Array.isArray 会把对象判空，导致手帐"老师的作业"恒空（D2）。
        const asArray = (r) => (Array.isArray(r) ? r
          : (r && Array.isArray(r.list) ? r.list
            : (r && Array.isArray(r.items) ? r.items : [])));
        const sub = {};
        asArray(mine).forEach((m) => {
          const id = m.assignment_id || m.assignmentId || m.hwId || m.id;
          if (id) sub[id] = m;
        });
        const remote = asArray(list).map((a) => {
          const m = sub[a.id] || {};
          const rawStatus = String(m.status || m.review || '');
          const reviewStatuses = ['pending', 'approved', 'rejected'];
          const hasSubmission = m.submitted != null
            ? !!m.submitted
            : reviewStatuses.indexOf(rawStatus) >= 0 || !!m.text || !!((m.image_urls && m.image_urls.length) || m.image);
          // pending_submit / overdue 是“尚未提交”，不能当成已提交审核状态。
          const review = reviewStatuses.indexOf(rawStatus) >= 0 ? rawStatus : (hasSubmission ? 'pending' : '');
          return {
            id: a.id, title: a.title || '', desc: a.desc || '', term: a.term || '', due: a.due || '',
            status: a.status || 'published',
            submitted: hasSubmission,
            myText: m.text || '',
            image: (m.image_urls && m.image_urls[0]) || m.image || '',
            text: m.text || '',
            review,
            reviewLabel: review ? (REVIEW_LABEL[review] || review) : (m.overdue ? '已截止未提交' : '未提交'),
            score: m.score != null ? m.score : null,
            grade: m.grade || ''
          };
        });
        // 远端成功但列表为空时也要回传空列表，避免继续展示本地演示作业。
        cb(remote);
      })
      .catch(() => { /* 拉取失败保持本地视图 */ });
  }
  return localView;
}

function localViewOf() {
  const mine = submissions();
  return ASSIGNMENTS.map((a) => ({
    ...a,
    submitted: !!mine[a.id],
    myText: mine[a.id] ? mine[a.id].text : '',
    image: mine[a.id] ? (mine[a.id].image || '') : '',
    text: mine[a.id] ? (mine[a.id].text || '') : '',
    review: mine[a.id] ? mine[a.id].review : '',
    reviewLabel: mine[a.id] ? (REVIEW_LABEL[mine[a.id].review] || '') : '未提交'
  }));
}

module.exports = { ASSIGNMENTS, submit, review, view, REVIEW_LABEL };
