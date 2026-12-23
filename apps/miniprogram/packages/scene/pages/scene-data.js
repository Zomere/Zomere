// 九处场景的注册表：场景内页（packages/scene）的数据源
// 背景图：6 张来自交付 916 外景切片，心绪湖/主角广场/星光回响墙由地图母版裁切（build-demo-assets.py）
const SCENES = {
  home: {
    id: 'home',
    interior: true,
    name: '主角之家',
    tagline: '你在栖光镇的家，也是旅程开始前停一停的地方。',
    about: '门边挂着你的成长手帐。出门左转是心绪湖，翻过山坡就是十四星塔。',
    npcIntro: '偶尔来串门的邻居',
    entries: [
      { label: '翻看成长手帐', type: 'home', view: 'journal' },
      { label: '写一页一年之约', type: 'feature', feature: 'pledge' },
      { label: '领取今日节气手记卡', type: 'feature', feature: 'term' },
      { label: '徽章墙', type: 'feature', feature: 'badges' },
      { label: '时间胶囊 · 写给未来', type: 'feature', feature: 'capsule' },
      { label: 'HERO 年度成长手札', type: 'feature', feature: 'yearbook' },
      { label: '我的基板值', type: 'feature', feature: 'baseline' }
    ]
  },
  lake: {
    id: 'lake',
    name: '心绪湖',
    tagline: '湖上没有风浪，只有划得慢的白色小艇。',
    about: '栈道尽头有六角亭。心情沉的时候，镇上的人会来这里坐一坐，看水把心事摊平。',
    npcIntro: '常在湖边的人',
    entries: [
      { label: '把心情说给湖听', type: 'feature', feature: 'moods' },
      { label: '湖边静坐一分钟', type: 'feature', feature: 'sit' },
      { label: '正念练习 · 跟着呼吸走', type: 'feature', feature: 'mindful' },
      { label: '和小满聊天', type: 'talk' }
    ]
  },
  bookhouse: {
    id: 'bookhouse',
    interior: true,
    name: '传灯书屋',
    tagline: '书屋里讲勇气的书，闻山先生读了很多年。',
    about: '拱门里亮着暖黄的灯。书架间有梯子，梯子够不到的最高层，放的是他还没寄出的那些信。',
    npcIntro: '在书屋里的人',
    entries: [
      { label: '读一封居民来信', type: 'home', view: 'wall' },
      { label: '和闻山先生说话', type: 'talk' }
    ]
  },
  cafe: {
    id: 'cafe',
    interior: true,
    name: '星光咖啡',
    tagline: '“没关系，你可以慢慢来，我会在这里。”',
    about: '靠窗的位置永远留着。门口的黑板是空白的，今天的特调由星野当场决定。',
    npcIntro: '在咖啡店的人',
    entries: [
      { label: '和星野聊聊店里的事', type: 'talk' },
      { label: '和星野坐一会儿', type: 'feature', feature: 'coffee' }
    ]
  },
  tower: {
    id: 'tower',
    name: '十四星塔',
    tagline: '每修完一门课，塔身就会亮起一颗星。',
    about: '顶阁一颗，中厅七颗，左右各三颗。十四颗星对应十四个课程关卡，点亮时会发出很轻的钟声。',
    npcIntro: '塔的守望者',
    entries: [
      { label: '进入十四星塔', type: 'navigateTo', url: '/packages/tower/pages/tower' }
    ]
  },
  square: {
    id: 'square',
    name: '主角广场',
    tagline: '环形石板中央，星象仪喷泉朝着灯的方向。',
    about: '栖光节的灯会从这里亮起。广场边的公告栏还没有贴出新的告示。',
    npcIntro: '广场上的人',
    entries: [
      { label: '看广场公告', type: 'feature', feature: 'notice' },
      { label: '和南乔聊聊栖光节', type: 'talk' }
    ]
  },
  workshop: {
    id: 'workshop',
    interior: true,
    name: '行动工坊',
    tagline: '木棚、玻璃温棚和水车，阿哲的装置就是在这里亮的。',
    about: '这里信“先做出来再说”。失败装置的零件都被收在箱子里，箱子没有被扔掉。',
    npcIntro: '在工坊的人',
    entries: [
      { label: '看本周任务板', type: 'feature', feature: 'board' },
      { label: '微行动打卡', type: 'feature', feature: 'checkin' },
      { label: '围观阿哲的装置', type: 'talk' }
    ]
  },
  traveler: {
    id: 'traveler',
    interior: true,
    name: '旅人中心',
    tagline: '门楣上的木牌还没有刻字——你的名字会写在这里。',
    about: '登记、领取旅行手册、认识第一批同伴，都从这里开始。阿达会替你把一切都安排好。',
    npcIntro: '中心里的伙伴',
    entries: [
      { label: '继续镇上的故事', type: 'talk' },
      { label: '翻看旅行手册', type: 'feature', feature: 'board' }
    ]
  },
  echo_wall: {
    id: 'echo_wall',
    name: '星光回响墙',
    tagline: '镇上的人把想说的话，留在了这面墙上。',
    about: '所有画框和木牌都是空白的，走过的人往里面放自己的回声。你的七封来信也收在这里。',
    npcIntro: '留下回声的人',
    interior: true, // 内景与外景同为定稿原画（黄昏水岸石径），复用 echo_wall.webp 省包体
    interiorPages: ['echo_wall'],
    entries: [
      { label: '查看七封来信', type: 'home', view: 'wall' },
      { label: '写下我的回响 · 回响信箱', type: 'feature', feature: 'echo' }
    ]
  }
};

