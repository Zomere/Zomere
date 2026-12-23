// 栖光镇 · 全局 BGM 管理器
// 三轨循环（曲源：项目资产库 / BGM 文件夹，按场景命名的配套曲）：
//   town  = 镇上长卷 / 手帐 / 回响墙 / 大部分场景 / 对话（01_主角入场，主包）
//   tower = 十四星塔塔内（09_十四星塔，tower 分包）
//   lake  = 心绪湖（07_湖边，scene 分包）
// 用法：页面 onShow 里 bgm.request('town'|'tower'|'lake')，返回上一层时上一层 onShow 会自动切回自己的轨道。
// 开关状态持久化到 storage；wx.onAppHide 时由 app.js 统一 pause，回前台 resume。
// P2 包体积整改：scene 分包 7 轨（home/square/bookhouse/cafe/traveler/workshop/lake）移至服务端
// /static/bgm/ 网络加载（net 字段），为 720p 高清背景腾出分包空间；纯本地模式（无 BASE_URL）下这 7 轨静默不可用。
const api = require('./api.js');
const STATIC_BASE = api.BASE_URL ? api.BASE_URL.replace(/\/api\/?$/, '') : '';
const OFF_KEY = 'qiguang_bgm_off_v1';

// 游戏 BGM 不跟随系统静音键（跟随时会被误判为“开关没反应”——其实是 iOS 静音键把声音吞了）
try { wx.setInnerAudioOption({ obeyMuteSwitch: false, mixWithOther: true }); } catch (e) { /* 低版本基础库忽略 */ }

const TRACKS = {
  town:    { src: '/assets/audio/bgm_town.m4a', volume: 0.5 },                          // 01_主角入场
  echo:    { src: '/assets/audio/bgm_echo.m4a', volume: 0.42 },                         // 11_星光回响墙
  tower:   { src: '/packages/tower/assets/audio/bgm_tower.m4a', volume: 0.42 },         // 09_十四星塔
  lake:    { net: 'bgm_lake.m4a', volume: 0.45 },          // 07_湖边（服务端 /static/bgm/）
  home:    { net: 'bgm_home.m4a', volume: 0.45 },          // 02_主角的家
  square:  { net: 'bgm_square.m4a', volume: 0.45 },        // 03_广场
  bookhouse: { net: 'bgm_bookhouse.m4a', volume: 0.45 },   // 04_书店
  cafe:    { net: 'bgm_cafe.m4a', volume: 0.45 },          // 05_咖啡店
  traveler:  { net: 'bgm_traveler.m4a', volume: 0.45 },    // 06_旅人中心
  workshop:  { net: 'bgm_workshop.m4a', volume: 0.45 },    // 08_工坊
  dlg_warm:    { src: '/packages/role/assets/audio/bgm_dlg_warm.m4a', volume: 0.4 },     // 12_温馨日常
  dlg_joy:     { src: '/packages/role/assets/audio/bgm_dlg_joy.m4a', volume: 0.4 },      // 13_欢快喜悦
  dlg_sad:     { src: '/packages/role/assets/audio/bgm_dlg_sad.m4a', volume: 0.4 },      // 14_忧伤难过
  dlg_tense:   { src: '/packages/role/assets/audio/bgm_dlg_tense.m4a', volume: 0.4 },    // 15_严肃紧张
  dlg_mystery: { src: '/packages/role/assets/audio/bgm_dlg_mystery.m4a', volume: 0.4 },  // 16_神秘悬疑
  dlg_romance: { src: '/packages/role/assets/audio/bgm_dlg_romance.m4a', volume: 0.4 }   // 17_浪漫柔情
};

const ctxs = {};
let pref = 'town'; // 最近一次被页面请求的轨道（恢复播放时用它）
let active = '';   // 当前正在响的轨道
let off = false;

try { off = wx.getStorageSync(OFF_KEY) === true; } catch (e) { /* 读不到按未静音处理 */ }

function ctxOf(name) {
  if (!ctxs[name]) {
    const t = TRACKS[name];
    if (t.net && !STATIC_BASE) return null;   // 纯本地模式无服务端，网络轨不可用
    const ctx = wx.createInnerAudioContext();
    ctx.src = t.net ? STATIC_BASE + '/static/bgm/' + t.net : t.src;
    ctx.loop = true;             // 背景乐无缝循环
    ctx.volume = t.volume;
    ctx.obeyMuteSwitch = true;   // iOS 静音键生效
    ctx.onError(() => { /* 音频缺失/解码失败不打断体验，仅留排查日志 */ });
    ctxs[name] = ctx;
  }
  return ctxs[name];
}

function start(name) {
  if (off || !TRACKS[name]) return;
  if (TRACKS[name].net && !STATIC_BASE) return;
  if (active && active !== name && ctxs[active]) ctxs[active].pause();
  active = name;
  const ctx = ctxOf(name);
  if (!ctx) return;
  // 已在响就不重复 play（避免循环重置回开头）
  if (ctx.paused === false) return;
  ctx.play();
  // 兜底：开发者工具/部分真机上首次 play() 会在就绪前被静默吞掉，
  // 300ms 后仍在暂停态就补一次 play（循环补打直到响起，上限 3 次）
  let retry = 0;
  const kick = () => {
    if (off || active !== name || ctx.paused === false) return;
    if (retry++ < 3) { ctx.play(); setTimeout(kick, 300); }
  };
  setTimeout(kick, 300);
}

// 页面声明想要的轨道（页面 onShow 调用）
function request(name) {
  if (TRACKS[name]) pref = name;
  start(pref);
}

// HUD 开关：返回开关后的状态（true=已静音）
function toggle() {
  off = !off;
  try { wx.setStorageSync(OFF_KEY, off); } catch (e) { /* 忽略 */ }
  if (off) {
    if (active && ctxs[active]) ctxs[active].pause();
  } else {
    start(pref);
  }
  return off;
}

// 开关文案提示（页面调用后 showToast 用）
function stateText() {
  return off ? '背景音乐已关闭' : '背景音乐已开启';
}

// app 级暂停/恢复（切后台/回前台）
function pauseAll() {
  if (active && ctxs[active]) ctxs[active].pause();
}

function resume() {
  if (!off && active) { const c = ctxOf(active); if (c) c.play(); }
}

function isOff() { return off; }

module.exports = { request, toggle, pauseAll, resume, isOff, stateText };
