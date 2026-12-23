// 资源路径集中到 JS：开发者工具预览/上传的依赖分析只收录 JS 中出现过的资源路径，
// WXML 里写死的 src 会被当"无依赖文件"滤掉（真机 file not found）。
// 2026-12-12 真机探针定因：预览包内 webp 一律 file not found（jpg 正常），include/过滤开关均无效；
// 故包内 UI 图统一走后端 static/hd/pkg 远程通道（真机远程图已验证可用），包内路径仅纯本地模式兜底。
const hd = require('./hd.js');
function R(rel, local) { return hd.url(rel) || local; }
const M = 'pkg/main/assets/';
module.exports = {
  panel: R(M + 'ui/masters/login_panel.webp', '/assets/ui/masters/login_panel.webp'),
  plate: R(M + 'ui/masters/bond_plate.webp', '/assets/ui/masters/bond_plate.webp'),
  btn: R(M + 'ui/masters/login_btn.webp', '/assets/ui/masters/login_btn.webp'),
  bondBg: R(M + 'ui/bond_bg.webp', '/assets/ui/bond_bg.webp'),
  badgePre: R(M + 'ui/v3/badge_level_', '/assets/ui/v3/badge_level_'),
  badgeSuf: '.webp',
  avatarPre: '/assets/heroes/',
  avatarSuf: '_avatar_travel_v3.jpg',
  avatarM01: '/assets/heroes/hero_m01_avatar_travel_v3.jpg',
  corner: R(M + 'ui/deco/corner.webp', '/assets/ui/deco/corner.webp'),
  ring: R(M + 'ui/deco/brass_ring.webp', '/assets/ui/deco/brass_ring.webp'),
  postcard: R(M + 'ui/deco/postcard.webp', '/assets/ui/deco/postcard.webp'),
  seal: R(M + 'ui/deco/wax_seal.webp', '/assets/ui/deco/wax_seal.webp'),
  lantern: R(M + 'ui/deco/lantern.webp', '/assets/ui/deco/lantern.webp'),
  knot: R(M + 'ui/deco/knot.webp', '/assets/ui/deco/knot.webp'),
  divider: R(M + 'ui/deco/divider.webp', '/assets/ui/deco/divider.webp'),
  homeJpg: R(M + 'scenes/home.jpg', '/assets/scenes/home.jpg'),
  echoJpg: R(M + 'scenes/echo_wall.jpg', '/assets/scenes/echo_wall.jpg'),
  scrollNight2: R('pkg/map/assets/scroll/night_2.webp', '/packages/map/assets/scroll/night_2.webp'),
  scrollDay2: R('pkg/map/assets/scroll/day_2.webp', '/packages/map/assets/scroll/day_2.webp'),
  lake: R('pkg/scene/assets/scenes_final/lake.webp', '/packages/scene/assets/scenes_final/lake.webp'),
  towerJpg: R('pkg/tower/assets/tower_interior.jpg', '/packages/tower/assets/tower_interior.jpg'),
  quizBtn: R('pkg/tower/assets/ui/quiz_btn.webp', '/packages/tower/assets/ui/quiz_btn.webp'),
  quizPanel: R('pkg/tower/assets/ui/quiz_panel.webp', '/packages/tower/assets/ui/quiz_panel.webp'),
  quizPlate: R('pkg/tower/assets/ui/quiz_plate.webp', '/packages/tower/assets/ui/quiz_plate.webp')
};