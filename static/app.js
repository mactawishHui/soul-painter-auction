// 《灵魂画手拍卖行 v2.24》主控模块（舞台拒拍态精准收尾 × 反水逆转加价 × 全色域遥测对齐）

import { AuctionStageEngine } from "/static/stage_engine.js?v=2.24.0";
import { CanvasStudio, FULL_PALETTE } from "/static/canvas_studio.js?v=2.24.0";
import { soundEngine } from "/static/audio.js?v=2.11.0";
import { renderMemeStickerHTML } from "/static/memes.js?v=2.1.0";
import { renderCertificateCanvas } from "/static/certificate_card.js?v=2.24.0";

const GUIDE_DISMISSED_KEY = "soul_auction_v2_guide_dismissed";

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

function judgeAvatarImg(judgeId, cls = "judge-mini-avatar") {
  if (!judgeId || !JUDGE_IDS.has(judgeId)) return "";
  return `<img class="${cls}" src="/static/assets/judges/${escHtml(judgeId)}.png?v=2.6.0" alt="" loading="lazy" />`;
}

const CFG_KEY = "soul_auction_v2_cfg";
const BUFF_LABELS = {
  gold_frame: { icon: "🖼️", name: "鎏金画框", short: "画框", badge: "+13 · ×1.30", desc: "全体评委兴趣+13，基础估价+30%" },
  champagne: { icon: "🍷", name: "微醺香槟", short: "香槟", badge: "-14门槛 · +20FOMO", desc: "挑剔门槛-14，抬杠冲动+20" },
  ghost_painter: { icon: "🧑‍🎨", name: "美院枪手", short: "枪手", badge: "+65% · ⚠️22%", desc: "自动代画神作（估价+65%），22%概率被验牌识破" },
};
const CURATOR_TAG_ICONS = {
  "整活抽象": "🤡",
  "狂野表现": "🔥",
  "极简留白": "🖤",
  "富贵波普": "💎",
  "学院写实": "🏛️",
  "赛博玄学": "🔮",
};
const SHOP_COLOR_DOTS = {
  acrylic_colors: ["#ef4444", "#f59e0b", "#fde047", "#22c55e", "#3b82f6", "#ec4899"],
  gold_foil: ["#fde047", "#b45309", "#a855f7"],
};

const $ = (id) => document.getElementById(id);

let stage = null;
let studio = null;
let gameState = null;

// Drawing UI state
let selectedCuratorTag = "整活抽象";
let activeBuffs = new Set();

// Live Auction Sequencer & Countdown state
let auctionRunId = 0;
let beatQueue = [];
let isPlayingBeats = false;
let beatTimerHandle = null;
let countdownHandle = null;
let countdownSec = 8.0;
let countdownActive = false;
let lastTickStage = 0; // 0: normal, 1: 一次, 2: 二次, 3: 三次
let liveDisplayBid = 0;
let liveDisplayLeader = "";
let liveDisplayLeaderId = "";
let liveBidLevel = 0;
let liveSurgeCount = 0;
let isSettling = false;
let isLiveActionPending = false;
let isTransitionPending = false;
let sessionEpoch = 0;
let lastClearFanfareStage = 0;
let bubbleElsByActor = new Map();
let inspectTipTimer = null;
let lastDrawingVibes = new Map();
let priceAnimFrame = null;
let cutinTimer = null;

// ==================== API Helper ====================
async function api(path, method = "GET", body = null) {
  const opts = { method, headers: {} };
  if (body !== null) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  const resp = await fetch(path, opts);
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    throw new Error(data.detail || `请求失败 (${resp.status})`);
  }
  return data;
}

function loadSavedConfig() {
  try {
    return JSON.parse(localStorage.getItem(CFG_KEY) || "{}");
  } catch {
    return {};
  }
}

function showToast(msg, duration = 2600) {
  const stack = $("toast-stack");
  while (stack.children.length >= 2) {
    stack.firstElementChild.remove();
  }
  const el = document.createElement("div");
  el.className = "toast";
  el.textContent = msg;
  stack.appendChild(el);
  setTimeout(() => {
    el.style.opacity = "0";
    el.style.transition = "opacity 0.25s";
    setTimeout(() => el.remove(), 260);
  }, duration);
}

