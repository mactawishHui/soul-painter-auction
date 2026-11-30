// HTML5 Canvas 导出《灵魂画手拍卖行 v2.24 · 真迹收藏手账证 PNG》（8位 AI 立绘大冤种金主/铁面拒拍王勋章 × 局内 AI 战绩统计）

const JUDGE_IDS = new Set([
  "ajing",
  "laolin",
  "xiaochen",
  "shuangshuang",
  "qianlao",
  "wangzong",
  "yebanxian",
  "juzuo",
]);

function loadImg(src) {
  return new Promise((resolve) => {
    if (!src || (!src.startsWith("data:image/") && !src.startsWith("/static/"))) {
      return resolve(null);
    }
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => resolve(null);
    img.src = src;
  });
}

function judgePortraitUrl(judgeId) {
  if (!judgeId || !JUDGE_IDS.has(judgeId)) return null;
  return `/static/assets/judges/${judgeId}.png?v=2.6.0`;
}

function drawCircularPortrait(ctx, img, cx, cy, r, ringColor = "#e8b94a", fallbackText = "🎭") {
  ctx.save();
  ctx.beginPath();
  ctx.arc(cx, cy, r, 0, Math.PI * 2);
  ctx.closePath();
  ctx.fillStyle = "#141824";
  ctx.fill();
  ctx.clip();

  if (img) {
    ctx.drawImage(img, cx - r, cy - r, r * 2, r * 2);
  } else {
    ctx.fillStyle = "#cbd5e1";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.font = `700 ${Math.round(r * 0.9)}px 'PingFang SC', sans-serif`;
    ctx.fillText(fallbackText, cx, cy);
  }
  ctx.restore();

  ctx.save();
  ctx.beginPath();
  ctx.arc(cx, cy, r, 0, Math.PI * 2);
  ctx.strokeStyle = ringColor;
  ctx.lineWidth = Math.max(2, Math.round(r * 0.09));
  ctx.stroke();
  ctx.restore();
}

function wrapChineseText(ctx, text, x, y, maxWidth, lineHeight, maxLines = 4) {
  let line = "";
  let cy = y;
  let lineCount = 0;
  const chars = Array.from(String(text || ""));
  for (let i = 0; i < chars.length; i++) {
    const ch = chars[i];
    const test = line + ch;
    if (ctx.measureText(test).width > maxWidth && line.length > 0) {
      if (lineCount >= maxLines - 1) {
        const trimmed = line.slice(0, Math.max(1, line.length - 1)) + "…";
        ctx.fillText(trimmed, x, cy);
        return cy + lineHeight;
      }
      ctx.fillText(line, x, cy);
      line = ch;
      cy += lineHeight;
      lineCount++;
    } else {
      line = test;
    }
  }
  if (line) {
    ctx.fillText(line, x, cy);
    cy += lineHeight;
  }
  return cy;
}

