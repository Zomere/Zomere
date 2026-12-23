// 节气手记卡（岁时来信）：Canvas 2d 绘制与保存
// scene（主角之家入口）与 world（当天开屏弹出）共用，避免两份绘制代码漂移
// 卡面 = assets/terms 无字背景图 + 按素材包「文字安全区」(x:10%~90%, y:7%~43%) 动态合成的正式文案

// canvas: canvas 节点；W/H: CSS 像素尺寸；term: solar-terms.currentTerm()/personalize() 结果；player: { nickname, avatar, date }
// done: 绘制完成回调（背景图异步加载完成后触发），用于生成预览临时文件
function paint(canvas, W, H, term, player, done) {
  const ctx = canvas.getContext('2d');
  const dpr = (wx.getWindowInfo ? wx.getWindowInfo() : wx.getSystemInfoSync()).pixelRatio || 2;
  canvas.width = W * dpr;
  canvas.height = H * dpr;
  ctx.scale(dpr, dpr);

  const t = term, pl = player || {};
  const s = W / 270; // 版式按 270 宽设计，等比缩放

  // ── 底色兜底（图片加载前/失败时也保证可读）──
  const bg = ctx.createLinearGradient(0, 0, 0, H);
  bg.addColorStop(0, '#31465e');
  bg.addColorStop(0.5, '#22374f');
  bg.addColorStop(1, '#152a41');
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, W, H);

  // ── 无字背景图（3:4 cover 铺满卡面，左右轻微裁切）──
  drawBackground(canvas, ctx, W, H, t.img, () => { drawOverlay(ctx, W, H, s, t, pl); done && done(); });
}

function drawBackground(canvas, ctx, W, H, src, done) {
  let painted = false;
  const finish = () => { if (!painted) { painted = true; done(); } };
  try {
    const img = canvas.createImage();
    img.onload = () => {
      // cover：等比放大到盖满 W×H，居中裁切
      const scale = Math.max(W / img.width, H / img.height);
      const dw = img.width * scale, dh = img.height * scale;
      ctx.drawImage(img, (W - dw) / 2, (H - dh) / 2, dw, dh);
      finish();
    };
    img.onerror = finish; // 图片异常时保留兜底渐变，卡片不至于空白
    img.src = src;
    // 兜底：极端情况下 800ms 后仍没回调也先画字
    setTimeout(finish, 800);
  } catch (e) { finish(); }
}

// ── 文字层（定稿：干净版式）──
// 只保留四个元素：节气名 / 一句引文+出处 / 底部米纸信笺带（致意+寄语）/ 日期落款。
// 信笺带改为暖米纸 + 深棕字（对比度最高），不再是半透明灰蓝面板。
function drawOverlay(ctx, W, H, s, t, pl) {
  const px = (n) => Math.round(n * s * 10) / 10;
  // 楷体族：iOS 用 Kaiti SC，安卓回退 serif；节气卡整体书卷气
  const KAI = '"Kaiti SC","STKaiti","KaiTi","楷体",serif';

  // 顶部轻压暗：只保证节气名可读，几乎不改变画面
  const top = ctx.createLinearGradient(0, 0, 0, H * 0.34);
  top.addColorStop(0, 'rgba(14,20,34,0.30)');
  top.addColorStop(1, 'rgba(14,20,34,0)');
  ctx.fillStyle = top;
  ctx.fillRect(0, 0, W, H * 0.34);

  ctx.textAlign = 'center';

  // ── 节气名（大字 + 投影）──
  ctx.shadowColor = 'rgba(0,0,0,0.55)';
  ctx.shadowBlur = px(8);
  ctx.shadowOffsetY = px(2);
  ctx.fillStyle = '#ffe9c0';
  ctx.font = 'bold ' + px(36) + 'px ' + KAI;
  ctx.fillText(t.name, W / 2, H * 0.10);

  // ── 一句引文 + 出处 ──
  ctx.shadowColor = 'rgba(0,0,0,0.62)';
  ctx.lineWidth = px(2.2);
  ctx.strokeStyle = 'rgba(42,32,18,0.6)';
  ctx.lineJoin = 'round';
  ctx.font = px(16.5) + 'px ' + KAI;
  ctx.fillStyle = '#fff4d6';
  const qy = wrapText(ctx, t.quote, W / 2, H * 0.10 + px(38), W * 0.84, px(24), 2, true);
  ctx.strokeStyle = 'transparent';
  ctx.font = px(10) + 'px ' + KAI;
  ctx.fillStyle = 'rgba(255,244,218,0.92)';
  ctx.fillText(t.credit, W / 2, H * 0.10 + px(36) + qy * px(22) + px(10));
  ctx.shadowColor = 'transparent';
  ctx.shadowBlur = 0;
  ctx.shadowOffsetY = 0;

  // ── 底部寄语：不加任何面板，文字直接落在画面上。
  //    暖白字 + 深色投影 + 细描边（电影字幕式）：亮色画面上依然清晰，且不遮画 ──
  let y = H - px(118);
  ctx.textAlign = 'center';
  ctx.shadowColor = 'rgba(0,0,0,0.8)';
  ctx.shadowBlur = px(6);
  ctx.shadowOffsetY = px(2);
  ctx.lineWidth = px(2.6);
  ctx.strokeStyle = 'rgba(28,20,10,0.9)';
  ctx.lineJoin = 'round';
  if (pl.nickname) {
    ctx.fillStyle = '#ffd98a';
    ctx.font = 'bold ' + px(13.5) + 'px ' + KAI;
    ctx.strokeText('致 ' + pl.nickname, W / 2, y);
    ctx.fillText('致 ' + pl.nickname, W / 2, y);
    y += px(22);
  }
  // 寄语 + 祝福合并为一段：最多 4 行（有昵称时），绝不压到底部日期行
  ctx.fillStyle = '#ffdf9e'; // 金黄寄语：与致语同色系，深描边保证亮部可读
  ctx.font = px(11) + 'px ' + KAI;
  const maxLines = pl.nickname ? 4 : 5;
  const body = (t.psych || '') + (t.bless ? ' ' + t.bless : '');
  wrapText(ctx, body, W / 2, y, W - px(44), px(16), maxLines, true);
  ctx.shadowColor = 'transparent';
  ctx.shadowBlur = 0;
  ctx.shadowOffsetY = 0;
  ctx.strokeStyle = 'transparent';

  // ── 日期（左）· 落款（右）：恢复描边再画，否则淡金在亮背景上发虚 ──
  ctx.font = px(9.5) + 'px ' + KAI;
  ctx.strokeStyle = 'rgba(40,30,16,0.85)';
  ctx.lineWidth = px(2.2);
  ctx.fillStyle = 'rgba(255,224,160,0.95)';
  ctx.textAlign = 'left';
  ctx.strokeText(pl.date || '', px(16), H - px(11));
  ctx.fillText(pl.date || '', px(16), H - px(11));
  ctx.textAlign = 'right';
  ctx.strokeText(t.signature || '栖光镇 · 岁时来信', W - px(16), H - px(11));
  ctx.fillText(t.signature || '栖光镇 · 岁时来信', W - px(16), H - px(11));
}