function escHtml(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

// ==================== Boot & Session ====================
async function boot() {
  stage = new AuctionStageEngine($("pixi-mount"), handlePuppetClick);
  await stage.init();

  studio = new CanvasStudio($("draw-canvas"), updateTelemetryUI, (tool) => soundEngine.playBrushScratch(tool));
  bindStaticEvents();
  await startNewGame();
}

async function startNewGame() {
  sessionEpoch += 1;
  const epoch = sessionEpoch;
  stopLiveAuctionLoops();
  isTransitionPending = false;
  lastClearFanfareStage = 0;
  clearBubbles();
  hideInspectTip();
  $("modal-certificate").classList.add("hidden");
  $("modal-history").classList.add("hidden");

  const savedCfg = loadSavedConfig();
  const hasOverride = savedCfg.api_key || savedCfg.base_url || savedCfg.vlm_model || savedCfg.text_model;

  try {
    const state = await api("/api/games", "POST", {
      artist_name: "灵魂画手",
      vlm_override: hasOverride ? savedCfg : null,
    });
    if (epoch !== sessionEpoch) return;
    activeBuffs.clear();
    applyState(state, { resetCanvas: true });
    showToast("🏛️ 开拍！点台下评委看喜好，冲目标现金吧！");
  } catch (err) {
    if (epoch !== sessionEpoch) return;
    showToast(`初始化失败：${err.message}`, 4000);
  }
}

// ==================== State Rendering ====================
function applyState(state, opts = {}) {
  gameState = state;

  // 1. Top HUD
  const shortStage = String(state.stage_name || "").replace(/^第(\d+)关\s*·\s*/, "S$1 · ");
  const stageEl = $("hud-stage-name");
  stageEl.textContent = shortStage;
  stageEl.title = state.stage_name;
  $("hud-lot-pill").textContent = `🎨 ${state.lot_in_stage}/${state.max_lots_per_stage}`;
  $("hud-strict-pill").textContent = `🧐 ≥${state.stage_strictness}`;

  const modPill = $("hud-modifier-pill");
  const mod = state.stage_modifier;
  const nextMod = state.next_stage_modifier;
  if (mod) {
    modPill.textContent = `${mod.icon} ${mod.name}`;
    modPill.classList.add("active-mod");
    modPill.style.setProperty("--mod-color", mod.badge_color || "#f5c542");
    modPill.title = `${mod.name}：${mod.desc}`;
  } else {
    modPill.textContent = "🌱 热身";
    modPill.classList.remove("active-mod");
    modPill.style.removeProperty("--mod-color");
    modPill.title = nextMod
      ? `第1关常规热身 · 下关预告：${nextMod.icon} ${nextMod.name}（${nextMod.short_rule}）`
      : "第1关常规热身";
  }

  const pct = Math.min(100, Math.round((state.wallet_cash / Math.max(1, state.stage_quota)) * 100));
  const gap = Math.max(0, state.stage_quota - state.wallet_cash);
  $("hud-quota-text").textContent = `¥${state.wallet_cash.toLocaleString()} / ¥${state.stage_quota.toLocaleString()}`;
  $("hud-quota-bar-fill").style.width = `${pct}%`;
  const gapBadge = $("hud-cash-gap");
  if (gapBadge) {
    gapBadge.textContent = gap === 0 ? "✅ 已达标" : `差 ¥${gap.toLocaleString()}`;
    gapBadge.classList.toggle("cleared", gap === 0);
  }
  $("history-count-badge").textContent = String((state.history || []).length);
  $("cfg-provider-status").textContent = `当前引擎：${state.vlm_provider_label}`;

  // 2. PixiJS Stage & Puppets
  stage.setStageTheme(state.stage_num);
  // During live auction beat playback, avoid spoiling final refused_lot state immediately
  if (state.phase === "auction_live" && opts.enterLiveAuction) {
    const cleanCols = state.collectors.map((c) => ({ ...c, refused_lot: false }));
    stage.setCollectors(cleanCols);
    stage.resetAllPuppetsIdle();
  } else {
    stage.setCollectors(state.collectors);
  }

  // 3. Toggle Phase Overlays
  $("phase-drawing").classList.toggle("hidden", state.phase !== "drawing");
  $("phase-auction").classList.toggle("hidden", state.phase !== "auction_live");
  $("phase-result").classList.toggle("hidden", state.phase !== "lot_result");
  $("phase-shop").classList.toggle("hidden", state.phase !== "shop");
  $("phase-gameover").classList.toggle("hidden", state.phase !== "game_over");

  if (state.phase === "drawing") {
    stopLiveAuctionLoops();
    clearBubbles();
    stage.resetAllPuppetsIdle();
    renderDrawingPhase(state, opts.resetCanvas);
    $("stage-hint-bar").textContent = "👆 点评委看雷区 · 🎨 对口味才举牌";
  } else if (state.phase === "auction_live") {
    $("stage-hint-bar").textContent = "👆 点评委打聚光灯 · ⚡ 空格/点击落槌";
    if (opts.enterLiveAuction) {
      startLiveAuctionPresentation(state);
    } else {
      updateLiveActionCounters(state);
    }
  } else if (state.phase === "lot_result") {
    stopLiveAuctionLoops();
    clearBubbles();
    const settledLot = state.current_lot;
    if (settledLot && settledLot.sold && settledLot.highest_bidder_id) {
      stage.lowerOtherPaddles(settledLot.highest_bidder_id);
      stage.setPuppetState(settledLot.highest_bidder_id, "bidding", settledLot.highest_bid || 0);
    } else {
      stage.lowerOtherPaddles("");
    }
    renderLotResultPhase(state);
    $("stage-hint-bar").textContent = state.stage_cleared
      ? "✅ 现金达标！可直通商店备战"
      : "🎨 继续画下一幅冲目标";
  } else if (state.phase === "shop") {
    stopLiveAuctionLoops();
    clearBubbles();
    renderShopPhase(state);
    $("stage-hint-bar").textContent = "💡 悬停卡片看详情 · ⚖️ 花钱扣现金";
  } else if (state.phase === "game_over") {
    stopLiveAuctionLoops();
    const sumEl = $("gameover-dock-summary");
    if (sumEl) {
      sumEl.textContent = `总营收 ¥${Number(state.lifetime_revenue || 0).toLocaleString()} · 通过 ${state.stages_cleared_total || 0} 关`;
    }
    $("stage-hint-bar").textContent = "🏆 本局收官！可随时重看手账证或重开";
    openCertificateModal(state);
  }
}

// ==================== Phase 1: Drawing Studio ====================
function parseHintChips(hintStr) {
  const raw = String(hintStr || "").replace(/^提示[：:]\s*/, "").replace(/或者/g, "、");
  return raw
    .split(/[、,，]/)
    .map((s) => s.trim())
    .filter((s) => s && s.length <= 10)
    .slice(0, 3);
}

function renderDrawingPhase(state, resetCanvas = false) {
  const lot = state.current_lot;
  const titleEl = $("prompt-title");
  titleEl.innerHTML = `${escHtml(lot.prompt_title)}${
    lot.is_dynamic_prompt ? `<span class="dyn-prompt-badge" title="动态元素混搭 / AI 实时出题">🧬 混搭</span>` : ""
  }`;
  titleEl.title = lot.prompt_hint || "";

  const rerollBtn = $("btn-reroll-prompt");
  if (rerollBtn) {
    const left = Number(state.reroll_left ?? 0);
    rerollBtn.textContent = `🔀 换题 (${left})`;
    rerollBtn.disabled = left <= 0;
  }

  const hintBox = $("prompt-hint");
  hintBox.title = lot.prompt_hint || "";
  const chips = parseHintChips(lot.prompt_hint);
  hintBox.innerHTML = chips.length
    ? chips.map((c) => `<span class="hint-chip">💡${escHtml(c)}</span>`).join("")
    : "";

  $("prompt-reserve").textContent = `🏷️ ¥${lot.reserve_price.toLocaleString()}`;

  studio.setUnlockedTools(state.unlocked_tools);
  studio.setEnabled(true);
  if (resetCanvas) {
    studio.setTool("pen");
    studio.clear(false);
    $("artwork-title-input").value = "";
    activeBuffs.clear();
  }

  // Filter out buffs no longer in inventory
  for (const b of Array.from(activeBuffs)) {
    if (!state.inventory || (state.inventory[b] || 0) <= 0) activeBuffs.delete(b);
  }

  // Ghost Painter button visibility
  const ghostCount = (state.inventory && state.inventory.ghost_painter) || 0;
  const ghostBtn = $("btn-ghost-draw");
  ghostBtn.classList.toggle("hidden", ghostCount <= 0);
  ghostBtn.textContent = `🧑‍🎨 ${ghostCount}`;

  renderPaletteAndTools(state.unlocked_tools);
  renderCuratorTags(state.curator_tags || []);
  renderBuffToggles(state.inventory || {});

  const modStrip = $("drawing-modifier-strip");
  if (state.stage_modifier) {
    const m = state.stage_modifier;
    const badges = (m.stat_badges && m.stat_badges.length ? m.stat_badges : [m.short_rule])
      .map((b) => `<span class="mod-stat-chip">${escHtml(b)}</span>`)
      .join("");
    modStrip.classList.remove("hidden");
    modStrip.style.setProperty("--mod-color", m.badge_color || "#f5c542");
    modStrip.title = `${m.name}：${m.desc}`;
    modStrip.innerHTML = `
      <span class="mod-badge">${m.icon} ${escHtml(m.name)}</span>
      <div class="mod-chips">${badges}</div>
    `;
  } else {
    modStrip.classList.add("hidden");
    modStrip.innerHTML = "";
    modStrip.title = "";
  }

  const guideEl = $("first-run-guide");
  if (guideEl) {
    let dismissed = false;
    try {
      dismissed = localStorage.getItem(GUIDE_DISMISSED_KEY) === "1";
    } catch {
      dismissed = false;
    }
    const showGuide = state.stage_num === 1 && state.lot_in_stage === 1 && !dismissed;
    guideEl.classList.toggle("hidden", !showGuide);
  }

  $("drawing-canvas-frame").classList.toggle("gold-framed", activeBuffs.has("gold_frame"));
  $("btn-submit-painting").disabled = false;
  $("btn-submit-painting").textContent = "🔨 上拍！";
  updateTelemetryUI(studio.getTelemetry());
}

function renderPaletteAndTools(unlocked) {
  const grid = $("palette-grid");
  grid.innerHTML = "";
  for (const sw of FULL_PALETTE) {
    const isUnlocked = unlocked.includes(sw.pack);
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `swatch-btn ${isUnlocked ? "" : "locked"} ${studio.color === sw.hex && isUnlocked ? "active" : ""}`;
    btn.style.background = sw.shimmer
      ? "linear-gradient(135deg, #fde047, #b45309, #fef08a)"
      : sw.hex;
    btn.title = isUnlocked
      ? `${sw.name}${sw.shimmer ? "（24K鎏金闪粉）" : ""}`
      : `🔒 ${sw.name} — 需在过关画材商店解锁`;
    if (!isUnlocked) {
      btn.textContent = "🔒";
    } else if (sw.shimmer) {
      btn.textContent = "✨";
    }
    btn.addEventListener("click", () => {
      if (!isUnlocked) {
        const packName = sw.pack === "gold_foil" ? "【24K 鎏金与玄紫墨】" : "【丙烯六色颜料】";
        showToast(`🔒 尚未解锁！请先通关后在商店购买 ${packName}`);
        return;
      }
      studio.setColor(sw.hex, sw.name, Boolean(sw.shimmer));
      renderPaletteAndTools(gameState.unlocked_tools);
      syncToolBarActive();
    });
    grid.appendChild(btn);
  }

  // Update Spray / Marker locks
  const hasSpray = unlocked.includes("spray_marker");
  document.querySelectorAll("#tool-bar .tool-btn").forEach((btn) => {
    const t = btn.dataset.tool;
    const locked = (t === "spray" || t === "marker") && !hasSpray;
    btn.classList.toggle("locked", locked);
    if (t === "spray") btn.textContent = locked ? "💨 🔒" : "💨 喷";
    if (t === "marker") btn.textContent = locked ? "🖍️ 🔒" : "🖍️ 荧";
  });
  syncToolBarActive();
}

function syncToolBarActive() {
  document.querySelectorAll("#tool-bar .tool-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.tool === studio.tool);
  });
}

function renderCuratorTags(tags) {
  const bar = $("curator-tag-bar");
  if (!tags.includes(selectedCuratorTag) && tags.length) selectedCuratorTag = tags[0];
  bar.innerHTML = "";
  for (const tag of tags) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `tag-chip ${tag === selectedCuratorTag ? "active" : ""}`;
    const icon = CURATOR_TAG_ICONS[tag] || "🏷️";
    btn.textContent = `${icon} ${tag}`;
    btn.addEventListener("click", () => {
      selectedCuratorTag = tag;
      renderCuratorTags(tags);
      if (studio) updateLiveDrawingJudgeReactions(studio.getTelemetry());
    });
    bar.appendChild(btn);
  }
}

function renderBuffToggles(inventory) {
  const bar = $("buff-toggle-bar");
  bar.innerHTML = "";
  const entries = Object.entries(inventory).filter(([, count]) => count > 0);
  if (!entries.length) return;
  for (const [key, count] of entries) {
    const meta = BUFF_LABELS[key] || { icon: "✨", name: key, short: key, badge: "", desc: "" };
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `buff-chip ${activeBuffs.has(key) ? "active" : ""}`;
    btn.title = `${meta.name}：${meta.desc || ""}`;
    btn.innerHTML = `<span>${meta.icon} ${escHtml(meta.short || meta.name)} ×${count}</span>${
      meta.badge ? `<em class="buff-stat-mini">${escHtml(meta.badge)}</em>` : ""
    }${activeBuffs.has(key) ? " ✓" : ""}`;
    btn.addEventListener("click", () => {
      if (activeBuffs.has(key)) {
        activeBuffs.delete(key);
        if (key === "ghost_painter" && studio && studio.usedGhostPainter) {
          studio.clear(false);
          showToast("🧹 已撤回枪手代画，恢复自绘画布（不消耗库存）");
        }
      } else {
        activeBuffs.add(key);
        if (key === "ghost_painter" && !studio.usedGhostPainter) {
          studio.drawGhostPainterMasterpiece(gameState?.stage_modifier?.modifier_id || null);
          showToast("🧑‍🎨 枪手已完稿！上拍 22% 概率被识破");
        }
      }
      renderBuffToggles(inventory);
      $("drawing-canvas-frame").classList.toggle("gold-framed", activeBuffs.has("gold_frame"));
      if (studio) updateLiveDrawingJudgeReactions(studio.getTelemetry());
    });
    bar.appendChild(btn);
  }
}

function updateTelemetryUI(t) {
  if (activeBuffs.has("ghost_painter") && !t.used_ghost_painter) {
    activeBuffs.delete("ghost_painter");
    if (gameState?.inventory) renderBuffToggles(gameState.inventory);
  }
  const tools = gameState?.unlocked_tools || ["pencil"];
  const packTag = tools.includes("gold_foil")
    ? "✨鎏金"
    : tools.includes("acrylic_colors")
    ? "🎨彩笔"
    : "✏️铅笔";
  const ghostTag = t.used_ghost_painter ? `<span class="tel-pill ghost">🧑‍🎨枪手</span>` : "";
  $("telemetry-mini").innerHTML = `
    <span class="tel-pill">✏️ ${t.stroke_count}笔</span>
    <span class="tel-pill">💧 ${t.ink_coverage_pct.toFixed(1)}%</span>
    <span class="tel-pill">🎨 ${t.color_count}色</span>
    <span class="tel-pill">${packTag}</span>
    ${ghostTag}
  `;
  updateLiveDrawingJudgeReactions(t);
}

