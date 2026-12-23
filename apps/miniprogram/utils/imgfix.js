// 真机 widthFix + webp 高度为 0 的兜底（2026-12-12 真机排查定案）：
// 开发者工具 webview 能按 webp 自然尺寸撑开 widthFix，部分真机 webview 算出 0 高度且不报错，
// 表现为"图在包里、无报错、但看不见"。统一改 aspectFill + bindload 回算像素高度。
// 用法：页面 data 加 imgH: {}，方法 onImgFix(e) 调 apply(this, e, e.currentTarget.dataset.sel, e.currentTarget.dataset.key)；
// wxml：<image mode="aspectFill" style="height:{{imgH.xxx}}px" bindload="onImgFix" data-sel=".xxx" data-key="xxx" />
function apply(page, e, sel, key) {
  const d = e && e.detail;
  if (!d || !d.width || !d.height) return;
  wx.createSelectorQuery().in(page).select(sel).boundingClientRect((rect) => {
    if (rect && rect.width > 0) {
      const patch = {};
      patch['imgH.' + key] = Math.round(rect.width * d.height / d.width);
      page.setData(patch);
    }
  }).exec();
}

module.exports = { apply };