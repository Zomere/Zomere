// ═══════════════════════════════════════════════════════════════
// 后端接口统一请求层（方案 A · 2026-11-23）
//
// 设计原则：**请求失败一律回退本地，绝不阻塞体验**。
// - BASE_URL 为空 → 纯本地模式（与原 demo 行为完全一致）；
// - BASE_URL 非空 → 远程优先，失败/超时自动回退本地 mock；
// - token 存 storage（qiguang_token_v1），过期自动重新注册/登录。
//
// 对应接口契约：docs/后端/栖光镇后端接口说明文档.md（V1.2）
// ═══════════════════════════════════════════════════════════════

// F-10：环境区分——开发用本机后端，发布切线上服务器，不再靠手改一处硬编码。
// 切换方式：app.globalData.env 或编译条件；默认 dev。
// 上线前只需确认 RELEASE_BASE_URL 指向学校服务器真实域名（必须是 https 且已备案）。
const DEV_BASE_URL = 'https://afb97c1.r50.cpolar.top/api'; // cpolar 服务隧道 website→8000（真机开发版用；免费域重启会变，变了同步改这里与 .env PUBLIC_BASE_URL）
const DEVTOOLS_BASE_URL = 'http://127.0.0.1:8000/api'; // 模拟器与后端同机直连：不依赖隧道，域名怎么变都不影响模拟器
const RELEASE_BASE_URL = 'https://api.example.edu.cn/api'; // TODO: 上线前换成学校服务器真实地址
let _baseUrl = '';
function resolveBaseUrl() {
  if (_baseUrl) return _baseUrl;
  let release = false;
  let devtools = false;
  try {
    const envs = (typeof wx !== 'undefined' && wx.getAccountInfoSync) ? wx.getAccountInfoSync() : null;
    // 体验版/正式版用线上地址；开发版用本机
    release = !!(envs && envs.miniProgram && envs.miniProgram.envVersion !== 'develop');
  } catch (e) { /* 取不到就按开发版 */ }
  try {
    const sys = (typeof wx !== 'undefined') ? (wx.getDeviceInfoSync ? wx.getDeviceInfoSync() : wx.getSystemInfoSync()) : null;
    devtools = !!(sys && sys.platform === 'devtools');
  } catch (e) { /* 取不到就按真机 */ }
  _baseUrl = release ? RELEASE_BASE_URL : (devtools ? DEVTOOLS_BASE_URL : DEV_BASE_URL);
  return _baseUrl;
}
const BASE_URL = resolveBaseUrl();
const TOKEN_KEY = 'qiguang_token_v1';

function token() {
  try { return wx.getStorageSync(TOKEN_KEY) || ''; } catch (e) { return ''; }
}

function saveToken(t) {
  try { wx.setStorageSync(TOKEN_KEY, t); } catch (e) { /* ignore */ }
}

// 统一请求：成功 resolve(data)，业务失败/网络失败 reject({errMsg})
function request(method, path, body, timeout = 8000) {
  return new Promise((resolve, reject) => {
    if (typeof wx === 'undefined' || !wx.request) { reject({ errMsg: 'no wx.request' }); return; }
    wx.request({
      url: BASE_URL + path,
      method,
      data: body,
      timeout,
      header: {
        'Content-Type': 'application/json',
        Authorization: 'Bearer ' + token()
      },
      success(res) {
        const d = res.data || {};
        if (d.code === 0) { resolve(d.data); return; }
        // token 失效自动重登一次
        if (d.code === 401 && !path.startsWith('/auth/')) {
          ensureAuth()
            .then(() => request(method, path, body, timeout))
            .then(resolve)
            .catch(reject);
          return;
        }
        reject({ code: d.code, errMsg: d.msg || '业务错误' });
      },
      fail(err) { reject({ errMsg: (err && err.errMsg) || '网络失败' }); }
    });
  });
}

const get = (p) => request('GET', p);
const post = (p, b) => request('POST', p, b);
const put = (p, b) => request('PUT', p, b);

// ── 入场：注册（首次）或登录（已有档案）──
// 优先 wx.login 真实 code（后端 jscode2session 换 openid）；取不到 code 时回退
// register:班级:学号 派生码（与后端 mock 约定同源），保证同一设备反复进出同一账号。
function wxCode() {
  return new Promise((resolve) => {
    if (typeof wx === 'undefined' || !wx.login) { resolve(''); return; }
    wx.login({ success: (r) => resolve((r && r.code) || ''), fail: () => resolve('') });
  });
}
function ensureAuth() {
  const profile = wx.getStorageSync('qiguang_profile_v1') || {};
  const body = {
    studentNo: profile.studentNo || '',
    realName: profile.realName || '',
    classId: profile.classId || 'DEMO-01',
    nick: profile.nick || profile.nickname || '',
    heroId: profile.heroId || profile.id || 'h1'
  };
  // 缺学号/姓名时不再用假数据兜底（后端名册校验必然拒绝，硬编码反而掩盖问题）；
  // 让调用方走 catch（登录页提示补填，fetchWithFallback 回退本地）。
  if (!body.studentNo || !body.realName) {
    return Promise.reject({ code: 1001, errMsg: '请先在登录页填写学号与真实姓名' });
  }
  const stableCode = 'register:' + body.classId + ':' + body.studentNo;
  return wxCode().then((wxcode) => {
    const code = wxcode || stableCode;
    return post('/auth/register', Object.assign({}, body, { code }))
      .then((d) => { if (d && d.token) saveToken(d.token); return d; })
      .catch((err) => {
        // 只有「已注册过」(1002) 才回退登录；名册不符(1003)/参数错(1004) 必须原样抛出，
        // 否则会被登录的成功或 401 掩盖，用户只看到"注册失败请检查网络"这种没用的提示。
        if (!err || err.code !== 1002) { throw err; }
        // 已注册过 → 登录；带上 班级+学号+姓名 供后端做 mock→真实 openid 的迁移绑定
        // （后端登录不收昵称，改昵称要走 PUT /profile）
        return post('/auth/login', {
          code,
          classId: body.classId,
          studentNo: body.studentNo,
          realName: body.realName
        })
          .then((d) => {
            if (d && d.token) saveToken(d.token);
            return put('/profile', { nick: body.nick })
              .then(() => d)
              .catch(() => d);   // 改昵称失败不影响进场
          });
      });
  });
}

// ── 业务封装：远程优先，失败回退本地 ──
// fetchWithFallback(remoteFn, localFn) → Promise
function fetchWithFallback(remoteFn, localFn) {
  if (!BASE_URL) return Promise.resolve(localFn());
  return ensureAuth()
    .then(remoteFn)
    .catch(() => Promise.resolve(localFn()));
}

module.exports = {
  put,
  BASE_URL,
  get,
  post,
  request,
  ensureAuth,
  fetchWithFallback,
  token,
  saveToken
};