// 作画阶段实时预测 4 位评委情绪（严格对齐后端 compute_strict_judge_interest 裁决口径！）
function updateLiveDrawingJudgeReactions(t) {
  if (!gameState || gameState.phase !== "drawing" || !stage) return;
  const cols = gameState.collectors || [];
  const promptId = gameState.current_lot?.prompt_id || "";
  const promptTitle = gameState.current_lot?.prompt_title || "";

  if (t.is_blank || t.stroke_count === 0) {
    lastDrawingVibes.clear();
    const isMinimalBlankEasterEgg = promptId === "emperor_new_art" && selectedCuratorTag === "极简留白";
    for (const c of cols) {
      if (c.collector_id === "laolin" && isMinimalBlankEasterEgg) {
        stage.setDrawingReaction(c.collector_id, "hyped", "🔥 极简崇拜", 0x4ade80);
      } else {
        stage.setDrawingReaction(c.collector_id, "idle", "", null);
      }
    }
    return;
  }

  const colors = new Set(t.dominant_colors || []);
  const modId = gameState.stage_modifier?.modifier_id || null;
  const luxuryBareExtra =
    modId === "luxury_vault" && !activeBuffs.has("gold_frame") && !activeBuffs.has("champagne") && !t.used_gold_foil ? 4 : 0;
  const threshold = Math.max(20, (gameState.stage_strictness || 44) + luxuryBareExtra - (activeBuffs.has("champagne") ? 14 : 0));

  for (const c of cols) {
    // Base score aligned with backend 34 + int(50 * 0.22) = 45
    let score = 45;
    const cid = c.collector_id;

    // Unified tag preference/allergy directly driven by backend collector metadata
    if ((c.preferred_tags || []).includes(selectedCuratorTag)) score += 14;
    else if ((c.disliked_tags || []).includes(selectedCuratorTag)) score -= 16;

    // Mirror persona-specific visual rules cleanly for accurate live telegraphing
    if (cid === "laolin") {
      if (t.color_count <= 2 && t.ink_coverage_pct <= 9.5) score += 26;
      else if (t.color_count >= 4 || t.ink_coverage_pct > 18) score -= 28;
    } else if (cid === "shuangshuang") {
      if (t.color_count <= 1) score -= 32;
      else if (t.color_count >= 3) {
        score += 24;
        if (["粉", "紫", "青", "金", "橙黄"].some((k) => colors.has(k))) score += 10;
      }
    } else if (cid === "wangzong") {
      if (t.ink_coverage_pct >= 11 || t.used_spray) score += 20;
      else if (t.ink_coverage_pct < 5) score -= 26;
      if (t.used_gold_foil || ["红", "金", "橙黄"].some((k) => colors.has(k))) score += 22;
    } else if (cid === "qianlao") {
      if (t.stroke_count >= 14 && t.chaos_index <= 0.68) score += 26;
      else if (t.stroke_count <= 7) score -= 30;
      if (t.symmetry_score >= 0.62) score += 10;
    } else if (cid === "ajing") {
      if (t.chaos_index >= 0.52 || (t.stroke_count >= 4 && t.stroke_count <= 16)) score += 22;
      if (["AI", "猫", "断网", "十连", "屎山", "蒙娜丽莎", "路由器", "服务器", "赛博", "硅基", "升天"].some((k) => promptTitle.includes(k))) score += 12;
    } else if (cid === "xiaochen") {
      if (["周一", "老板", "甲方", "屎山", "周末", "奶茶", "熬夜", "财富自由", "打工人", "加班", "发薪", "汇报", "代码", "服务器", "跑路", "冰美式"].some((k) => promptTitle.includes(k))) score += 26;
      else score -= 10;
    } else if (cid === "yebanxian") {
      if (["紫", "蓝", "青", "金"].some((k) => colors.has(k))) score += 22;
      if (t.symmetry_score >= 0.58) score += 14;
      else if (t.color_count <= 1 && t.symmetry_score < 0.45) score -= 16;
    } else if (cid === "juzuo") {
      if (["橙黄", "红", "粉", "金"].some((k) => colors.has(k)) || ["猫", "橘", "炸鸡", "奶茶", "周末", "水杯"].some((k) => promptTitle.includes(k))) score += 26;
      else if (["甲方", "老板", "屎山", "加班", "汇报", "服务器"].some((k) => promptTitle.includes(k))) score -= 22;
    }

    if (activeBuffs.has("gold_frame")) score += 13;
    if (activeBuffs.has("champagne")) score += 15;
    if (activeBuffs.has("ghost_painter") || t.used_ghost_painter) score += 24;

    if (modId === "monochrome_edict") {
      score += t.color_count <= 2 ? 14 : -14;
    } else if (modId === "meme_carnival") {
      if (selectedCuratorTag === "整活抽象" || selectedCuratorTag === "狂野表现") score += 15;
      else if (selectedCuratorTag === "学院写实") score -= 10;
    } else if (modId === "craftsman_guild") {
      if (t.stroke_count >= 16 && t.chaos_index <= 0.65) score += 16;
      else if (t.stroke_count <= 7) score -= 15;
    } else if (modId === "luxury_vault") {
      if (activeBuffs.has("gold_frame") || activeBuffs.has("champagne") || t.used_gold_foil) score += 12;
    }

    let tier = "neutral";
    let anim = "idle";
    let label = "🤔 观望中";
    let badgeCol = 0x94a3b8;
    if (score >= threshold + 18) {
      tier = "hot";
      anim = "hyped";
      label = "🔥 极度心动";
      badgeCol = 0x4ade80;
    } else if (score >= threshold + 2) {
      tier = "warm";
      anim = "talking";
      label = "👀 有点意思";
      badgeCol = 0xfacc15;
    } else if (score <= threshold - 12) {
      tier = "cold";
      anim = cid === "juzuo" || cid === "xiaochen" ? "bored" : "disgusted";
      label = cid === "shuangshuang" && t.color_count <= 1 ? "💤 太素了" : "😒 踩雷了";
      badgeCol = 0xfb7185;
    }

    const prevTier = lastDrawingVibes.get(cid);
    if (prevTier !== tier) {
      lastDrawingVibes.set(cid, tier);
      if (tier === "hot" && prevTier && prevTier !== "hot") {
        soundEngine.playVibeBlip(true);
      }
    }
    stage.setDrawingReaction(cid, anim, label, badgeCol);
  }
}

async function handleSubmitPainting() {
  if (!gameState || gameState.phase !== "drawing" || isTransitionPending) return;
  const telemetry = studio.getTelemetry();
  const isEmperorMinimalBlank =
    gameState.current_lot?.prompt_id === "emperor_new_art" && selectedCuratorTag === "极简留白";
  if (telemetry.is_blank && !isEmperorMinimalBlank) {
    showToast("🎨 画布还是空的哦！随手画两笔（或点【🎲灵魂速写】）再上拍～");
    return;
  }

  const epoch = sessionEpoch;
  isTransitionPending = true;
  const btn = $("btn-submit-painting");
  btn.disabled = true;
  btn.textContent = "🔍 审画中…";
  studio.setEnabled(false);

  try {
    const imageDataUrl = studio.exportJpegDataUrl();
    const state = await api(`/api/games/${gameState.game_id}/paint`, "POST", {
      image_data_url: imageDataUrl,
      telemetry,
      artwork_title: $("artwork-title-input").value.trim(),
      curator_tag: selectedCuratorTag,
      use_buffs: Array.from(activeBuffs),
      xray: !$("xray-drawer").classList.contains("hidden"),
    });
    if (epoch !== sessionEpoch) return;
    applyState(state, { enterLiveAuction: true });
    if (!$("xray-drawer").classList.contains("hidden")) {
      renderXRayDrawer(state);
    }
  } catch (err) {
    if (epoch !== sessionEpoch) return;
    btn.disabled = false;
    btn.textContent = "🔨 上拍！";
    studio.setEnabled(true);
    showToast(`上拍失败：${err.message}`, 3500);
  } finally {
    if (epoch === sessionEpoch) isTransitionPending = false;
  }
}

// ==================== Phase 2: Live Staggered Auction & Countdown ====================
function stopLiveAuctionLoops(keepSettling = false) {
  auctionRunId += 1;
  isPlayingBeats = false;
  countdownActive = false;
  isLiveActionPending = false;
  if (!keepSettling) isSettling = false;
  if (beatTimerHandle) {
    clearTimeout(beatTimerHandle);
    beatTimerHandle = null;
  }
  if (countdownHandle) {
    clearInterval(countdownHandle);
    countdownHandle = null;
  }
  soundEngine.stopSpeech();
}

function clearBubbles() {
  $("bubble-layer").innerHTML = "";
  bubbleElsByActor.clear();
}

