// HD 远程资源工具（P2 再追加：清晰原画远程化）
// 清晰原画体积超分包红线，存放于后端 static/hd/；前端远程优先、包内压缩版兜底。
// 与 bgm.js 的 STATIC_BASE 同口径：无服务端（纯本地模式）时返回空串，调用方回落包内资产。
const api = require('./api.js');
// 模拟器与后端同机：包内 webp 本就可用，且 wx-image 组件拒收 http 地址，
// 故模拟器走纯本地模式（BASE 空），HD 远程通道只服务真机。
let _devtools = false;
try {
  const sys = (typeof wx !== 'undefined') ? (wx.getDeviceInfoSync ? wx.getDeviceInfoSync() : wx.getSystemInfoSync()) : null;
  _devtools = !!(sys && sys.platform === 'devtools');
} catch (e) { /* 按真机 */ }
const BASE = _devtools ? '' : (api.BASE_URL ? api.BASE_URL.replace(/\/api\/?$/, '') : '');

// rel 为 static/hd/ 下的相对路径，如 'scenes/home_interior.webp'、'npc/npc_ada_expression_neutral_v1.webp'
function url(rel) {
  return BASE ? BASE + '/static/hd/' + rel : '';
}

// 判断某 src 是否为本工具生成的远程 HD 地址（供 binderror 兜底识别）
function isHd(src) {
  return !!src && src.indexOf('/static/hd/') === 0 || (!!BASE && !!src && src.indexOf(BASE + '/static/hd/') === 0);
}

// 远程 HD 地址 → 包内兜底路径前缀映射由调用方提供（scenes / npc 两类）
module.exports = { url, isHd, BASE };