// PixiJS v8 60FPS 2D 动画拍卖舞台引擎（8 位 AI 高质立绘 Sprite + 剧场鎏金画框 + 聚光灯 + 金币喷泉 + 落槌震屏）
import * as PIXI from "/static/vendor/pixi.min.mjs";

const ASSET_VER = "2.6.0";

const JUDGE_PORTRAIT_IDS = [
  "ajing",
  "laolin",
  "xiaochen",
  "shuangshuang",
  "qianlao",
  "wangzong",
  "yebanxian",
  "juzuo",
];

const TASTE_ICON_BADGE = {
  ajing: "🤡 抽象",
  laolin: "🖤 极简",
  xiaochen: "💼 职场",
  shuangshuang: "🎨 多彩",
  qianlao: "🏛️ ≥14笔",
  wangzong: "👑 满画金",
  yebanxian: "🔮 玄学",
  juzuo: "🍊 暖猫",
};

const ARCHETYPE_PALETTE = {
  ajing:        { outfit: 0x0284c7, accent: 0x38bdf8, chair: 0x162942 },
  laolin:       { outfit: 0x1e1b2e, accent: 0xa78bfa, chair: 0x261c3d },
  xiaochen:     { outfit: 0x059669, accent: 0x34d399, chair: 0x14332a },
  shuangshuang: { outfit: 0xdb2777, accent: 0xf472b6, chair: 0x3d142c },
  qianlao:      { outfit: 0x7f1d1d, accent: 0xe2e8f0, chair: 0x38151b },
  wangzong:     { outfit: 0xb91c1c, accent: 0xfacc15, chair: 0x421515 },
  yebanxian:    { outfit: 0x581c87, accent: 0xc084fc, chair: 0x2a1447 },
  juzuo:        { outfit: 0xea580c, accent: 0xfb923c, chair: 0x422010 },
};

function getPortraitUrl(judgeId) {
  return `/static/assets/judges/${judgeId}.png?v=${ASSET_VER}`;
}

class JudgePuppet {
  constructor(collector, textureMap, onSelect) {
    this.collector = collector;
    this.id = collector.collector_id;
    this.arch = collector.visual_archetype || "ajing";
    this.pal = ARCHETYPE_PALETTE[this.arch] || ARCHETYPE_PALETTE.ajing;
    this.textureMap = textureMap;

    this.root = new PIXI.Container();
    this.root.eventMode = "static";
    this.root.cursor = "pointer";
    this.root.on("pointerdown", () => onSelect && onSelect(this.id));

    this.animState = "idle"; // idle | talking | bidding | hyped | angry | disgusted | bored
    this.animTimer = 0;
    this.phaseOffset = Math.random() * Math.PI * 2;
    this.bidValue = 0;
    this.baseY = 0;

    this._buildRig();
  }