function startLiveAuctionPresentation(state) {
  stopLiveAuctionLoops();
  clearBubbles();
  hideInspectTip();
  isSettling = false;

  const lot = state.current_lot;
  $("live-painting-img").src = lot.image_data_url || "";
  $("live-lot-title").textContent = lot.artwork_title || lot.prompt_title;
  $("live-lot-tag").textContent = lot.curator_tag;
  $("easel-frame").classList.toggle("gold-framed", (lot.buffs_used || []).includes("gold_frame"));

  const ap = lot.appraisal || {};
  const resScore = Math.max(0, Math.min(100, Number(ap.resemblance_score ?? 50)));
  const vibeEl = $("live-appraisal-vibe");
  vibeEl.textContent = `✨ ${ap.abstract_vibe || "当代抽象"}`;
  vibeEl.title = ap.visual_description || "";
  $("live-resemblance-pct").textContent = `${resScore}%`;
  $("live-resemblance-fill").style.width = `${resScore}%`;
  const apCard = $("live-appraisal-card");
  if (apCard) apCard.title = ap.visual_description || "";

  const hooks = [...(ap.art_bs_hooks || []), ...(ap.roast_hooks || [])].filter(Boolean).slice(0, 2);
  $("live-appraisal-desc").innerHTML = hooks.length
    ? hooks
        .map((h) => {
          const shortH = h.length > 13 ? `${h.slice(0, 12)}…` : h;
          return `<span class="hook-chip" title="${escHtml(h)}">${escHtml(shortH)}</span>`;
        })
        .join("")
    : `<span class="hook-chip" title="${escHtml(ap.visual_description || "抽象大作")}">${escHtml((ap.visual_description || "抽象大作").slice(0, 14))}</span>`;

  const buffWrap = $("live-buff-badges");
  buffWrap.innerHTML = "";
  for (const b of lot.buffs_used || []) {
    const meta = BUFF_LABELS[b];
    if (!meta) continue;
    const span = document.createElement("span");
    span.className = "live-buff-pill";
    span.title = meta.desc || meta.name;
    span.textContent = `${meta.icon} ${meta.short || meta.name}`;
    buffWrap.appendChild(span);
  }

  // Start displayed price from ¥0 so beats unfold with real drama!
  liveDisplayBid = 0;
  liveDisplayLeader = "等待评委举牌…";
  liveDisplayLeaderId = "";
  liveBidLevel = 0;
  liveSurgeCount = 0;
  renderLivePriceDisplay(false, 0, false);
  updateLiveActionCounters(state);
  buildSpotlightPicker(state.collectors);
  $("spotlight-picker").classList.add("hidden");

  // Enqueue beats & launch live countdown clock
  beatQueue = [...(lot.beats || [])];
  countdownSec = 7.5;
  lastTickStage = 0;
  updateCountdownVisual();

  const runId = auctionRunId;
  startCountdownTicker(runId);
  pumpBeatQueue(runId, 450);
}

function updateLiveActionCounters(state) {
  const locked = isSettling || isLiveActionPending;
  $("spotlight-count").textContent = String(state.spotlight_left);
  $("urge-count").textContent = String(state.urge_left);
  $("btn-spotlight").disabled = state.spotlight_left <= 0 || locked;
  $("btn-urge").disabled = state.urge_left <= 0 || locked;
  $("btn-fast-settle").disabled = locked;
  renderBanterChips(state);
}

function renderBanterChips(state) {
  const countEl = $("banter-count");
  const box = $("banter-chips");
  if (!countEl || !box) return;
  const left = Number(state.banter_left ?? 0);
  countEl.textContent = String(left);
  const opts = state.banter_options || [];
  box.innerHTML = "";
  for (const opt of opts) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "banter-chip-btn";
    btn.title = opt.line;
    btn.disabled = left <= 0 || isSettling || isLiveActionPending;
    btn.textContent = `${opt.icon} ${opt.label}`;
    btn.addEventListener("click", () => triggerBanter(opt.meme_id));
    box.appendChild(btn);
  }
}

function buildSpotlightPicker(collectors) {
  const box = $("spotlight-picker");
  box.innerHTML = "";
  for (const c of collectors) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "spot-pick-btn";
    btn.innerHTML = `${judgeAvatarImg(c.collector_id, "spot-pick-avatar")}<span>${escHtml(c.name)}</span>`;
    btn.addEventListener("click", () => {
      box.classList.add("hidden");
      triggerSpotlight(c.collector_id);
    });
    box.appendChild(btn);
  }
}

function isTrueSurgeBeat(beat, prevBid) {
  if (!beat || !beat.bid_amount || prevBid <= 0 || beat.bid_amount <= prevBid) return false;
  if (typeof beat.is_surge === "boolean") return beat.is_surge;
  const delta = beat.bid_amount - prevBid;
  const step = prevBid < 600 ? 100 : prevBid < 2000 ? 150 : prevBid < 5000 ? 300 : 500;
  const pct = delta / prevBid;
  return delta >= step * 3 || (delta >= 500 && delta >= step * 2) || (pct >= 0.45 && delta >= 250);
}

function renderLivePriceDisplay(animateBump = false, prevVal = 0, isSurge = false) {
  const el = $("live-bid-amount");
  const comboEl = $("live-combo-badge");
  const deltaEl = $("price-delta-pop");

  const leaderEl = $("live-bid-leader");
  if (liveDisplayBid > 0) {
    leaderEl.innerHTML = `${judgeAvatarImg(liveDisplayLeaderId, "leader-mini-avatar")}<span>👑 ${escHtml(liveDisplayLeader)}</span>`;
  } else {
    leaderEl.textContent = "👆 点评委打灯";
  }

  // 克制原则：常规 500→600 / 600→800 跟拍不亮连飙徽章；仅在发生真·猛涨时才显示暴走徽章
  if (liveSurgeCount >= 1) {
    comboEl.textContent = liveSurgeCount === 1 ? "⚡ 暴走猛涨" : `🔥 x${liveSurgeCount} 连暴走`;
    comboEl.classList.remove("hidden");
  } else {
    comboEl.classList.add("hidden");
  }

  if (priceAnimFrame) cancelAnimationFrame(priceAnimFrame);
  if (animateBump && liveDisplayBid > prevVal) {
    const delta = liveDisplayBid - prevVal;
    const dur = isSurge ? 420 : 250;
    const startTs = performance.now();
    const stepAnim = (now) => {
      const u = Math.min(1, (now - startTs) / dur);
      const eased = 1 - Math.pow(1 - u, 3);
      const cur = Math.round(prevVal + delta * eased);
      el.textContent = `¥${cur.toLocaleString()}`;
      if (u < 1) {
        priceAnimFrame = requestAnimationFrame(stepAnim);
      } else {
        el.textContent = `¥${liveDisplayBid.toLocaleString()}`;
      }
    };
    priceAnimFrame = requestAnimationFrame(stepAnim);

    if (isSurge) {
      // 真·猛涨才触发浮字增量与放大冲击！
      deltaEl.textContent = `+¥${delta.toLocaleString()} 🚀`;
      deltaEl.classList.remove("hidden");
      deltaEl.style.animation = "none";
      void deltaEl.offsetWidth;
      deltaEl.style.animation = "";

      el.classList.remove("bump");
      void el.offsetWidth;
      el.classList.add("bump");
      setTimeout(() => el.classList.remove("bump"), 340);
    } else {
      deltaEl.classList.add("hidden");
      el.classList.remove("bump");
    }
  } else {
    el.textContent = `¥${liveDisplayBid.toLocaleString()}`;
    deltaEl.classList.add("hidden");
    el.classList.remove("bump");
  }
}

// 逆转裁判风戏剧冲击帧 / 截胡过场横幅
function triggerDramaticCutIn(kicker, title, accent = "#ea580c") {
  const flash = $("impact-flash");
  const overlay = $("cutin-overlay");
  const ribbon = $("cutin-ribbon");
  $("cutin-kicker").textContent = kicker;
  $("cutin-title").textContent = title;
  ribbon.style.setProperty("--cutin-accent", accent);

  flash.classList.remove("hidden");
  overlay.classList.remove("hidden");
  // Restart CSS animations
  flash.style.animation = "none";
  ribbon.style.animation = "none";
  void ribbon.offsetWidth;
  flash.style.animation = "";
  ribbon.style.animation = "";

  stage.triggerMicroShake(0.28);
  soundEngine.playObjectionSting();

  if (cutinTimer) clearTimeout(cutinTimer);
  cutinTimer = setTimeout(() => {
    flash.classList.add("hidden");
    overlay.classList.add("hidden");
  }, 760);
}

function pumpBeatQueue(runId, initialDelay = null) {
  if (runId !== auctionRunId) return;
  if (!beatQueue.length) {
    isPlayingBeats = false;
    if (gameState && gameState.phase === "auction_live" && Array.isArray(gameState.collectors)) {
      stage.setCollectors(gameState.collectors);
    }
    countdownActive = true; // Beats done -> active hammer countdown begins!
    if (countdownSec < 4.5) countdownSec = liveDisplayBid > 0 ? 5.5 : 4.8;
    lastTickStage = 0;
    updateCountdownVisual();
    return;
  }

  isPlayingBeats = true;
  countdownActive = false; // Pause countdown tick while a judge is actively speaking
  const nextBeat = beatQueue.shift();
  const waitMs = initialDelay !== null ? initialDelay : Math.max(900, Math.min(2400, nextBeat.delay_ms || 1950));

  beatTimerHandle = setTimeout(() => {
    if (runId !== auctionRunId) return;
    presentSingleBeat(nextBeat);
    pumpBeatQueue(runId, null);
  }, waitMs);
}

