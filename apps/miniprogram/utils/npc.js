// 栖光镇居民登记表：8 位 NPC 的统一档案（头像/身份/常驻地/羁绊值初值）
// 名字以七封锁定信件定稿签名为准（闻山/知远，不是文山/致远）
const NPCS = {
  ada: { id: 'ada', name: '阿达', role: '旅人中心向导', place: 'traveler', bond: 20, desc: '每个旅人到镇上见到的第一个人，负责登记与带路。' },
  xiaolin: { id: 'xiaolin', role: '资料整理员', name: '小林', place: 'traveler', bond: 12, desc: '把旅行手册改了又改的人，总怕漏掉什么。' },
  azhe: { id: 'azhe', name: '阿哲', role: '行动派', place: 'workshop', bond: 15, desc: '满脑子装置想法，失败了很多次也没停下。' },
  xiaoman: { id: 'xiaoman', name: '小满', role: '同批旅人', place: 'lake', bond: 18, desc: '在微小幸福花园放了木牌的女孩：“今天不开心，也没关系。”' },
  nanqiao: { id: 'nanqiao', name: '南乔', role: '栖光节总策划', place: 'square', bond: 10, desc: '习惯把所有事安排好的人，今年学着坐下来看看灯。' },
  wenshan: { id: 'wenshan', name: '闻山', role: '传灯书屋主人', place: 'bookhouse', bond: 8, desc: '读了很多年关于勇气的书，今年终于寄出了那封信。' },
  xingye: { id: 'xingye', name: '星野', role: '星光咖啡店主', place: 'cafe', bond: 14, desc: '总为别人留着靠窗的位置，今年开始也为自己留一杯。' },
  zhiyuan: { id: 'zhiyuan', name: '知远', role: '灯影地图绘制者', place: 'square', bond: 6, desc: '重视规则的人，地图上特意留了一条没有终点的路。' }
};

// 头像（200x200，主包 assets/npc-face/，分包页面也可引用）
function avatarOf(id) {
  return NPCS[id] ? `/assets/npc-face/${id}.webp` : '';
}

// 立绘（role 分包内）
function faceOf(id, expression) {
  return NPCS[id] ? `/packages/role/assets/npc/npc_${id}_expression_${expression || 'neutral'}_v1.webp` : '';
}

// 驻扎在某个场景的居民列表
function residentsOf(place) {
  return Object.keys(NPCS)
    .filter((id) => NPCS[id].place === place)
    .map((id) => ({ id, ...NPCS[id], avatar: avatarOf(id) }));
}

module.exports = { NPCS, avatarOf, faceOf, residentsOf };
