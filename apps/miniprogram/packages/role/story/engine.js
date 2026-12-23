// 52 周全量剧情运行时引擎（V2.3 定稿 CSV → 紧凑数据 → 对话引擎节点）
// 数据文件 data_w*.js 为 4 周一块的紧凑数组；本文件负责展开成
// dialogue 页消费的节点格式（node_id / speaker / text / choices / next）。
// 行格式: [短码, 文本]；选项块: ['?', [[选项文本, 分支行...], ...]]
// 分支收束：选项挂在前一个主线节点上，各分支播完后汇合回主线下一行；
//           分支首行（通常是玩家的动作句）作为选项"回应"展示，不重复成节点。
const CHUNKS = [
  require('./data_w01.js'),
  require('./data_w05.js'),
  require('./data_w09.js'),
  require('./data_w13.js'),
  require('./data_w17.js'),
  require('./data_w21.js'),
  require('./data_w25.js'),
  require('./data_w29.js'),
  require('./data_w33.js'),
  require('./data_w37.js'),
  require('./data_w41.js'),
  require('./data_w45.js'),
  require('./data_w49.js')
];

// 短码 → 引擎 speaker id（与 utils/npc.js、dialogue 页 FALLBACK 对齐）
const SPK = {
  n: 'narrator',
  you: 'you',
  ada: 'ada', xl: 'xiaolin', xy: 'xingye', az: 'azhe',
  nq: 'nanqiao', xm: 'xiaoman', zy: 'zhiyuan', ws: 'wenshan', yy: 'ayou'
};

const WEEKS = {};
CHUNKS.forEach((c) => Object.keys(c).forEach((w) => { WEEKS[w] = c[w]; }));

function segOf(id) {
  const dot = id.indexOf('.');
  if (dot < 1) return null;
  const w = WEEKS[id.slice(0, dot)];
  return (w && w[id.slice(dot + 1)]) || null;
}

// 展开一个段 → { nodes: [node...], entry: nodeId }（链式 next 已接好）
function build(id) {
  const seg = segOf(id);
  if (!seg) return null;
  const nodes = [];
  let auto = 0;
  const mk = (speaker, text, expression) => {
    const node = {
      node_id: id + '#' + (++auto),
      speaker,
      // O2：表情通道接通剧本行可选第三元素（旧二元组行不受影响）；表情标注属内容侧待办
      expression: expression || '',
      text: text || '',
      choices: [],
      next: null,
      on_complete: null
    };
    nodes.push(node);
    return node;
  };
  let tail = null;           // 主线链尾（选项挂在它身上）
  let pendingConverge = [];  // [{choice, branchTail}] 等下一主线节点来回填

  (seg.rows || []).forEach((row) => {
    if (row[0] === '?') {
      if (!tail) tail = mk('narrator', '');
      const choices = [];
      row[1].forEach((block, bi) => {
        const body = block[1] || [];
        const choice = {
          choice_id: id + '_C' + (bi + 1),
          text: block[0],
          response: '',
          response_expression: '',
          next: null
        };
        if (!body.length) {
          choice.response = choice.text; // 空分支：选项句即回应
          pendingConverge.push({ choice, branchTail: null });
        } else {
          const bn = body.map((r) => mk(SPK[r[0]] || r[0], r[1], r[2]));
          // 串成分支链
          for (let k = 0; k < bn.length - 1; k++) bn[k].next = bn[k + 1].node_id;
          choice.response = bn[0].text;            // 首行作为选项回应
          choice.next = bn.length > 1 ? bn[1].node_id : null; // 首行不重复展示
          pendingConverge.push({ choice, branchTail: bn[bn.length - 1] });
        }
        choices.push(choice);
      });
      tail.choices = choices;
      return;
    }
    const node = mk(SPK[row[0]] || row[0], row[1], row[2]);
    if (tail) {
      tail.next = node.node_id;
      // 回填：分支尾汇合到本节点；单行分支的选项也直接指向本节点
      pendingConverge.forEach(({ choice, branchTail }) => {
        if (branchTail) branchTail.next = node.node_id;
        if (!choice.next) choice.next = node.node_id;
      });
      pendingConverge = [];
    }
    tail = node;
  });

  // 段尾收束：还有未回填的（分支直到段尾）
  pendingConverge.forEach(({ choice, branchTail }) => {
    if (branchTail) { branchTail.next = null; if (!choice.next) choice.next = branchTail.node_id; }
  });
  return { nodes, entry: nodes.length ? nodes[0].node_id : null };
}

module.exports = { build, segOf, WEEKS };