function presentSingleBeat(beat) {
  const prevBid = liveDisplayBid;
  const surge = isTrueSurgeBeat(beat, prevBid);

  // 1. Update PixiJS puppet animation + spotlight (常规跟拍克制举牌，仅真·猛涨切 hyped；新领跑者举牌时其余评委放下旧牌；领跑者非出价发言时保持举牌)
  if (beat.actor_id && beat.actor_id !== "auctioneer" && beat.actor_id !== "player") {
    if (beat.bid_amount > 0) {
      stage.lowerOtherPaddles(beat.actor_id, liveDisplayLeaderId, surge ? "angry" : "idle");
    }
    const keepLeaderBid = beat.bid_amount <= 0 && beat.actor_id === liveDisplayLeaderId && liveDisplayBid > 0;
    const animState =
      beat.bid_amount > 0 ? (surge ? "hyped" : "bidding") : keepLeaderBid ? "bidding" : beat.anim_state || "talking";
    const paddleBid = beat.bid_amount > 0 ? beat.bid_amount : keepLeaderBid ? liveDisplayBid : 0;
    stage.setPuppetState(beat.actor_id, animState, paddleBid);
    if (surge) {
      stage.triggerSurgeBurst(beat.actor_id);
    }
  }

  // 2. Show crisp floating speech bubble right above character head (or auctioneer banner)
  showBeatBubble(beat, surge);

  // 3. Dramatic Ace Attorney Cut-In ONLY on fraud bust OR true surge jump!
  if (beat.beat_type === "ghost_busted") {
    triggerDramaticCutIn("🃏 我要验牌！枪手代笔当场识破！", `${beat.actor_name}：${beat.speech}`, "#dc2626");
  } else if (surge && beat.beat_type === "spotlight" && beat.bid_amount > 0) {
    const delta = beat.bid_amount - prevBid;
    triggerDramaticCutIn("🔦 聚光灯猛涨绝杀！", `${beat.actor_name} 暴跳 +¥${delta.toLocaleString()} ➔ ¥${beat.bid_amount.toLocaleString()}！`, "#0284c7");
  } else if (surge && beat.bid_amount > 0) {
    const delta = beat.bid_amount - prevBid;
    triggerDramaticCutIn("🚀 暴走猛涨！", `${beat.actor_name} 一口狂加 +¥${delta.toLocaleString()} ➔ ¥${beat.bid_amount.toLocaleString()}！`, "#d97706");
  }

  // 4. Update live bid display + restrained/surge sound + reset countdown to 6.0s on bid!
  if (beat.bid_amount > 0) {
    liveDisplayBid = beat.bid_amount;
    liveDisplayLeader = beat.actor_name;
    liveDisplayLeaderId = beat.actor_id;
    liveBidLevel += 1;
    if (surge) liveSurgeCount += 1;
    renderLivePriceDisplay(true, prevBid, surge);
    soundEngine.playBidChime(liveBidLevel, surge);
    countdownSec = 6.0;
    lastTickStage = 0;
    updateCountdownVisual();
  } else if (beat.beat_type === "reject") {
    soundEngine.playRejectScoff();
  } else if (beat.sticker_id) {
    soundEngine.playMemePop();
  }

  // 5. Optional voice synthesis
  if (beat.speech && beat.actor_id !== "auctioneer" && beat.actor_id !== "player") {
    soundEngine.speak(beat.speech, beat.voice_pitch || 1.0, beat.voice_rate || 1.06);
  }
}

function showBeatBubble(beat, isSurge = false) {
  const layer = $("bubble-layer");

  if (beat.actor_id === "auctioneer") {
    const old = layer.querySelector(".auctioneer-banner");
    if (old) old.remove();
    const banner = document.createElement("div");
    banner.className = "auctioneer-banner";
    banner.textContent = `🎙️ ${beat.speech}`;
    layer.appendChild(banner);
    return;
  }

  if (beat.actor_id === "player") {
    const old = layer.querySelector(".player-banter-bubble");
    if (old) old.remove();
    const pb = document.createElement("div");
    pb.className = "player-banter-bubble";
    pb.textContent = `💬 ${beat.actor_name}：「${beat.speech}」`;
    layer.appendChild(pb);
    setTimeout(() => pb.remove(), 2600);
    return;
  }

  // Gently fade all other actors' older bubbles so focus stays crisp & readable
  for (const [aid, el] of bubbleElsByActor.entries()) {
    if (aid === beat.actor_id) {
      el.remove();
      bubbleElsByActor.delete(aid);
    } else {
      el.classList.add("faded");
    }
  }

  const pos = stage.getPuppetScreenPos(beat.actor_id);
  const stageW = $("stage-viewport").clientWidth || window.innerWidth;
  const clampedX = Math.max(132, Math.min(stageW - 132, pos.x));
  const clampedY = Math.max(130, pos.y - 14);

  const el = document.createElement("div");
  const isBid = beat.bid_amount > 0;
  const isReject = beat.beat_type === "reject";
  el.className = `speech-bubble ${isBid ? "is-bid" : ""} ${isSurge ? "is-surge" : ""} ${isReject ? "is-reject" : ""}`;
  el.style.setProperty("--bubble-color", beat.avatar_color || "#f5c542");
  el.style.left = `${clampedX}px`;
  el.style.top = `${clampedY}px`;

  const badgeHtml = isBid
    ? (isSurge
        ? `<span class="bubble-bid-pill is-surge">🚀 猛涨 ¥${beat.bid_amount.toLocaleString()}</span>`
        : `<span class="bubble-bid-pill">举牌 ¥${beat.bid_amount.toLocaleString()}</span>`)
    : isReject
    ? `<span class="bubble-reject-pill">拒拍 ¥0</span>`
    : "";

  const memHtml = beat.memory_callback
    ? `<div class="bubble-memory">🧠 ${escHtml(beat.memory_callback.note)}</div>`
    : "";

  const reasonHtml = beat.taste_reason
    ? `<div class="bubble-reason ${isReject ? "neg" : "pos"}">${isReject ? "✗" : "✓"} ${escHtml(beat.taste_reason)}</div>`
    : "";

  const stickerHtml = beat.sticker_id
    ? `<div class="bubble-sticker">${renderMemeStickerHTML(beat.sticker_id, true)}</div>`
    : "";

  el.innerHTML = `
    <div class="bubble-top">
      <span class="bubble-name">${judgeAvatarImg(beat.actor_id, "bubble-avatar")}${escHtml(beat.actor_name)}</span>
      ${badgeHtml}
    </div>
    <div class="bubble-text">${escHtml(beat.speech)}</div>
    ${reasonHtml}
    ${memHtml}
    ${stickerHtml}
  `;

  layer.appendChild(el);
  bubbleElsByActor.set(beat.actor_id, el);
}

function startCountdownTicker(runId) {
  if (countdownHandle) clearInterval(countdownHandle);
  countdownHandle = setInterval(() => {
    if (runId !== auctionRunId || isSettling) return;
    if (!countdownActive) {
      updateCountdownVisual();
      return;
    }

    countdownSec = Math.max(0, countdownSec - 0.1);
    updateCountdownVisual();

    // "一次！二次！三次！" audio ticks
    if (countdownSec <= 3.6 && countdownSec > 2.4 && lastTickStage < 1) {
      lastTickStage = 1;
      soundEngine.playCountdownTick(false);
    } else if (countdownSec <= 2.4 && countdownSec > 1.2 && lastTickStage < 2) {
      lastTickStage = 2;
      soundEngine.playCountdownTick(true);
    } else if (countdownSec <= 1.2 && countdownSec > 0 && lastTickStage < 3) {
      lastTickStage = 3;
      soundEngine.playCountdownTick(true);
    }

    if (countdownSec <= 0.01) {
      countdownActive = false;
      clearInterval(countdownHandle);
      countdownHandle = null;
      doSettleLot();
    }
  }, 100);
}

function updateCountdownVisual() {
  const secEl = $("countdown-sec");
  const callEl = $("countdown-call");
  const ring = $("countdown-ring");
  const card = $("countdown-card");

  secEl.textContent = `${countdownSec.toFixed(1)}s`;
  const urgent = countdownActive && countdownSec <= 3.6;
  ring.classList.toggle("urgent", urgent);
  card.classList.toggle("urgent", urgent);

  if (!countdownActive) {
    callEl.textContent = liveDisplayBid > 0 ? "评委飙价交锋中…" : "评委犀利鉴画中…";
  } else if (countdownSec <= 1.2) {
    callEl.textContent = liveDisplayBid > 0 ? `¥${liveDisplayBid.toLocaleString()} 三次！落槌！` : "无人举牌 三次！";
  } else if (countdownSec <= 2.4) {
    callEl.textContent = liveDisplayBid > 0 ? `¥${liveDisplayBid.toLocaleString()} 二次！` : "无人举牌 二次！";
  } else if (countdownSec <= 3.6) {
    callEl.textContent = liveDisplayBid > 0 ? `¥${liveDisplayBid.toLocaleString()} 一次！` : "无人举牌 一次！";
  } else {
    callEl.textContent = "等待压哨加价…";
  }
}

// ==================== Live Stage Actions (Spotlight / Urge / Banter / Settle) ====================
async function runLiveAuctionAction(endpoint, body, beatDelayMs, onResponse) {
  if (!gameState || gameState.phase !== "auction_live" || isSettling || isLiveActionPending) return;
  const runId = auctionRunId;
  isLiveActionPending = true;
  countdownActive = false; // Freeze countdown while request is in flight to prevent race with doSettleLot
  updateLiveActionCounters(gameState);

  try {
    const xray = !$("xray-drawer").classList.contains("hidden");
    const res = await api(`/api/games/${gameState.game_id}/${endpoint}?xray=${xray}`, "POST", body);
    if (runId !== auctionRunId) return;
    gameState = res.state;
    $("history-count-badge").textContent = String((gameState.history || []).length);
    if (onResponse) onResponse(res);
    if (xray) renderXRayDrawer(gameState);

    isLiveActionPending = false;
    updateLiveActionCounters(gameState);

    const newBeats = res.new_beats || [];
    if (newBeats.length) {
      beatQueue.push(...newBeats);
      if (!isPlayingBeats) {
        pumpBeatQueue(runId, beatDelayMs);
      }
    } else if (!isPlayingBeats) {
      countdownSec = Math.max(countdownSec, 2.2);
      countdownActive = true;
      updateCountdownVisual();
    }
  } catch (err) {
    if (runId !== auctionRunId) return;
    isLiveActionPending = false;
    updateLiveActionCounters(gameState);
    if (!isPlayingBeats && !isSettling) {
      countdownSec = Math.max(countdownSec, 1.8);
      countdownActive = true;
      updateCountdownVisual();
    }
    showToast(err.message);
  }
}