  _buildRig() {
    const p = this.pal;

    // 1. Velvet theater wingback chair silhouette behind portrait
    const chair = new PIXI.Graphics();
    chair.roundRect(-60, -64, 120, 106, 22);
    chair.fill({ color: 0x2b0c18, alpha: 0.94 });
    chair.stroke({ color: 0x926422, width: 2 });
    this.root.addChild(chair);

    // 2. Reactive Aura Glow (pulses behind portrait on talk/bid/hyped/angry!)
    this.auraGlow = new PIXI.Graphics();
    this.auraGlow.roundRect(-58, -78, 116, 120, 22);
    this.auraGlow.fill({ color: p.accent, alpha: 0.25 });
    this.auraGlow.alpha = 0;
    this.root.addChild(this.auraGlow);

    // 3. Animated Body Container (breathing, bounce, squash/stretch)
    this.bodyWrap = new PIXI.Container();
    this.root.addChild(this.bodyWrap);

    // 4. Portrait Card Container centered around bust center (0, -18) for clean tilts
    this.portraitWrap = new PIXI.Container();
    this.portraitWrap.position.set(0, -18);
    this.bodyWrap.addChild(this.portraitWrap);

    // Deep studio card backing matching portrait background (#141824)
    const cardBg = new PIXI.Graphics();
    cardBg.roundRect(-52, -54, 104, 108, 18);
    cardBg.fill(0x141824);
    this.portraitWrap.addChild(cardBg);

    // Rounded-arch mask so the high-res Sprite fits inside the gilded theater frame
    const portraitMask = new PIXI.Graphics();
    portraitMask.roundRect(-52, -54, 104, 108, 18);
    portraitMask.fill(0xffffff);
    this.portraitWrap.addChild(portraitMask);

    // High-Res Judge Portrait Sprite
    const tex = this.textureMap.get(this.id) || PIXI.Texture.EMPTY;
    this.portraitSprite = new PIXI.Sprite(tex);
    this.portraitSprite.anchor.set(0.5);
    this.portraitSprite.position.set(0, 0);
    this.portraitSprite.width = 108;
    this.portraitSprite.height = 108;
    this.portraitSprite.mask = portraitMask;
    this.portraitWrap.addChild(this.portraitSprite);

    // Fallback async load if texture wasn't preloaded yet
    if (tex === PIXI.Texture.EMPTY) {
      PIXI.Assets.load(getPortraitUrl(this.id))
        .then((loaded) => {
          if (loaded && this.portraitSprite && !this.portraitSprite.destroyed) {
            this.textureMap.set(this.id, loaded);
            this.portraitSprite.texture = loaded;
            this.portraitSprite.width = 108;
            this.portraitSprite.height = 108;
          }
        })
        .catch(() => {});
    }

    // Subtle dark mood veil for bored/disgusted states
    this.moodVeil = new PIXI.Graphics();
    this.moodVeil.roundRect(-52, -54, 104, 108, 18);
    this.moodVeil.fill({ color: 0x090d16, alpha: 0.35 });
    this.moodVeil.alpha = 0;
    this.portraitWrap.addChild(this.moodVeil);

    // Ornate Gilded Theater Bezel + Persona Accent Inner Trim
    this.frameBorder = new PIXI.Graphics();
    this.frameBorder.roundRect(-52, -54, 104, 108, 18);
    this.frameBorder.stroke({ color: 0xd4a348, width: 3 });
    this.frameBorder.roundRect(-49, -51, 98, 102, 15);
    this.frameBorder.stroke({ color: p.accent, width: 1.5, alpha: 0.68 });
    this.portraitWrap.addChild(this.frameBorder);

    // 5. Right Arm + Golden Auction Paddle (swings UP beside portrait frame when bidding!)
    this.rightArmWrap = new PIXI.Container();
    this.rightArmWrap.position.set(44, 18);
    const rArm = new PIXI.Graphics();
    rArm.roundRect(-5, -4, 12, 30, 6).fill(p.outfit).stroke({ color: 0x0b0d14, width: 2 });
    this.rightArmWrap.addChild(rArm);

    this.paddleWrap = new PIXI.Container();
    this.paddleWrap.position.set(1, 26);
    this.paddleWrap.visible = false;
    const stick = new PIXI.Graphics();
    stick.roundRect(-3, -24, 6, 28, 3).fill(0x92400e);
    stick.roundRect(-34, -58, 68, 36, 10).fill(0xf5c542).stroke({ color: 0x78350f, width: 3 });
    this.paddleWrap.addChild(stick);
    this.paddleText = new PIXI.Text({
      text: "¥500",
      style: {
        fontFamily: "PingFang SC, Microsoft YaHei, sans-serif",
        fontSize: 14,
        fontWeight: "900",
        fill: 0x111827,
      },
    });
    this.paddleText.anchor.set(0.5);
    this.paddleText.position.set(0, -40);
    this.paddleWrap.addChild(this.paddleText);
    this.rightArmWrap.addChild(this.paddleWrap);
    this.bodyWrap.addChild(this.rightArmWrap);

    // 6. Floating status FX container above portrait frame (Zzz, 💢, 🚀 猛涨!, mood pill)
    this.fxWrap = new PIXI.Container();
    this.fxWrap.position.set(0, -88);
    this.root.addChild(this.fxWrap);

    // 7. Desk / Nameplate in front of portrait podium (compact icon + budget bar)
    const desk = new PIXI.Graphics();
    desk.roundRect(-84, 36, 168, 48, 10);
    desk.fill({ color: 0x161b2c, alpha: 0.97 });
    desk.stroke({ color: p.accent, width: 2 });
    this.root.addChild(desk);

    this.nameLabel = new PIXI.Text({
      text: `${this.collector.avatar_emoji} ${this.collector.name}`,
      style: {
        fontFamily: "PingFang SC, Microsoft YaHei, sans-serif",
        fontSize: 13.5,
        fontWeight: "800",
        fill: 0xf8fafc,
      },
    });
    this.nameLabel.anchor.set(0.5, 0);
    this.nameLabel.position.set(0, 40);
    this.root.addChild(this.nameLabel);

    const tasteIcon = TASTE_ICON_BADGE[this.id] || "🎨 鉴赏";
    this.subLabel = new PIXI.Text({
      text: `💰¥${this.collector.budget.toLocaleString()} · ${tasteIcon}`,
      style: {
        fontFamily: "PingFang SC, Microsoft YaHei, sans-serif",
        fontSize: 11,
        fontWeight: "700",
        fill: p.accent,
      },
    });
    this.subLabel.anchor.set(0.5, 0);
    this.subLabel.position.set(0, 59);
    this.root.addChild(this.subLabel);

    this.budgetBarBg = new PIXI.Graphics();
    this.budgetBarBg.roundRect(-72, 76, 144, 4, 2).fill({ color: 0xffffff, alpha: 0.12 });
    this.root.addChild(this.budgetBarBg);

    this.budgetBarFill = new PIXI.Graphics();
    this.root.addChild(this.budgetBarFill);
    this._redrawBudgetBar();
  }