// ── 星光回响墙 · 上墙留言（demo 种子数据）──
// 正式版机制：新生写下回响 → 辅导员/老师在管理端举荐 → 管理员审核上架 → 全镇可见
const ECHO_BOARD = [
  { text: '第一次离开家这么久，原来我也可以把生活打理得很好。', author: '新生 · 小舟', via: '辅导员举荐 · 已上架' },
  { text: '今天终于敢在课上举手了，手一直在抖，但我举了。', author: '新生 · 栗子', via: '老师举荐 · 已上架' },
  { text: '谢谢那位在书屋帮陌生人留座的同桌，那是我来镇上的第一周。', author: '新生 · 阿澈', via: '管理员上架' },
  { text: '把「我必须做好」换成「我可以慢慢来」之后，睡得着了。', author: '新生 · 眠眠', via: '辅导员举荐 · 已上架' }
];


// ── 场景小功能数据 ──
// 主角广场公告栏（demo 文案，正式版由运营配置）
const NOTICES = [
  { title: '栖光节灯会 · 筹备中', body: '本周日晚在主角广场试灯。想帮着挂灯的居民，到广场找南乔报名。' },
  { title: '十四星塔 · 最近一次亮星', body: '塔身新亮起一颗星。守望者说，钟声比上次更稳了。' },
  { title: '心绪湖划艇 · 开放预约', body: '白色小艇每天 16:00-18:00 开放，湖边登记即可，不收镇币。' },
  { title: '传灯书屋 · 读信夜', body: '每周五晚，闻山先生会读一封居民来信。想听的直接去书屋。' }
];

// 行动工坊任务板（done 字段运行时由 story-state 事件完成度填充）
// 任务板改为运行时取当前周剧情段（story.weekBoard()），此常量仅兜底
const WEEKLY_TASKS = [];


// 心绪湖 · 心情回应（tint = 湖面回应的光色；response = 湖的回应）
// 美术后续可为每种心情单独出图（assets/scenes_final/lake_{key}.webp），代码优先取图、缺图用光色渲染
const MOODS = [
  { key: 'calm', label: '平静', tint: 'rgba(120,180,220,0.30)', response: '湖面很静。平静不是没有情绪，而是情绪被好好安放了。' },
  { key: 'restless', label: '烦躁', tint: 'rgba(235,150,90,0.32)', response: '风把湖吹皱的时候，湖依然是湖。烦躁来了，你也依然是你。' },
  { key: 'low', label: '低落', tint: 'rgba(60,90,130,0.45)', response: '水位低的时候，看得见湖底的石头。低落会照亮平时看不见的感受。' },
  { key: 'wronged', label: '委屈', tint: 'rgba(140,160,175,0.42)', response: '雨落进湖里没有声音，但湖水都记得。委屈可以说出来，这片湖会听。' },
  { key: 'hopeful', label: '期待', tint: 'rgba(255,205,120,0.35)', response: '天亮之前，光会先落在湖面上。期待本身，就已经是一种力量。' }
];

module.exports = { SCENES, NOTICES, WEEKLY_TASKS, MOODS, ECHO_BOARD };