async function triggerSpotlight(collectorId) {
  if (!gameState || gameState.phase !== "auction_live" || isSettling || isLiveActionPending) return;
  if (gameState.spotlight_left <= 0) {
    showToast("🔦 本幅拍品的聚光灯已用完啦！");
    return;
  }
  stage.focusSpotlight(collectorId);
  await runLiveAuctionAction("spotlight", { collector_id: collectorId }, 200);
}

async function triggerUrge() {
  if (!gameState || gameState.phase !== "auction_live" || isSettling || isLiveActionPending) return;
  if (gameState.urge_left <= 0) return;
  $("spotlight-picker").classList.add("hidden");
  await runLiveAuctionAction("urge", null, 150);
}

async function triggerBanter(memeId) {
  if (!gameState || gameState.phase !== "auction_live" || isSettling || isLiveActionPending) return;
  if ((gameState.banter_left ?? 0) <= 0) return;
  $("spotlight-picker").classList.add("hidden");
  await runLiveAuctionAction("banter", { meme_id: memeId || "" }, 120, () => {
    soundEngine.playMemePop();
  });
}

async function doSettleLot() {
  if (!gameState || gameState.phase !== "auction_live" || isSettling || isLiveActionPending) return;
  $("spotlight-picker").classList.add("hidden");
  stopLiveAuctionLoops(true);
  isSettling = true;
  updateLiveActionCounters(gameState);

  const epoch = sessionEpoch;
  try {
    const xray = !$("xray-drawer").classList.contains("hidden");
    const state = await api(`/api/games/${gameState.game_id}/settle?xray=${xray}`, "POST");
    if (epoch !== sessionEpoch) return;
    const lot = state.current_lot;
    soundEngine.playGavelSlam(Boolean(lot.sold));
    stage.triggerGavelImpact(lot.highest_bidder_id, Boolean(state.stage_cleared));
    applyState(state);
    if (xray) renderXRayDrawer(state);
  } catch (err) {
    if (epoch !== sessionEpoch) return;
    isSettling = false;
    updateLiveActionCounters(gameState);
    if (gameState && gameState.phase === "auction_live") {
      countdownSec = Math.max(countdownSec, 2.5);
      countdownActive = true;
      lastTickStage = 0;
      updateCountdownVisual();
      startCountdownTicker(auctionRunId);
    }
    showToast(`落槌失败：${err.message}`);
  }
}

// ==================== Phase 3: Lot Result ====================
function renderLotResultPhase(state) {
  const lot = state.current_lot;
  const stamp = $("result-stamp");
  stamp.textContent = lot.sold ? "🔨 成交！" : "💨 流拍";
  stamp.classList.toggle("unsold", !lot.sold);

  $("result-price").textContent = lot.sold ? `¥${lot.highest_bid.toLocaleString()}` : "¥0";
  $("result-winner").innerHTML = lot.sold
    ? `${judgeAvatarImg(lot.highest_bidder_id, "result-winner-avatar")}<span>👑 ${escHtml(lot.highest_bidder_name)}</span>`
    : "😶 无人举牌";
  $("result-quote").textContent = lot.best_quote || "";

  const pct = Math.min(100, Math.round((state.wallet_cash / Math.max(1, state.stage_quota)) * 100));
  const gap = Math.max(0, state.stage_quota - state.wallet_cash);
  $("result-progress-text").textContent = `¥${state.wallet_cash.toLocaleString()} / ¥${state.stage_quota.toLocaleString()}`;
  $("result-progress-fill").style.width = `${pct}%`;
  $("result-wallet-text").textContent = gap > 0
    ? `本关 +¥${state.stage_revenue.toLocaleString()} · 差 ¥${gap.toLocaleString()}`
    : `✅ 已达标！（本关 +¥${state.stage_revenue.toLocaleString()}）`;

  const cleared = Boolean(state.stage_cleared);
  const hasMoreLots = state.lot_in_stage < state.max_lots_per_stage;

  $("result-cleared-banner").classList.toggle("hidden", !cleared);
  $("btn-enter-shop").classList.toggle("hidden", !cleared);
  if (cleared && lastClearFanfareStage !== state.stage_num) {
    lastClearFanfareStage = state.stage_num;
    setTimeout(() => soundEngine.playStageClear(), 320);
  }

  const contBtn = $("btn-continue-lot");
  if (cleared && !hasMoreLots) {
    contBtn.classList.add("hidden");
  } else {
    contBtn.classList.remove("hidden");
    contBtn.className = cleared ? "secondary-cta" : "primary-cta";
    contBtn.textContent = cleared
      ? `🎨 再画1幅 (${state.lot_in_stage + 1}/${state.max_lots_per_stage})`
      : `🎨 下一幅 (${state.lot_in_stage + 1}/${state.max_lots_per_stage}) →`;
  }

  $("btn-retire-from-result").classList.toggle("hidden", state.stages_cleared_total < 1);
}

// ==================== Phase 4: Balatro Supply Shop ====================
function renderShopPhase(state) {
  const nextGap = Math.max(0, state.next_stage_preview_quota - state.wallet_cash);
  $("shop-wallet").textContent = `¥${state.wallet_cash.toLocaleString()}`;
  const nextTitle = $("shop-next-stage-name");
  nextTitle.textContent = `S${state.stage_num + 1} 目标`;
  nextTitle.title = `${state.next_stage_name} 目标`;
  $("shop-next-quota").textContent = `¥${state.next_stage_preview_quota.toLocaleString()}`;
  $("shop-overhead-tag").textContent =
    nextGap > 0
      ? `差 ¥${nextGap.toLocaleString()}`
      : "✅ 已达标";

  $("btn-next-stage").textContent = `🚀 挑战 S${state.stage_num + 1} →`;
  $("btn-next-stage").title = `携带装备进入 ${state.next_stage_name}`;

  const previewEl = $("shop-preview-modifier");
  const nextMod = state.next_stage_modifier;
  if (nextMod) {
    const modBadges = (nextMod.stat_badges && nextMod.stat_badges.length ? nextMod.stat_badges : [nextMod.short_rule])
      .map((b) => `<span class="mod-stat-chip">${escHtml(b)}</span>`)
      .join("");
    previewEl.classList.remove("hidden");
    previewEl.style.setProperty("--mod-color", nextMod.badge_color || "#f5c542");
    previewEl.title = `${nextMod.name}：${nextMod.desc}`;
    previewEl.innerHTML = `
      <div class="shop-preview-left">
        <span class="shop-preview-kicker">🔮 下关</span>
        <span class="shop-preview-name">${nextMod.icon} ${escHtml(nextMod.name)}</span>
      </div>
      <div class="shop-preview-chips">${modBadges}</div>
    `;
  } else {
    previewEl.classList.add("hidden");
    previewEl.innerHTML = "";
    previewEl.title = "";
  }

  const grid = $("shop-grid");
  grid.innerHTML = "";
  for (const item of state.shop_items || []) {
    const card = document.createElement("div");
    card.className = `shop-item-card ${item.owned ? "owned" : ""}`;
    card.title = item.desc;

    const btnText = item.owned
      ? "✅ 已解锁"
      : !item.affordable
      ? "余额不足"
      : item.category === "consumable" && item.quantity > 0
      ? `+1 (已有${item.quantity})`
      : "购买";

    const dots = SHOP_COLOR_DOTS[item.item_id];
    const visualBadge = dots
      ? `<div class="shop-dot-strip">${dots.map((hex) => `<i style="background:${hex}"></i>`).join("")}</div>`
      : `<span class="shop-big-icon">${item.icon}</span>`;

    const badges = (item.stat_badges && item.stat_badges.length ? item.stat_badges : [item.name])
      .map((b) => `<span class="shop-stat-badge">${escHtml(b)}</span>`)
      .join("");

    card.innerHTML = `
      <div>
        <div class="shop-item-top">
          <div class="shop-title-row">
            ${visualBadge}
            <span class="shop-item-title">${escHtml(item.name)}</span>
          </div>
          <span class="shop-cat-badge ${item.category}" title="${escHtml(item.desc)}">${
            item.category === "tool" ? "永久" : "消耗"
          }</span>
        </div>
        <div class="shop-badges-row">${badges}</div>
      </div>
      <div class="shop-item-foot">
        <span class="shop-price">¥${item.price.toLocaleString()}</span>
        <button class="shop-buy-btn" data-item="${item.item_id}" ${item.owned || !item.affordable ? "disabled" : ""}>${btnText}</button>
      </div>
    `;

    const buyBtn = card.querySelector(".shop-buy-btn");
    buyBtn.addEventListener("click", () => handleBuyShopItem(item.item_id, item.name, buyBtn));
    grid.appendChild(card);
  }
}

async function handleBuyShopItem(itemId, itemName, btnEl = null) {
  if (!gameState || isTransitionPending) return;
  const epoch = sessionEpoch;
  isTransitionPending = true;
  if (btnEl) btnEl.disabled = true;
  try {
    const state = await api(`/api/games/${gameState.game_id}/shop/buy`, "POST", { item_id: itemId });
    if (epoch !== sessionEpoch) return;
    soundEngine.playCoinBuy();
    applyState(state);
    const nextGap = Math.max(0, state.next_stage_preview_quota - state.wallet_cash);
    showToast(
      `🛍️ 已购入【${itemName}】！剩余现金 ¥${state.wallet_cash.toLocaleString()}（距下关还差 ¥${nextGap.toLocaleString()}）`
    );
  } catch (err) {
    if (epoch !== sessionEpoch) return;
    showToast(err.message);
    if (btnEl && gameState) renderShopPhase(gameState);
  } finally {
    if (epoch === sessionEpoch) isTransitionPending = false;
  }
}

