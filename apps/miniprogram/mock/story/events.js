// 事件注册表（EVT_W01/W02 自交付 CSV 生成；EVT_W03 为新增生活化剧本；
// EVT_XM1_* 为垂直切片「名单上被划掉的名字」正式剧本，含姿态/flag/余波/补看）
module.exports = {
 "EVT_W01": {
  "event_id": "EVT_W01",
  "title": "启程",
  "week": "W01",
  "location": "旅人中心入口→主角广场",
  "entry": "EVT_W01_N001"
 },
 "EVT_W02": {
  "event_id": "EVT_W02",
  "title": "改了三次的登记表",
  "week": "W02",
  "location": "旅人中心",
  "entry": "EVT_W02_N001"
 },
 "EVT_W03": {
  "event_id": "EVT_W03",
  "title": "没说出口的通知",
  "week": "W03",
  "location": "星光咖啡",
  "entry": "EVT_W03_N001"
 },
 "EVT_XM1_P": {
  "event_id": "EVT_XM1_P",
  "title": "花圃边的小满",
  "week": "W05",
  "location": "主角广场→行动工坊",
  "entry": "XM1_P_01"
 },
 "EVT_XM1_P2": {
  "event_id": "EVT_XM1_P2",
  "title": "打烊前的一句话",
  "week": "W05",
  "location": "星光咖啡",
  "entry": "XM1_P2_01"
 },
 "EVT_XM1_A": {
  "event_id": "EVT_XM1_A",
  "title": "阿柚来了",
  "week": "W07",
  "location": "星光咖啡",
  "entry": "XM1_A_01"
 },
 "EVT_XM1_A3": {
  "event_id": "EVT_XM1_A3",
  "title": "工坊门口的水果袋",
  "week": "W07",
  "location": "行动工坊→湖边花圃",
  "entry": "XM1_A3_01"
 },
 "EVT_XM1_B": {
  "event_id": "EVT_XM1_B",
  "title": "名单上被划掉的名字",
  "week": "W08-W10",
  "location": "行动工坊→星光咖啡→心绪湖→花圃",
  "entry": "XM1_B_01"
 },
 "EVT_XM1_E": {
  "event_id": "EVT_XM1_E",
  "title": "两周之后",
  "week": "W12",
  "location": "星光咖啡→湖边花圃",
  "entry": "XM1_E_01"
 },
 "EVT_XM1_F": {
  "event_id": "EVT_XM1_F",
  "title": "镇口送别",
  "week": "W15",
  "location": "旅人中心 / 镇口",
  "entry": "XM1_F_01"
 },
 "EVT_XM1_SAFE": {
  "event_id": "EVT_XM1_SAFE",
  "title": "安全锚 · 和阿达坐一会儿",
  "week": "W10+",
  "location": "旅人中心",
  "entry": "XM1_SAFE_01"
 }
};
// ── 52 周全量剧情（V2.3 定稿）并入注册表 ──
const YEAR = require('./events_year.js');
Object.keys(YEAR).forEach((k) => { if (!module.exports[k]) module.exports[k] = YEAR[k]; });