  _redrawBudgetBar() {
    if (!this.budgetBarFill) return;
    const initB = Math.max(1, this.collector.initial_budget || this.collector.budget || 1);
    const ratio = Math.max(0, Math.min(1, this.collector.budget / initB));
    this.budgetBarFill.clear();
    if (ratio > 0) {
      this.budgetBarFill
        .roundRect(-72, 76, Math.max(6, Math.round(144 * ratio)), 4, 2)
        .fill(this.pal.accent);
    }
  }

  updateCollectorData(collector) {
    this.collector = collector;
    const tasteIcon = TASTE_ICON_BADGE[this.id] || "🎨 鉴赏";
    this.subLabel.text = `💰¥${collector.budget.toLocaleString()} · ${tasteIcon}`;
    this._redrawBudgetBar();
    if (collector.refused_lot && !this.paddleWrap.visible && this.animState !== "bored" && this.animState !== "disgusted") {
      this.setState(this.arch === "juzuo" || this.arch === "xiaochen" ? "bored" : "disgusted", 0);
    }
  }

  setState(state, bidAmount = 0) {
    this.customBadgeText = "";
    this.customBadgeColor = null;
    this.animState = state;
    this.animTimer = 0;
    if (bidAmount > 0) {
      this.bidValue = bidAmount;
      this.paddleText.text = `¥${bidAmount.toLocaleString()}`;
      this.paddleWrap.visible = true;
    } else {
      this.paddleWrap.visible = false;
    }
    this._rebuildFx();
  }

  // 作画阶段台下实时围观反应（Passpartout × 桌宠活人感！）
  setDrawingPreview(animState, badgeText, badgeColor) {
    this.animState = animState;
    this.paddleWrap.visible = false;
    this.customBadgeText = badgeText || "";
    this.customBadgeColor = badgeColor || 0xfacc15;
    this._rebuildFx();
  }