// ==================== Puppet Click Interaction ====================
function handlePuppetClick(collectorId) {
  if (!gameState) return;
  const col = (gameState.collectors || []).find((c) => c.collector_id === collectorId);
  if (!col) return;

  if (gameState.phase === "auction_live") {
    if (gameState.spotlight_left > 0 && !isSettling && !isLiveActionPending) {
      $("spotlight-picker").classList.add("hidden");
      triggerSpotlight(collectorId);
    } else if (!isLiveActionPending) {
      showPuppetInspectTip(col);
    }
    return;
  }
  showPuppetInspectTip(col);
}

function showPuppetInspectTip(col) {
  const tip = $("puppet-inspect-tip");
  const pos = stage.getPuppetScreenPos(col.collector_id);
  const stageW = $("stage-viewport").clientWidth || window.innerWidth;
  tip.style.left = `${Math.max(135, Math.min(stageW - 135, pos.x))}px`;
  tip.style.top = `${Math.max(120, pos.y - 16)}px`;
  tip.title = col.taste_detail || "";
  const likes = (col.preferred_tags || []).map((t) => `<span class="tip-chip pos">❤️ ${escHtml(t)}</span>`).join("");
  const dislikes = (col.disliked_tags || []).map((t) => `<span class="tip-chip neg">🚫 ${escHtml(t)}</span>`).join("");
  tip.innerHTML = `
    <div class="tip-profile-row">
      ${judgeAvatarImg(col.collector_id, "tip-avatar")}
      <div class="tip-profile-meta">
        <div class="tip-head">
          <h4>${escHtml(col.name)}</h4>
          <span class="tip-budget">💰 ¥${col.budget.toLocaleString()}</span>
        </div>
        <div class="tip-role">${escHtml(col.title)}</div>
      </div>
    </div>
    <div class="tip-chips-row">${likes}${dislikes}</div>
    <div class="tip-mini-rule">✓ ${escHtml(col.taste_short)}</div>
    <div class="tip-mini-rule neg">✗ ${escHtml(col.dislike_short)}</div>
  `;
  tip.classList.remove("hidden");
  if (inspectTipTimer) clearTimeout(inspectTipTimer);
  inspectTipTimer = setTimeout(hideInspectTip, 4800);
}

function hideInspectTip() {
  $("puppet-inspect-tip").classList.add("hidden");
}

// ==================== History, X-Ray, Config & Certificate Modals ====================
function openHistoryModal() {
  if (!gameState) return;
  const list = $("history-list");
  const entries = gameState.history || [];
  if (!entries.length) {
    list.innerHTML = `<div class="empty-tip">尚未开拍，历史出价与互怼语录会完整收录在这里。</div>`;
  } else {
    list.innerHTML = [...entries]
      .reverse()
      .map((h) => {
        const bidTag = h.bid_amount > 0 ? `<span class="history-bid">举牌 ¥${h.bid_amount.toLocaleString()}</span>` : h.beat_type === "reject" ? `<span style="color:#fda4af">拒拍 ¥0</span>` : "";
        const memTag = h.memory_note ? `<div class="history-memory">🧠 ${escHtml(h.memory_note)}</div>` : "";
        return `
          <div class="history-row" style="--row-col:${h.avatar_color || "#f5c542"}">
            <div class="history-meta">
              <span>第${h.stage_num}关·第${h.lot_in_stage}幅 · <strong>${escHtml(h.actor_name)}</strong></span>
              ${bidTag}
            </div>
            <div class="history-speech">${escHtml(h.speech)}</div>
            ${memTag}
          </div>
        `;
      })
      .join("");
  }
  $("modal-history").classList.remove("hidden");
}

async function toggleXRayDrawer() {
  const drawer = $("xray-drawer");
  const willOpen = drawer.classList.contains("hidden");
  drawer.classList.toggle("hidden", !willOpen);
  $("btn-xray").classList.toggle("active", willOpen);
  if (willOpen && gameState) {
    const epoch = sessionEpoch;
    const gid = gameState.game_id;
    try {
      const state = await api(`/api/games/${gid}?xray=true`);
      if (epoch !== sessionEpoch || !gameState || gameState.game_id !== gid) return;
      gameState.xray_traces = state.xray_traces;
      gameState.xray_count = state.xray_count;
      gameState.metrics = state.metrics;
      renderXRayDrawer(gameState);
    } catch (err) {
      if (epoch === sessionEpoch) showToast(err.message);
    }
  }
}

function renderXRayDrawer(state) {
  const m = state.metrics || {};
  $("xray-metrics").innerHTML = `
    <div class="xm-pill"><strong>${m.strict_refusals_total || 0}</strong>严格拒拍¥0</div>
    <div class="xm-pill"><strong>${m.rule_blocks_total || 0}</strong>规则拦截</div>
    <div class="xm-pill"><strong>${m.memory_callbacks_total || 0}</strong>跨回合记忆</div>
    <div class="xm-pill"><strong>${m.meme_hits_total || 0}</strong>梗图命中</div>
    <div class="xm-pill"><strong>${m.cliches_washed_total || 0}</strong>洗去AI味</div>
    <div class="xm-pill"><strong>${m.vlm_calls_live || 0}/${(m.vlm_calls_live || 0) + (m.vlm_calls_fallback || 0)}</strong>Live VLM</div>
  `;

  const traces = state.xray_traces || [];
  if (!traces.length) {
    $("xray-list").innerHTML = `<div class="empty-tip">提交一幅画作后，这里会实时展示多模态鉴画、严格品味打分、记忆回调与去AI味透视日志。</div>`;
    return;
  }
  $("xray-list").innerHTML = [...traces]
    .reverse()
    .map((t) => {
      const memHtml = t.memory_callback
        ? `<div class="xray-memory">🧠 记忆回溯：${escHtml(t.memory_callback.note)}</div>`
        : "";
      const washHtml =
        t.cliches_detected && t.cliches_detected.length
          ? `<div class="xray-wash">🧹 洗去AI腔 [${escHtml(t.cliches_detected.join(" / "))}]：<s>${escHtml(t.brain_draft || "")}</s></div>`
          : "";
      const memeHtml = t.meme_hit
        ? `<span class="xray-tag meme">🎭 ${escHtml(t.meme_hit.label)}</span>`
        : "";
      const modeHtml = `<span class="xray-tag">${escHtml(t.engine_mode || "rule")}</span>`;
      return `
      <div class="xray-item ${t.rule_blocked ? "blocked" : ""}">
        <div class="xray-head">
          <span>S${t.stage_num}-#${t.lot_num} ${escHtml(t.actor_name)} (${escHtml(t.stage)})</span>
          <span>活人度 ${t.living_human_score}</span>
        </div>
        <div class="xray-badges">${modeHtml}${memeHtml}</div>
        <div>🧠 ${escHtml(t.inner_thought)}</div>
        ${washHtml}
        ${t.mouth_output ? `<div style="margin-top:3px;color:#e2e8f0">💬 ${escHtml(t.mouth_output)}</div>` : ""}
        ${memHtml}
        ${(t.rule_checks || []).map((rc) => `<div class="xray-check">✓ ${escHtml(rc)}</div>`).join("")}
      </div>
    `;
    })
    .join("");
}

async function openCertificateModal(state) {
  $("gameover-reason-banner").textContent = state.game_over_reason || "拍卖生涯完美收官！";
  $("modal-certificate").classList.remove("hidden");
  await renderCertificateCanvas($("cert-canvas"), state);
}

