// 远程资源加载器（W-001）
// 策略：兜底图先渲染（q50，主包内置 586KB）→ 高清图（q80）后台下载缓存 → 就绪后无感替换
// 注意：高清图（q80）不随包发布（主包上限 2MB，硬约束）。
//       上线前把高清图上传图床/CDN，把 URL 填入 remote-manifest.json 的 remote_url 即生效；
//       未配置时 hdLocalOf() 一律回退包内兜底图，保证页面永不白屏。
const manifest = require('./remote-manifest.js');

const CACHE_KEY_PREFIX = 'qg_asset_';
const BY_KEY = {};
manifest.items.forEach((it) => { BY_KEY[it.key] = it; });

function cacheKey(key) {
  return CACHE_KEY_PREFIX + key + '_v' + manifest.version;
}

// 读取已缓存的高清图本地路径（无则返回 null）
function getCached(key) {
  try {
    return wx.getStorageSync(cacheKey(key)) || null;
  } catch (e) {
    return null;
  }
}

// 下载并缓存一张高清图；成功返回本地路径，失败返回 null（静默降级，不打断用户）
function downloadAndCache(item) {
  return new Promise((resolve) => {
    if (!item.remote_url) {
      resolve(null); // 尚未配置远程地址：开发期直接用包内高清
      return;
    }
    wx.downloadFile({
      url: item.remote_url,
      success: (res) => {
        if (res.statusCode !== 200) { resolve(null); return; }
        const fsm = wx.getFileSystemManager();
        fsm.saveFile({
          tempFilePath: res.tempFilePath,
          success: (saved) => {
            try { wx.setStorageSync(cacheKey(item.key), saved.savedFilePath); } catch (e) { /* 存储满则仅本次会话可用 */ }
            resolve(saved.savedFilePath);
          },
          fail: () => resolve(null)
        });
      },
      fail: () => resolve(null)
    });
  });
}

module.exports = {
  manifest,
  getCached,
  downloadAndCache,
  fallbackOf(key) {
    const it = BY_KEY[key];
    return it ? it.fallback : '';
  },
  // 高清图不随包发布（避免主包超 2MB）：
  // 已配置远程地址 → 用下载缓存；未配置或缓存未命中 → 一律回退包内兜底图，保证永空白
  hdLocalOf(key) {
    const it = BY_KEY[key];
    if (!it) return '';
    if (!it.remote_url) return it.fallback;
    return getCached(key) || it.fallback;
  }
};