  _rebuildFx() {
    this.fxWrap.removeChildren();
    this.fxWrap.y = -88;
    if (this.customBadgeText) {
      const bg = new PIXI.Graphics();
      const col = this.customBadgeColor || 0xfacc15;
      bg.roundRect(-48, -13, 96, 24, 12).fill({ color: 0x0f172a, alpha: 0.94 }).stroke({ color: col, width: 1.8 });
      const t = new PIXI.Text({
        text: this.customBadgeText,
        style: {
          fontFamily: "PingFang SC, Microsoft YaHei, sans-serif",
          fontSize: 11.5,
          fontWeight: "800",
          fill: col,
        },
      });
      t.anchor.set(0.5);
      t.position.set(0, -1);
      this.fxWrap.addChild(bg, t);
      return;
    }
    if (this.animState === "bored") {
      const t = new PIXI.Text({
        text: "Zzz...",
        style: { fontSize: 15, fontWeight: "800", fill: 0x94a3b8 },
      });
      t.anchor.set(0.5);
      this.fxWrap.addChild(t);
    } else if (this.animState === "angry") {
      const t = new PIXI.Text({
        text: "💢",
        style: { fontSize: 22 },
      });
      t.anchor.set(0.5);
      this.fxWrap.addChild(t);
    } else if (this.animState === "hyped") {
      const t = new PIXI.Text({
        text: "🚀 猛涨!",
        style: { fontSize: 13.5, fontWeight: "900", fill: 0xfde047 },
      });
      t.anchor.set(0.5);
      this.fxWrap.addChild(t);
    } else if (this.animState === "disgusted") {
      const t = new PIXI.Text({
        text: "PASS",
        style: { fontSize: 12, fontWeight: "900", fill: 0xfb7185 },
      });
      t.anchor.set(0.5);
      this.fxWrap.addChild(t);
    }
  }

  tick(dt, t) {
    this.animTimer += dt;
    const breathe = Math.sin(t * 2.2 + this.phaseOffset) * 2.0;
    this.bodyWrap.y = breathe;
    this.bodyWrap.x = 0;
    this.portraitWrap.rotation = Math.sin(t * 1.35 + this.phaseOffset) * 0.018;
    this.portraitWrap.scale.set(1 + Math.sin(t * 2.2 + this.phaseOffset) * 0.012);
    this.portraitSprite.tint = 0xffffff;
    this.moodVeil.alpha = 0;
    this.auraGlow.alpha = 0;
    this.auraGlow.tint = this.pal.accent;
    this.root.alpha = 1.0;

    if (this.animState === "talking") {
      this.bodyWrap.y = -Math.abs(Math.sin(t * 7.2)) * 5;
      this.portraitWrap.rotation = Math.sin(t * 5.2 + this.phaseOffset) * 0.04;
      this.portraitWrap.scale.set(1.035 + Math.sin(t * 10) * 0.015);
      this.auraGlow.alpha = 0.48 + Math.sin(t * 6) * 0.16;
      this.rightArmWrap.rotation = -0.35 + Math.sin(t * 8) * 0.25;
    } else if (this.animState === "bidding") {
      this.bodyWrap.y = -Math.abs(Math.sin(t * 4.2)) * 3;
      this.portraitWrap.scale.set(1.03);
      this.auraGlow.tint = 0xfacc15;
      this.auraGlow.alpha = 0.55 + Math.sin(t * 5) * 0.15;
      const armRot = -2.32 + Math.sin(t * 5.2) * 0.05;
      this.rightArmWrap.rotation = armRot;
      this.paddleWrap.rotation = -armRot + Math.sin(t * 5.2) * 0.04;
    } else if (this.animState === "hyped") {
      this.bodyWrap.y = -Math.abs(Math.sin(t * 9.5)) * 8.5;
      const pop = 1.085 + Math.sin(t * 10) * 0.025;
      this.portraitWrap.scale.set(pop);
      this.portraitWrap.rotation = Math.sin(t * 8) * 0.045;
      this.auraGlow.tint = 0xfde047;
      this.auraGlow.alpha = 0.85 + Math.sin(t * 12) * 0.15;
      const armRot = -2.36 + Math.sin(t * 12) * 0.14;
      this.rightArmWrap.rotation = armRot;
      this.paddleWrap.rotation = -armRot + Math.sin(t * 12) * 0.09;
    } else if (this.animState === "angry") {
      this.bodyWrap.x = Math.sin(t * 44) * 3.4;
      this.portraitWrap.rotation = Math.sin(t * 22) * 0.04;
      this.portraitSprite.tint = 0xffd1d1;
      this.auraGlow.tint = 0xef4444;
      this.auraGlow.alpha = 0.72 + Math.sin(t * 16) * 0.22;
      this.rightArmWrap.rotation = -0.85;
    } else if (this.animState === "disgusted") {
      this.portraitWrap.rotation = -0.08 + Math.sin(t * 3.4) * 0.03;
      this.portraitWrap.scale.set(0.94);
      this.portraitSprite.tint = 0xb8c2d4;
      this.moodVeil.alpha = 0.45;
      this.root.alpha = 0.78;
      this.rightArmWrap.rotation = 0.22;
    } else if (this.animState === "bored") {
      this.bodyWrap.y = 3 + Math.sin(t * 1.1 + this.phaseOffset) * 1.5;
      this.portraitWrap.rotation = 0.09 + Math.sin(t * 1.1) * 0.03;
      this.portraitWrap.scale.set(0.95);
      this.portraitSprite.tint = 0xb4bed0;
      this.moodVeil.alpha = 0.48;
      this.root.alpha = 0.78;
      this.rightArmWrap.rotation = 0.08;
      this.fxWrap.y = -88 - (t * 14) % 18;
    } else {
      this.rightArmWrap.rotation = 0.05;
    }
  }
}