// ==================== Static Event Bindings ====================
function bindStaticEvents() {
  // Drawing controls
  $("btn-reroll-prompt").addEventListener("click", async () => {
    if (!gameState || gameState.phase !== "drawing" || isTransitionPending) return;
    const epoch = sessionEpoch;
    isTransitionPending = true;
    const btn = $("btn-reroll-prompt");
    btn.disabled = true;
    try {
      const xray = !$("xray-drawer").classList.contains("hidden");
      const state = await api(`/api/games/${gameState.game_id}/reroll-prompt?xray=${xray}`, "POST");
      if (epoch !== sessionEpoch) return;
      applyState(state, { resetCanvas: false });
      if (xray) renderXRayDrawer(state);
      soundEngine.playMemePop();
      showToast(`🔀 已切换新题：${state.current_lot?.prompt_title || ""}`);
    } catch (err) {
      if (epoch !== sessionEpoch) return;
      showToast(err.message);
      renderDrawingPhase(gameState, false);
    } finally {
      if (epoch === sessionEpoch) isTransitionPending = false;
    }
  });
  $("btn-quick-draw").addEventListener("click", () => {
    const lot = gameState?.current_lot;
    studio.drawSoulPreset(lot?.global_lot_index || 1, {
      title: lot?.prompt_title || "",
      keywords: lot?.prompt_keywords || [],
      stageModifierId: gameState?.stage_modifier?.modifier_id || null,
    });
    soundEngine.playMemePop();
  });
  $("btn-ghost-draw").addEventListener("click", () => {
    if (activeBuffs.has("ghost_painter") && studio.usedGhostPainter) {
      showToast("🧑‍🎨 枪手已完稿！点击下方『🧑‍🎨 枪手』标签可撤回");
      return;
    }
    activeBuffs.add("ghost_painter");
    studio.drawGhostPainterMasterpiece(gameState?.stage_modifier?.modifier_id || null);
    renderBuffToggles(gameState?.inventory || {});
    updateLiveDrawingJudgeReactions(studio.getTelemetry());
    soundEngine.playBidChime(5);
    showToast("🧑‍🎨 美院枪手已秘密完稿！上拍估价 +65%，但有 22% 概率被验牌识破！");
  });
  $("btn-undo").addEventListener("click", () => studio.undo());
  $("btn-clear").addEventListener("click", () => studio.clear(true));

  $("brush-size").addEventListener("input", (e) => {
    studio.setSize(e.target.value);
    $("brush-size-label").textContent = `${e.target.value}px`;
  });

  document.querySelectorAll("#tool-bar .tool-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const tool = btn.dataset.tool;
      if (btn.classList.contains("locked")) {
        showToast("🔒 需在过关商店购买【喷枪与宽荧光笔】后才能使用！");
        return;
      }
      studio.setTool(tool);
      syncToolBarActive();
    });
  });

  $("btn-submit-painting").addEventListener("click", handleSubmitPainting);

  // Live auction actions
  $("btn-spotlight").addEventListener("click", () => {
    $("spotlight-picker").classList.toggle("hidden");
  });
  $("btn-urge").addEventListener("click", triggerUrge);
  $("btn-fast-settle").addEventListener("click", doSettleLot);

  // Lot result & Shop phase transition helper (prevents rapid double-click race & cross-session stale state)
  const withTransitionLock = async (btn, fn) => {
    if (!gameState || isTransitionPending) return;
    const epoch = sessionEpoch;
    isTransitionPending = true;
    if (btn) btn.disabled = true;
    try {
      await fn(epoch);
    } catch (err) {
      if (epoch === sessionEpoch) showToast(err.message);
    } finally {
      if (epoch === sessionEpoch) isTransitionPending = false;
      if (btn) btn.disabled = false;
    }
  };

  // Lot result actions
  $("btn-enter-shop").addEventListener("click", () =>
    withTransitionLock($("btn-enter-shop"), async (epoch) => {
      const state = await api(`/api/games/${gameState.game_id}/shop`, "POST");
      if (epoch !== sessionEpoch) return;
      applyState(state);
    })
  );
  $("btn-continue-lot").addEventListener("click", () =>
    withTransitionLock($("btn-continue-lot"), async (epoch) => {
      const state = await api(`/api/games/${gameState.game_id}/continue-lot`, "POST");
      if (epoch !== sessionEpoch) return;
      applyState(state, { resetCanvas: true });
    })
  );
  $("btn-retire-from-result").addEventListener("click", () =>
    withTransitionLock($("btn-retire-from-result"), async (epoch) => {
      const state = await api(`/api/games/${gameState.game_id}/retire`, "POST");
      if (epoch !== sessionEpoch) return;
      applyState(state);
    })
  );

  // Shop actions
  $("btn-next-stage").addEventListener("click", () =>
    withTransitionLock($("btn-next-stage"), async (epoch) => {
      const state = await api(`/api/games/${gameState.game_id}/next-stage`, "POST");
      if (epoch !== sessionEpoch) return;
      activeBuffs.clear();
      applyState(state, { resetCanvas: true });
      if (state.stage_modifier) {
        const m = state.stage_modifier;
        triggerDramaticCutIn(
          `🎭 ${state.stage_name} 特殊规则生效！`,
          `${m.icon} ${m.name} · ${m.short_rule}`,
          m.badge_color || "#a855f7"
        );
        showToast(`🎭 本关词条【${m.icon}${m.name}】！${m.short_rule}`, 3600);
      } else {
        showToast(`🚀 进入 ${state.stage_name}！4 位全新评委已入座，挑剔度提升至 ${state.stage_strictness}！`);
      }
    })
  );
  $("btn-shop-retire").addEventListener("click", () =>
    withTransitionLock($("btn-shop-retire"), async (epoch) => {
      const state = await api(`/api/games/${gameState.game_id}/retire`, "POST");
      if (epoch !== sessionEpoch) return;
      applyState(state);
    })
  );

  // Top HUD buttons
  $("hud-modifier-pill").addEventListener("click", () => {
    if (!gameState) return;
    const mod = gameState.stage_modifier;
    const nextMod = gameState.next_stage_modifier;
    if (mod) {
      showToast(`🎭 当前规则【${mod.icon}${mod.name}】：${mod.desc}`, 4000);
    } else if (nextMod) {
      showToast(`🌱 本关常规热身！🔮 下关预告【${nextMod.icon}${nextMod.name}】：${nextMod.short_rule}`, 4000);
    }
  });
  $("btn-history").addEventListener("click", openHistoryModal);
  $("btn-close-history").addEventListener("click", () => $("modal-history").classList.add("hidden"));

  $("btn-xray").addEventListener("click", toggleXRayDrawer);
  $("btn-close-xray").addEventListener("click", toggleXRayDrawer);

  $("btn-config").addEventListener("click", () => {
    const cfg = loadSavedConfig();
    $("cfg-api-key").value = cfg.api_key || "";
    $("cfg-base-url").value = cfg.base_url || "";
    $("cfg-vlm-model").value = cfg.vlm_model || "";
    $("cfg-text-model").value = cfg.text_model || "";
    if (gameState && gameState.vlm_provider_label) {
      $("cfg-provider-status").textContent = `当前引擎：${gameState.vlm_provider_label}`;
    }
    $("modal-config").classList.remove("hidden");
  });
  $("btn-close-config").addEventListener("click", () => $("modal-config").classList.add("hidden"));
  $("btn-save-config").addEventListener("click", async () => {
    const cfg = {
      api_key: $("cfg-api-key").value.trim(),
      base_url: $("cfg-base-url").value.trim(),
      vlm_model: $("cfg-vlm-model").value.trim(),
      text_model: $("cfg-text-model").value.trim(),
    };
    localStorage.setItem(CFG_KEY, JSON.stringify(cfg));
    if (gameState) {
      try {
        const xray = !$("xray-drawer").classList.contains("hidden");
        const state = await api(`/api/games/${gameState.game_id}/config?xray=${xray}`, "POST", cfg);
        gameState = state;
        $("cfg-provider-status").textContent = `当前引擎：${state.vlm_provider_label}`;
        if (xray) renderXRayDrawer(state);
      } catch (err) {
        showToast(err.message);
      }
    }
    $("modal-config").classList.add("hidden");
    showToast("✅ 模型配置已保存！");
  });

  $("btn-sfx").addEventListener("click", () => {
    soundEngine.sfxEnabled = !soundEngine.sfxEnabled;
    $("btn-sfx").textContent = soundEngine.sfxEnabled ? "🔊" : "🔇";
    $("btn-sfx").classList.toggle("active", soundEngine.sfxEnabled);
  });
  $("btn-tts").addEventListener("click", () => {
    soundEngine.ttsEnabled = !soundEngine.ttsEnabled;
    $("btn-tts").classList.toggle("active", soundEngine.ttsEnabled);
    if (!soundEngine.ttsEnabled) soundEngine.stopSpeech();
    showToast(soundEngine.ttsEnabled ? "🎙️ 已开启评委分音调语音播报" : "🎙️ 已静音语音播报");
  });

  $("btn-restart").addEventListener("click", startNewGame);
  $("btn-cert-restart").addEventListener("click", startNewGame);
  $("btn-dock-restart").addEventListener("click", startNewGame);
  $("btn-reopen-cert").addEventListener("click", () => {
    if (gameState && gameState.phase === "game_over") openCertificateModal(gameState);
  });
  $("btn-dismiss-guide").addEventListener("click", () => {
    try {
      localStorage.setItem(GUIDE_DISMISSED_KEY, "1");
    } catch {
      /* ignore storage errors */
    }
    $("first-run-guide").classList.add("hidden");
  });
  $("btn-close-cert").addEventListener("click", () => $("modal-certificate").classList.add("hidden"));
  $("btn-download-cert").addEventListener("click", () => {
    const a = document.createElement("a");
    a.download = `灵魂画手真迹证_${Date.now()}.png`;
    a.href = $("cert-canvas").toDataURL("image/png");
    a.click();
    const cert = gameState?.certificate;
    if (cert) {
      const totalRev = Number(cert.total_lifetime_revenue ?? cert.total_revenue ?? 0);
      const patron = cert.top_patron_name ? ` · 大冤种金主：${cert.top_patron_name}` : "";
      showToast(`📥 已导出高清《真迹手账证 PNG》！累计成交 ¥${totalRev.toLocaleString()}${patron}`, 3600);
    } else {
      showToast("📥 已导出高清《真迹手账证 PNG》！");
    }
  });

  // Dismiss inspect tip & spotlight picker when clicking outside
  document.addEventListener("pointerdown", (e) => {
    const tip = $("puppet-inspect-tip");
    if (!tip.classList.contains("hidden") && !tip.contains(e.target) && e.target.tagName !== "CANVAS") {
      hideInspectTip();
    }
    const picker = $("spotlight-picker");
    const spotBtn = $("btn-spotlight");
    if (!picker.classList.contains("hidden") && !picker.contains(e.target) && !spotBtn.contains(e.target)) {
      picker.classList.add("hidden");
    }
  });

  // Keyboard shortcuts: Escape dismiss; Ctrl/Cmd + Z undo in drawing; Space quick-settle in live auction
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      $("spotlight-picker").classList.add("hidden");
      hideInspectTip();
      $("modal-history").classList.add("hidden");
      $("modal-config").classList.add("hidden");
      $("modal-certificate").classList.add("hidden");
      if (!$("xray-drawer").classList.contains("hidden")) {
        $("xray-drawer").classList.add("hidden");
        $("btn-xray").classList.remove("active");
      }
      return;
    }
    if (!gameState) return;
    const tag = (e.target && e.target.tagName) || "";
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "BUTTON") return;
    if (gameState.phase === "drawing" && (e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") {
      e.preventDefault();
      studio.undo();
    } else if (gameState.phase === "auction_live" && e.code === "Space" && !isSettling && !isLiveActionPending) {
      const anyModalOpen = !$("modal-history").classList.contains("hidden")
        || !$("modal-config").classList.contains("hidden")
        || !$("modal-certificate").classList.contains("hidden");
      if (!anyModalOpen) {
        e.preventDefault();
        doSettleLot();
      }
    }
  });
}

boot();