export async function renderCertificateCanvas(canvas, state) {
  const cert = state.certificate;
  if (!cert) return;

  const W = 960;
  const H = 1280;
  canvas.width = W;
  canvas.height = H;
  const ctx = canvas.getContext("2d");

  const lots = state.lots || [];
  const neededIds = new Set(["ajing"]);
  if (cert.top_patron_id) neededIds.add(cert.top_patron_id);
  if (cert.strictest_judge_id) neededIds.add(cert.strictest_judge_id);
  for (let i = 0; i < 3; i++) {
    if (lots[i]?.highest_bidder_id) neededIds.add(lots[i].highest_bidder_id);
  }

  const portraitEntries = await Promise.all(
    [...neededIds].map(async (jid) => [jid, await loadImg(judgePortraitUrl(jid))])
  );
  const portraitMap = Object.fromEntries(portraitEntries);
  const lotImgs = await Promise.all([0, 1, 2].map((i) => loadImg(lots[i]?.image_data_url)));

  // Warm museum journal cream background
  const bg = ctx.createLinearGradient(0, 0, 0, H);
  bg.addColorStop(0, "#fdf8ee");
  bg.addColorStop(1, "#f4ead4");
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, W, H);

  // Subtle Japanese hand-journal dot grid
  ctx.fillStyle = "rgba(160, 125, 65, 0.14)";
  for (let gx = 44; gx < W - 44; gx += 28) {
    for (let gy = 44; gy < H - 44; gy += 28) {
      ctx.beginPath();
      ctx.arc(gx, gy, 1.3, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  // Double antique gold border
  ctx.strokeStyle = "#b5832d";
  ctx.lineWidth = 4;
  ctx.strokeRect(24, 24, W - 48, H - 48);
  ctx.strokeStyle = "rgba(181, 131, 45, 0.45)";
  ctx.lineWidth = 1.5;
  ctx.strokeRect(34, 34, W - 68, H - 68);

  // Header
  ctx.fillStyle = "#1a1816";
  ctx.font = "800 36px 'PingFang SC', 'Microsoft YaHei', serif";
  ctx.textAlign = "center";
  ctx.fillText("🏛️ 灵魂画手拍卖行 · 真迹收藏手账证", W / 2, 92);

  ctx.fillStyle = "#7c5b24";
  ctx.font = "600 17px 'PingFang SC', 'Microsoft YaHei', sans-serif";
  ctx.fillText(`日期 ${cert.date_label}  ｜  灵魂画师：${cert.artist_name}  ｜  魔搭 AI+∞ 参赛实录`, W / 2, 128);

  // Revenue & Stage Hero Box
  ctx.fillStyle = "#181924";
  ctx.beginPath();
  ctx.roundRect(56, 152, W - 112, 126, 18);
  ctx.fill();
  ctx.strokeStyle = "#e8b94a";
  ctx.lineWidth = 2;
  ctx.stroke();

  const totalRev = Number(cert.total_lifetime_revenue ?? cert.total_revenue ?? 0);
  const stagesCleared = Number(cert.stages_cleared ?? 0);
  const endingCash = Number(cert.ending_wallet_cash ?? 0);

  ctx.textAlign = "left";
  ctx.fillStyle = "#cbd5e1";
  ctx.font = "600 16px 'PingFang SC', sans-serif";
  ctx.fillText("生涯累计总成交额", 88, 190);
  ctx.fillStyle = "#facc15";
  ctx.font = "900 44px 'PingFang SC', sans-serif";
  ctx.fillText(`¥${totalRev.toLocaleString()}`, 86, 248);

  ctx.textAlign = "right";
  ctx.fillStyle = "#94a3b8";
  ctx.font = "600 15px 'PingFang SC', sans-serif";
  ctx.fillText("获得殿堂称号", W - 88, 190);
  ctx.fillStyle = "#38bdf8";
  ctx.font = "800 23px 'PingFang SC', sans-serif";
  ctx.fillText(cert.artist_rank || "野生灵魂画手", W - 88, 226);
  ctx.fillStyle = stagesCleared >= 1 ? "#4ade80" : "#fb7185";
  ctx.font = "700 15.5px 'PingFang SC', sans-serif";
  ctx.fillText(
    `连克 ${stagesCleared} 关  ｜  结余现金 ¥${endingCash.toLocaleString()}`,
    W - 88,
    258
  );

  // Top 3 Paintings Gallery
  const cardW = 264;
  const cardH = 290;
  const gap = 28;
  const startX = (W - (cardW * 3 + gap * 2)) / 2;
  const cardY = 298;

  for (let i = 0; i < 3; i++) {
    const lot = lots[i];
    const x = startX + i * (cardW + gap);

    ctx.fillStyle = "#ffffff";
    ctx.beginPath();
    ctx.roundRect(x, cardY, cardW, cardH, 14);
    ctx.fill();
    ctx.strokeStyle = "#d4a348";
    ctx.lineWidth = 2;
    ctx.stroke();

    if (!lot) {
      ctx.fillStyle = "#faf5e8";
      ctx.fillRect(x + 12, cardY + 12, cardW - 24, 166);
      ctx.fillStyle = "#94a3b8";
      ctx.textAlign = "center";
      ctx.font = "600 15px 'PingFang SC', sans-serif";
      ctx.fillText("虚位以待", x + cardW / 2, cardY + 102);
      continue;
    }

    const img = lotImgs[i];
    ctx.fillStyle = "#fffdf7";
    ctx.fillRect(x + 12, cardY + 12, cardW - 24, 166);
    if (img) {
      ctx.drawImage(img, x + 12, cardY + 12, cardW - 24, 166);
    }
    ctx.strokeStyle = "rgba(181,131,45,0.4)";
    ctx.lineWidth = 1;
    ctx.strokeRect(x + 12, cardY + 12, cardW - 24, 166);

    ctx.textAlign = "left";
    ctx.fillStyle = "#1e293b";
    ctx.font = "800 15px 'PingFang SC', sans-serif";
    const titleStr = String(lot.prompt_title || "无题");
    const shortTitle = titleStr.length > 12 ? titleStr.slice(0, 11) + "…" : titleStr;
    ctx.fillText(`S${lot.stage_num || 1} ${shortTitle}`, x + 14, cardY + 204);

    ctx.fillStyle = "#64748b";
    ctx.font = "600 13px 'PingFang SC', sans-serif";
    ctx.fillText(lot.abstract_vibe || "灵魂抽象派", x + 14, cardY + 228);

    ctx.fillStyle = lot.sold ? "#b45309" : "#94a3b8";
    ctx.font = "900 21px 'PingFang SC', sans-serif";
    ctx.fillText(lot.sold ? `¥${Number(lot.highest_bid || 0).toLocaleString()}` : "遗憾流拍", x + 14, cardY + 264);

    if (lot.sold && lot.highest_bidder_id && portraitMap[lot.highest_bidder_id]) {
      ctx.textAlign = "right";
      ctx.fillStyle = "#475569";
      ctx.font = "700 13px 'PingFang SC', sans-serif";
      ctx.fillText(lot.highest_bidder_name || "神秘人", x + cardW - 42, cardY + 262);
      drawCircularPortrait(
        ctx,
        portraitMap[lot.highest_bidder_id],
        x + cardW - 24,
        cardY + 257,
        12,
        "#d4a348",
        "👑"
      );
    } else {
      ctx.textAlign = "right";
      ctx.fillStyle = "#475569";
      ctx.font = "700 13px 'PingFang SC', sans-serif";
      ctx.fillText(lot.sold ? `${lot.highest_bidder_name}` : "无人接盘", x + cardW - 14, cardY + 262);
    }
  }

  // Judge Awards Strip (Top Patron MVP + Strictest Judge Raspberry!)
  const awardY = 606;
  const awardH = 112;
  const awardW = 412;

  // Left Award Card: Top Patron (大冤种金主)
  ctx.fillStyle = "#1d1a27";
  ctx.beginPath();
  ctx.roundRect(56, awardY, awardW, awardH, 16);
  ctx.fill();
  ctx.strokeStyle = "#f59e0b";
  ctx.lineWidth = 2;
  ctx.stroke();

  drawCircularPortrait(
    ctx,
    cert.top_patron_id ? portraitMap[cert.top_patron_id] : null,
    114,
    awardY + awardH / 2,
    36,
    "#fbbf24",
    "💸"
  );
  ctx.textAlign = "left";
  ctx.fillStyle = "#fbbf24";
  ctx.font = "800 13.5px 'PingFang SC', sans-serif";
  ctx.fillText("👑 本局大冤种金主", 164, awardY + 34);
  ctx.fillStyle = "#f8fafc";
  ctx.font = "900 22px 'PingFang SC', sans-serif";
  ctx.fillText(cert.top_patron_name || "暂无金主", 164, awardY + 65);
  ctx.fillStyle = "#cbd5e1";
  ctx.font = "600 14px 'PingFang SC', sans-serif";
  const patronSpent = Number(cert.top_patron_spent || 0);
  ctx.fillText(
    patronSpent > 0 ? `累计掏腰包 ¥${patronSpent.toLocaleString()}` : "本局暂无成交记录",
    164,
    awardY + 92
  );

  // Right Award Card: Strictest Judge (铁面拒拍王)
  const rightAwardX = W - 56 - awardW;
  ctx.fillStyle = "#151d2b";
  ctx.beginPath();
  ctx.roundRect(rightAwardX, awardY, awardW, awardH, 16);
  ctx.fill();
  ctx.strokeStyle = "#38bdf8";
  ctx.lineWidth = 2;
  ctx.stroke();

  drawCircularPortrait(
    ctx,
    cert.strictest_judge_id ? portraitMap[cert.strictest_judge_id] : null,
    rightAwardX + 58,
    awardY + awardH / 2,
    36,
    "#38bdf8",
    "🧊"
  );
  ctx.textAlign = "left";
  ctx.fillStyle = "#38bdf8";
  ctx.font = "800 13.5px 'PingFang SC', sans-serif";
  ctx.fillText("🧊 铁面拒拍王", rightAwardX + 108, awardY + 34);
  ctx.fillStyle = "#f8fafc";
  ctx.font = "900 22px 'PingFang SC', sans-serif";
  ctx.fillText(cert.strictest_judge_name || "全员真香", rightAwardX + 108, awardY + 65);
  ctx.fillStyle = "#cbd5e1";
  ctx.font = "600 14px 'PingFang SC', sans-serif";
  const refCount = Number(cert.strictest_judge_refusals || 0);
  ctx.fillText(
    refCount > 0 ? `冷酷翻白眼 PASS ¥0 × ${refCount} 次` : "居然一次都没拒拍",
    rightAwardX + 108,
    awardY + 92
  );

  // Ah-Jing's Roast Diary + AI Engine Badges
  const diaryY = 736;
  const diaryH = 290;
  ctx.fillStyle = "#fffaf0";
  ctx.beginPath();
  ctx.roundRect(56, diaryY, W - 112, diaryH, 16);
  ctx.fill();
  ctx.strokeStyle = "rgba(181, 131, 45, 0.55)";
  ctx.lineWidth = 2;
  ctx.stroke();

  drawCircularPortrait(ctx, portraitMap.ajing, 108, diaryY + 42, 24, "#0284c7", "🐋");
  ctx.textAlign = "left";
  ctx.fillStyle = "#0f172a";
  ctx.font = "800 21px 'PingFang SC', sans-serif";
  ctx.fillText("阿鲸的赛后毒舌手账（dsh_pet 活人引擎）", 144, diaryY + 49);

  ctx.fillStyle = "#334155";
  ctx.font = "500 18.5px 'PingFang SC', sans-serif";
  wrapChineseText(ctx, cert.roast_diary, 84, diaryY + 92, W - 168, 30, 4);

  // 4 AI Tech Stat Pills along bottom of diary card
  const st = cert.stats_summary || {};
  const pills = [
    { label: `🧠 记忆回调 ${Number(st.memory_callbacks || 0)}`, bg: "#ede9fe", fg: "#5b21b6", bd: "#c4b5fd" },
    { label: `🧹 洗AI腔 ${Number(st.cliches_washed || 0)}`, bg: "#fef3c7", fg: "#92400e", bd: "#fcd34d" },
    { label: `🎭 热梗交锋 ${Number(st.meme_hits || 0)}`, bg: "#dbeafe", fg: "#1e40af", bd: "#93c5fd" },
    { label: `🚀 猛涨/嘴替 ${Number(st.surges || 0)}/${Number(st.banters || 0)}`, bg: "#fee2e2", fg: "#991b1b", bd: "#fca5a5" },
  ];
  const pillW = 190;
  const pillGap = 14;
  let px = 84;
  const py = diaryY + 230;
  ctx.font = "700 13.5px 'PingFang SC', sans-serif";
  for (const p of pills) {
    ctx.fillStyle = p.bg;
    ctx.beginPath();
    ctx.roundRect(px, py, pillW, 36, 10);
    ctx.fill();
    ctx.strokeStyle = p.bd;
    ctx.lineWidth = 1.5;
    ctx.stroke();

    ctx.fillStyle = p.fg;
    ctx.textAlign = "center";
    ctx.fillText(p.label, px + pillW / 2, py + 23);
    px += pillW + pillGap;
  }

  // Official Red Wax Seal Stamp (well clear of footer text!)
  ctx.save();
  ctx.translate(W - 155, 1134);
  ctx.rotate(-0.18);
  ctx.strokeStyle = "#dc2626";
  ctx.lineWidth = 4;
  ctx.beginPath();
  ctx.arc(0, 0, 62, 0, Math.PI * 2);
  ctx.stroke();
  ctx.beginPath();
  ctx.arc(0, 0, 52, 0, Math.PI * 2);
  ctx.stroke();
  ctx.fillStyle = "#dc2626";
  ctx.textAlign = "center";
  ctx.font = "900 20px 'PingFang SC', serif";
  ctx.fillText("真迹认证", 0, -4);
  ctx.font = "700 13px 'PingFang SC', serif";
  ctx.fillText("灵魂画手拍卖行", 0, 20);
  ctx.restore();

  // Footer (max x < 720, safely clear of seal at x=805)
  ctx.textAlign = "left";
  ctx.fillStyle = "#475569";
  ctx.font = "700 15.5px 'PingFang SC', sans-serif";
  ctx.fillText(`全场标王：${cert.most_expensive_lot}`, 64, 1084);
  ctx.fillStyle = "#64748b";
  ctx.font = "600 14.5px 'PingFang SC', sans-serif";
  ctx.fillText("PixiJS 60FPS 舞台 × 8位 AI 立绘 × Qwen-VL 多模态 × Balatro 词条博弈", 64, 1120);
  ctx.fillStyle = "#94a3b8";
  ctx.font = "500 13.5px 'PingFang SC', sans-serif";
  ctx.fillText("ModelScope 魔搭 AI+∞ 第三期「AI造游戏」开源作品 v2.24 · 保存图片晒出你的天价抽象画！", 64, 1188);
}