export class AuctionStageEngine {
  constructor(mountEl, onPuppetClick) {
    this.mountEl = mountEl;
    this.onPuppetClick = onPuppetClick;
    this.app = null;
    this.puppets = new Map();
    this.textures = new Map();
    this.particles = [];
    this.coins = [];
    this.spotlightTargetX = 0.5;
    this.spotlightCurrentX = 0.5;
    this.spotlightIntensity = 0.22;
    this.shakeTime = 0;
    this.stageTheme = 1;
    this.elapsed = 0;
  }

  async init() {
    this.app = new PIXI.Application();
    await this.app.init({
      resizeTo: this.mountEl,
      backgroundAlpha: 0,
      antialias: true,
      resolution: Math.min(window.devicePixelRatio || 1, 2),
      autoDensity: true,
    });
    this.mountEl.innerHTML = "";
    this.mountEl.appendChild(this.app.canvas);

    this.bgLayer = new PIXI.Container();
    this.lightLayer = new PIXI.Container();
    this.puppetLayer = new PIXI.Container();
    this.fxLayer = new PIXI.Container();
    this.app.stage.addChild(this.bgLayer, this.lightLayer, this.puppetLayer, this.fxLayer);

    await this._preloadJudgePortraits();
    this._drawStageBackdrop();
    this._initAmbientDust();
    this._initSpotlights();

    this.app.ticker.add((ticker) => this._tick(ticker.deltaMS / 1000));
    window.addEventListener("resize", () => this._relayout());
  }

  async _preloadJudgePortraits() {
    await Promise.all(
      JUDGE_PORTRAIT_IDS.map(async (jid) => {
        try {
          const tex = await PIXI.Assets.load(getPortraitUrl(jid));
          if (tex) this.textures.set(jid, tex);
        } catch {
          // Graceful fallback if single asset load fails
        }
      })
    );
  }

  setStageTheme(stageNum) {
    this.stageTheme = stageNum;
    this._drawStageBackdrop();
  }

