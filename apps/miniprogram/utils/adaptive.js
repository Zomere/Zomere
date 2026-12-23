// 统一屏幕适配工具：安全区 + 胶囊按钮实测
// 背景：自定义导航（navigationStyle: custom）下页面从屏幕顶端 y=0 开始绘制，
// 但真机 webview 的 env(safe-area-inset-top/bottom) 在不少机型（尤其安卓）返回 0，
// 导致顶部 HUD 顶进状态栏、底部 dock 压进导航键区，点击被系统手势拦截。
// 因此这里一律用 JS 实测值，再通过 CSS 变量（--sat / --sab）下发给样式。
let cache = null;

function readWindow() {
  try {
    if (wx.getWindowInfo) return wx.getWindowInfo();
  } catch (e) { /* 低版本基础库回退 */ }
  try {
    return wx.getSystemInfoSync();
  } catch (e) {
    return {};
  }
}

function metrics() {
  if (cache) return cache;
  const win = readWindow();
  const screenH = win.screenHeight || win.windowHeight || 800;
  const screenW = win.windowWidth || 375;
  const windowH = win.windowHeight || screenH;
  const statusBar = win.statusBarHeight || 20;
  const safe = win.safeArea || {};

  // 顶部：状态栏高度（自定义导航必须自己让出这一段），至少 20
  const safeTop = Math.max(statusBar, safe.top || 0, 20);

  // 底部：Home 条 / 手势条高度 = 屏幕高 - 安全区底边；取不到就给 0
  let safeBottom = Math.max(0, Math.round(screenH - (safe.bottom || screenH)));
  // 兜底：部分安卓机型不给 safeArea，用「屏高 - 状态栏 - 窗口高」反推系统导航条
  if (!safe.bottom) {
    const navBar = Math.round(screenH - statusBar - windowH);
    if (navBar > 0 && navBar <= 64) safeBottom = navBar;
  }

  // 胶囊按钮实测：决定顶部内容的起线（比状态栏高度更贴近各家 UI）
  let cap = null;
  try {
    const r = wx.getMenuButtonBoundingClientRect();
    if (r && r.height > 0 && r.bottom > 0) cap = r;
  } catch (e) { /* 模拟器/异常时用推算值 */ }
  const capTop = cap ? cap.top : safeTop + 6;
  const capBottom = cap ? cap.bottom : safeTop + 38;
  const capHeight = cap ? cap.height : 32;

  cache = {
    statusBar,
    safeTop,
    safeBottom,
    screenH,
    screenW,
    windowH,
    capTop,
    capBottom,
    capHeight,
    // 顶部内容起线：与胶囊底部对齐 +8，返回键/标题都用它
    headTop: capTop,
    contentTop: capBottom + 8,
    // 底部内容起线：dock / 主按钮与手势条留 8px
    contentBottom: safeBottom + 8,
    // rpx 换算比例（750 设计稿）
    rpx: screenW / 750
  };
  return cache;
}

// 给页面根节点用的 CSS 变量串：<view style="{{safeStyle}}">
function styleVars() {
  const m = metrics();
  return '--sat:' + m.safeTop + 'px;--sab:' + m.safeBottom + 'px;' +
         '--captop:' + m.capTop + 'px;--capbottom:' + m.capBottom + 'px;';
}

module.exports = { metrics, styleVars };