// 自动换行，返回实际行数；stroke=true 时每行加深色描边（亮背景可读）
function wrapText(ctx, text, x, y, maxW, lineH, maxLines, stroke) {
  let line = '', lines = [];
  for (const ch of String(text || '')) {
    if (ctx.measureText(line + ch).width > maxW) {
      lines.push(line);
      line = ch;
      if (lines.length >= maxLines) break;
    } else line += ch;
  }
  if (lines.length < maxLines && line) lines.push(line);
  if (lines.length >= maxLines && lines[maxLines - 1].length && lines[maxLines - 1] + '…' !== lines[maxLines - 1]) {
    lines[maxLines - 1] = lines[maxLines - 1].slice(0, Math.max(0, lines[maxLines - 1].length - 1)) + '…';
  }
  lines.forEach((l, i) => {
    if (stroke) ctx.strokeText(l, x, y + i * lineH);
    ctx.fillText(l, x, y + i * lineH);
  });
  return lines.length;
}

function roundRect(ctx, x, y, w, h, r) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}

// 生成卡片临时文件（点卡放大预览用）；cb(tempFilePath)，失败回调空串
function toTempFile(canvas, cb) {
  if (!canvas) { cb(''); return; }
  wx.canvasToTempFilePath({
    canvas,
    success: (res) => cb(res.tempFilePath),
    fail: () => cb('')
  });
}

// 保存网络图片（后端渲染成品卡）到相册：先下载临时文件再入相册，权限引导与 save 一致
function saveUrl(url) {
  if (!url) return;
  wx.downloadFile({
    url,
    success: (res) => {
      if (res.statusCode !== 200) { wx.showToast({ title: '卡片下载失败，再试一次', icon: 'none' }); return; }
      _saveToAlbum(res.tempFilePath);
    },
    fail: () => wx.showToast({ title: '卡片下载失败，再试一次', icon: 'none' })
  });
}

function _saveToAlbum(filePath) {
  wx.saveImageToPhotosAlbum({
    filePath,
    success: () => wx.showToast({ title: '已存入相册', icon: 'success' }),
    fail: (err) => {
      if (err.errMsg && err.errMsg.indexOf('auth') >= 0) {
        wx.showModal({
          title: '需要相册权限',
          content: '打开"添加到相册"权限后，就能把节气卡保存下来啦',
          confirmText: '去设置',
          success: (r) => { if (r.confirm) wx.openSetting(); }
        });
      } else {
        wx.showToast({ title: '保存未完成，再试一次', icon: 'none' });
      }
    }
  });
}

// 保存 Canvas 绘制的卡到相册（远程成品卡未就绪时的兜底）
function save(canvas) {
  if (!canvas) return;
  wx.canvasToTempFilePath({
    canvas,
    success: (res) => _saveToAlbum(res.tempFilePath),
    fail: () => wx.showToast({ title: '卡片生成失败，再试一次', icon: 'none' })
  });
}

module.exports = { paint, save, saveUrl, toTempFile };