  _drawStageBackdrop() {
    if (!this.app) return;
    this.bgLayer.removeChildren();
    const W = this.app.screen.width;
    const H = this.app.screen.height;

    const g = new PIXI.Graphics();
    // Rich dark gallery floor & velvet theater drapes varying by Stage!
    const curtainColor = this.stageTheme === 1 ? 0x2b1b22 : this.stageTheme === 2 ? 0x1a2238 : 0x450a1a;
    const floorColor = this.stageTheme === 1 ? 0x15131c : this.stageTheme === 2 ? 0x101727 : 0x181018;

    // Floor horizon
    g.rect(0, H * 0.68, W, H * 0.32).fill({ color: floorColor, alpha: 0.9 });
    g.moveTo(0, H * 0.68).lineTo(W, H * 0.68).stroke({ color: 0xd4a348, width: 2, alpha: 0.45 });

    // Left & Right Theater Velvet Curtains
    const cw = Math.min(130, W * 0.1);
    g.poly([0, 0, cw, 0, cw * 0.68, H * 0.55, cw * 0.9, H, 0, H]).fill({ color: curtainColor, alpha: 0.88 });
    g.poly([W, 0, W - cw, 0, W - cw * 0.68, H * 0.55, W - cw * 0.9, H, W, H]).fill({ color: curtainColor, alpha: 0.88 });

    // Ornate Gold Proscenium Trim
    g.moveTo(cw, 0).lineTo(cw * 0.68, H * 0.55).lineTo(cw * 0.9, H).stroke({ color: 0xf5c542, width: 2.5, alpha: 0.45 });
    g.moveTo(W - cw, 0).lineTo(W - cw * 0.68, H * 0.55).lineTo(W - cw * 0.9, H).stroke({ color: 0xf5c542, width: 2.5, alpha: 0.45 });

    this.bgLayer.addChild(g);
  }

  _initSpotlights() {
    this.mainBeam = new PIXI.Graphics();
    this.lightLayer.addChild(this.mainBeam);
  }

  _initAmbientDust() {
    for (let i = 0; i < 28; i++) {
      const dot = new PIXI.Graphics();
      dot.circle(0, 0, 1.5 + Math.random() * 2).fill({ color: 0xfde68a, alpha: 0.25 + Math.random() * 0.35 });
      dot.x = Math.random() * (this.app.screen.width || 1280);
      dot.y = Math.random() * (this.app.screen.height || 760);
      this.fxLayer.addChild(dot);
      this.particles.push({
        gfx: dot,
        vx: (Math.random() - 0.5) * 10,
        vy: -6 - Math.random() * 12,
        life: -1, // eternal ambient dust
      });
    }
  }

  setCollectors(collectors) {
    if (!this.app) return;
    const ids = collectors.map((c) => c.collector_id).join(",");
    const existingIds = Array.from(this.puppets.keys()).join(",");

    if (ids !== existingIds) {
      this.puppetLayer.removeChildren();
      this.puppets.clear();
      for (const c of collectors) {
        const puppet = new JudgePuppet(c, this.textures, (cid) => this.onPuppetClick && this.onPuppetClick(cid));
        this.puppets.set(c.collector_id, puppet);
        this.puppetLayer.addChild(puppet.root);
      }
      this._relayout();
    } else {
      for (const c of collectors) {
        const puppet = this.puppets.get(c.collector_id);
        if (puppet) puppet.updateCollectorData(c);
      }
    }
  }

  _relayout() {
    if (!this.app) return;
    this._drawStageBackdrop();
    const W = this.app.screen.width;
    const H = this.app.screen.height;
    const arr = Array.from(this.puppets.values());
    const n = arr.length || 4;
    const margin = Math.min(180, W * 0.14);
    const span = Math.max(300, W - margin * 2);
    const yPos = H - 118;
    const scale = W < 960 ? 0.82 : 1.0;

    arr.forEach((p, idx) => {
      const frac = n === 1 ? 0.5 : idx / (n - 1);
      p.root.position.set(margin + frac * span, yPos);
      p.root.scale.set(scale);
      p.baseY = yPos;
    });
  }

