// 全局跳转兜底 v3 —— 根治「点击建筑进不去内场景」顽疾
//
// 已知三类失败原因与对策：
// 1) 页面栈满：wx.navigateTo 有 10 层上限，堆满后任何跳转都必然失败
//    （表现为：玩一会儿之后"点什么都进不去"，杀掉小程序重开才恢复）
//    → 跳转前检查栈深，满了先退回栈底（镇上）再跳
// 2) 分包首启未就绪 / 预载失败
//    → 失败后显式 wx.loadSubpackage（注意用 root 参数）再重试 2 次
// 3) 以上全部失败
//    → wx.reLaunch 最后兜底（reLaunch 不受页面栈层数限制）
//    → 仍失败则弹窗提示，并附带真实失败原因（errMsg），方便真机截图定位
function navTo(url, title) {
  const stack = (typeof getCurrentPages === 'function' && getCurrentPages()) || [];
  const clean = (m) =>
    String(m || '').replace(/^(navigateTo|reLaunch|redirectTo):fail\s*/i, '').replace(/\s*;.*/, '');

  const alert = (reason) => {
    // 跳转失败留档：地图页右上角「⚠」可随时查看最近 10 条，真机定位不靠猜
    try {
      const logs = wx.getStorageSync('qiguang_navlog_v1') || [];
      logs.unshift({ t: Date.now(), url, reason: reason || '未知原因' });
      wx.setStorageSync('qiguang_navlog_v1', logs.slice(0, 10));
    } catch (e) { /* storage 失败不影响提示 */ }
    wx.showModal({
      title: title || '稍等一下',
      content: '这一页还没加载好，请把小程序彻底关掉重开一次。' + (reason ? '\n[调试: ' + reason + ']' : ''),
      showCancel: false,
      confirmText: '好的'
    });
  };

  const retry = (n, reason) => {
    if (n <= 0) {
      // reLaunch 不受页面栈层数限制，栈满场景下也能进入目标页
      wx.reLaunch({ url, fail: (res) => alert(clean(res && res.errMsg) || reason) });
      return;
    }
    wx.navigateTo({
      url,
      fail: (res) => setTimeout(() => retry(n - 1, clean(res && res.errMsg) || reason), 420)
    });
  };

  const first = () => {
    wx.navigateTo({
      url,
      fail: (res) => {
        const reason = clean(res && res.errMsg);
        // /packages/scene/pages/scene?id=home → 分包 root 是 packages/scene
        const seg = url.split('/');
        if (seg[1] === 'packages' && wx.loadSubpackage) {
          wx.showLoading({ title: '正在加载…', mask: true });
          wx.loadSubpackage({
            root: seg[1] + '/' + seg[2],
            complete: () => {
              wx.hideLoading();
              retry(2, reason);
            }
          });
        } else {
          retry(2, reason);
        }
      }
    });
  };

  // 页面栈最多 10 层：满 9 层就先退回栈底（镇上），再跳目标页
  if (stack.length >= 9) {
    wx.navigateBack({ delta: stack.length - 1, complete: () => setTimeout(first, 80) });
    return;
  }
  first();
}

module.exports = { navTo };