  getPuppetScreenPos(collectorId) {
    const p = this.puppets.get(collectorId);
    if (!p || !this.app) return { x: window.innerWidth / 2, y: window.innerHeight - 170 };
    return { x: p.root.x, y: p.root.y - 98 };
  }

  setPuppetState(collectorId, animState, bidAmount = 0) {
    const p = this.puppets.get(collectorId);
    if (!p) return;
    p.setState(animState, bidAmount);
    this.focusSpotlight(collectorId);
    if (bidAmount > 0) {
      this._spawnSparkles(p.root.x, p.root.y - 60, 0xfacc15, 14);
    }
  }

  lowerOtherPaddles(activeLeaderId, prevLeaderId = null, outbidState = "idle") {
    for (const p of this.puppets.values()) {
      if (p.id === activeLeaderId) continue;
      if (p.animState === "bidding" || p.animState === "hyped" || p.paddleWrap.visible) {
        const nextState = p.id === prevLeaderId ? outbidState : "idle";
        p.setState(nextState, 0);
      }
    }
  }

  resetAllPuppetsIdle() {
    for (const p of this.puppets.values()) {
      p.setState("idle", 0);
    }
    this.spotlightTargetX = 0.5;
    this.spotlightIntensity = 0.16;
  }

  setDrawingReaction(collectorId, animState, badgeText, badgeColor) {
    const p = this.puppets.get(collectorId);
    if (!p) return;
    p.setDrawingPreview(animState, badgeText, badgeColor);
  }

  triggerMicroShake(duration = 0.22) {
    this.shakeTime = Math.max(this.shakeTime, duration);
  }

  triggerSurgeBurst(collectorId = null) {
    if (!this.app) return;
    const p = collectorId ? this.puppets.get(collectorId) : null;
    if (p) {
      this._spawnSparkles(p.root.x, p.root.y - 68, 0xfde047, 14);
      this._spawnSparkles(p.root.x, p.root.y - 68, 0xf97316, 8);
    }
  }

  focusSpotlight(collectorId) {
    const p = this.puppets.get(collectorId);
    if (!p || !this.app) return;
    this.spotlightTargetX = p.root.x / Math.max(1, this.app.screen.width);
    this.spotlightIntensity = 0.34;
  }

  triggerGavelImpact(winnerId = null, bigCelebration = false) {
    this.shakeTime = 0.38;
    if (winnerId && this.puppets.has(winnerId)) {
      const p = this.puppets.get(winnerId);
      this._spawnCoinFountain(p.root.x, p.root.y - 40, this.app.screen.width * 0.55, 28, 18);
      this._spawnSparkles(p.root.x, p.root.y - 65, 0xfde047, 24);
    }
    if (bigCelebration) {
      this.triggerConfetti();
    }
  }

  triggerConfetti() {
    if (!this.app) return;
    const W = this.app.screen.width;
    const colors = [0xfacc15, 0x38bdf8, 0xf472b6, 0x34d399, 0xa78bfa];
    for (let i = 0; i < 65; i++) {
      const g = new PIXI.Graphics();
      g.rect(-4, -3, 8, 6).fill(colors[i % colors.length]);
      g.x = W * (0.2 + Math.random() * 0.6);
      g.y = 40 + Math.random() * 80;
      this.fxLayer.addChild(g);
      this.particles.push({
        gfx: g,
        vx: (Math.random() - 0.5) * 260,
        vy: -80 + Math.random() * 140,
        gravity: 340,
        spin: (Math.random() - 0.5) * 10,
        life: 2.2 + Math.random() * 1.1,
      });
    }
  }

  _spawnSparkles(x, y, color, count) {
    for (let i = 0; i < count; i++) {
      const g = new PIXI.Graphics();
      g.circle(0, 0, 2.5 + Math.random() * 2.5).fill(color);
      g.x = x;
      g.y = y;
      this.fxLayer.addChild(g);
      const ang = Math.random() * Math.PI * 2;
      const spd = 60 + Math.random() * 140;
      this.particles.push({
        gfx: g,
        vx: Math.cos(ang) * spd,
        vy: Math.sin(ang) * spd - 40,
        gravity: 220,
        life: 0.7 + Math.random() * 0.4,
      });
    }
  }

  _spawnCoinFountain(sx, sy, tx, ty, count) {
    for (let i = 0; i < count; i++) {
      const g = new PIXI.Graphics();
      g.circle(0, 0, 8).fill(0xfacc15).stroke({ color: 0xb45309, width: 2 });
      g.circle(0, 0, 4).stroke({ color: 0xfef08a, width: 1.5 });
      g.x = sx + (Math.random() - 0.5) * 30;
      g.y = sy;
      this.fxLayer.addChild(g);
      this.coins.push({
        gfx: g,
        sx: g.x,
        sy: g.y,
        cx: (sx + tx) / 2 + (Math.random() - 0.5) * 160,
        cy: Math.min(sy, ty) - 90 - Math.random() * 100,
        tx,
        ty,
        t: -i * 0.04,
        dur: 0.72 + Math.random() * 0.25,
      });
    }
  }

  _tick(dt) {
    this.elapsed += dt;
    const W = this.app.screen.width;
    const H = this.app.screen.height;

    // Screen shake decay
    if (this.shakeTime > 0) {
      this.shakeTime = Math.max(0, this.shakeTime - dt);
      const amp = this.shakeTime * 22;
      this.app.stage.x = (Math.random() - 0.5) * amp;
      this.app.stage.y = (Math.random() - 0.5) * amp;
    } else {
      this.app.stage.x = 0;
      this.app.stage.y = 0;
    }

    // Smooth volumetric spotlight sweep
    this.spotlightCurrentX += (this.spotlightTargetX - this.spotlightCurrentX) * Math.min(1, dt * 6);
    const lx = this.spotlightCurrentX * W;
    this.mainBeam.clear();
    this.mainBeam.poly([W * 0.5 - 24, 0, W * 0.5 + 24, 0, lx + 125, H, lx - 125, H]);
    this.mainBeam.fill({ color: 0xfef08a, alpha: this.spotlightIntensity * 0.32 });

    // Animate all 4 judge puppets!
    for (const p of this.puppets.values()) {
      p.tick(dt, this.elapsed);
    }

    // Update particles
    for (let i = this.particles.length - 1; i >= 0; i--) {
      const pt = this.particles[i];
      pt.gfx.x += pt.vx * dt;
      pt.gfx.y += pt.vy * dt;
      if (pt.gravity) pt.vy += pt.gravity * dt;
      if (pt.spin) pt.gfx.rotation += pt.spin * dt;

      if (pt.life < 0) {
        if (pt.gfx.y < -10) pt.gfx.y = H + 10;
        if (pt.gfx.x < -10) pt.gfx.x = W + 10;
        if (pt.gfx.x > W + 10) pt.gfx.x = -10;
      } else {
        pt.life -= dt;
        pt.gfx.alpha = Math.max(0, Math.min(1, pt.life));
        if (pt.life <= 0) {
          this.fxLayer.removeChild(pt.gfx);
          pt.gfx.destroy();
          this.particles.splice(i, 1);
        }
      }
    }

    // Update flying coins
    for (let i = this.coins.length - 1; i >= 0; i--) {
      const c = this.coins[i];
      c.t += dt;
      if (c.t < 0) continue;
      const u = Math.min(1, c.t / c.dur);
      const inv = 1 - u;
      c.gfx.x = inv * inv * c.sx + 2 * inv * u * c.cx + u * u * c.tx;
      c.gfx.y = inv * inv * c.sy + 2 * inv * u * c.cy + u * u * c.ty;
      c.gfx.scale.set(1 - u * 0.45);
      if (u >= 1) {
        this.fxLayer.removeChild(c.gfx);
        c.gfx.destroy();
        this.coins.splice(i, 1);
      }
    }
  }
}
