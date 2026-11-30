// 灵魂画板 v2.0（支持画材解锁：2B铅笔起步 -> 丙烯六色 -> 喷枪/荧光笔 -> 24K鎏金闪粉笔 + 美院枪手大师代画！）

export const FULL_PALETTE = [
  { hex: "#171717", name: "黑", pack: "pencil" },
  { hex: "#64748b", name: "灰", pack: "pencil" },
  { hex: "#ef4444", name: "红", pack: "acrylic_colors" },
  { hex: "#f97316", name: "橙黄", pack: "acrylic_colors" },
  { hex: "#facc15", name: "黄", pack: "acrylic_colors" },
  { hex: "#10b981", name: "绿", pack: "acrylic_colors" },
  { hex: "#3b82f6", name: "蓝", pack: "acrylic_colors" },
  { hex: "#ec4899", name: "粉", pack: "acrylic_colors" },
  { hex: "#8b5cf6", name: "紫", pack: "gold_foil" },
  { hex: "#d4af37", name: "金", pack: "gold_foil", shimmer: true },
];

export class CanvasStudio {
  constructor(canvasEl, onTelemetryChange, onStrokeMove) {
    this.canvas = canvasEl;
    this.ctx = canvasEl.getContext("2d", { willReadFrequently: true });
    this.onTelemetryChange = onTelemetryChange || (() => {});
    this.onStrokeMove = onStrokeMove || (() => {});

    this.unlockedTools = ["pencil", "eraser"];
    this.color = FULL_PALETTE[0].hex;
    this.colorName = FULL_PALETTE[0].name;
    this.isShimmer = false;
    this.size = 5;
    this.tool = "pen"; // pen | marker | spray | eraser
    this.drawing = false;
    this.enabled = true;

    this.strokes = [];
    this.currentStroke = null;
    this.undoCount = 0;
    this.startTimestamp = null;
    this.usedGoldFoil = false;
    this.usedSpray = false;
    this.usedGhostPainter = false;

    this._bindEvents();
    this.clear(false);
  }

  setUnlockedTools(tools) {
    this.unlockedTools = Array.isArray(tools) ? tools : ["pencil", "eraser"];
    // Reset to black if current color/tool not unlocked
    const curSwatch = FULL_PALETTE.find((c) => c.hex === this.color);
    if (curSwatch && !this.unlockedTools.includes(curSwatch.pack)) {
      this.setColor(FULL_PALETTE[0].hex, FULL_PALETTE[0].name, false);
    }
    if ((this.tool === "marker" || this.tool === "spray") && !this.unlockedTools.includes("spray_marker")) {
      this.tool = "pen";
    }
  }

  setEnabled(flag) {
    this.enabled = Boolean(flag);
    this.canvas.style.cursor = this.enabled ? "crosshair" : "default";
  }

  setColor(hex, name, shimmer = false) {
    this.color = hex;
    this.colorName = name || "黑";
    this.isShimmer = Boolean(shimmer);
    if (this.tool === "eraser") this.tool = "pen";
  }

  setTool(tool) {
    this.tool = tool;
  }

  setSize(size) {
    this.size = Number(size) || 5;
  }

  clear(recordReset = false) {
    this.ctx.fillStyle = "#fffdf7";
    this.ctx.fillRect(0, 0, this.canvas.width, this.canvas.height);
    this.ctx.strokeStyle = "rgba(212, 163, 72, 0.28)";
    this.ctx.lineWidth = 2;
    this.ctx.strokeRect(5, 5, this.canvas.width - 10, this.canvas.height - 10);
    this.strokes = [];
    this.currentStroke = null;
    this.undoCount = recordReset ? this.undoCount + 1 : 0;
    this.startTimestamp = null;
    this.usedGoldFoil = false;
    this.usedSpray = false;
    this.usedGhostPainter = false;
    this._emitTelemetry();
  }

  _recomputeStrokeFlags() {
    const paintStrokes = this.strokes.filter((s) => s.tool !== "eraser");
    this.usedGoldFoil = paintStrokes.some((s) => Boolean(s.shimmer));
    this.usedSpray = paintStrokes.some((s) => s.tool === "spray" || s.tool === "marker");
    if (paintStrokes.length === 0) {
      this.usedGhostPainter = false;
      this.startTimestamp = null;
    }
  }

  undo() {
    if (!this.strokes.length) return;
    this.strokes.pop();
    this.undoCount += 1;
    this._recomputeStrokeFlags();
    this._redrawAll();
    this._emitTelemetry();
  }

  _pointFromEvent(e) {
    const rect = this.canvas.getBoundingClientRect();
    return {
      x: ((e.clientX - rect.left) * this.canvas.width) / rect.width,
      y: ((e.clientY - rect.top) * this.canvas.height) / rect.height,
    };
  }

  _bindEvents() {
    this.canvas.addEventListener("pointerdown", (e) => {
      if (!this.enabled) return;
      e.preventDefault();
      this.canvas.setPointerCapture(e.pointerId);
      if (!this.startTimestamp) this.startTimestamp = performance.now();
      this.drawing = true;
      const pt = this._pointFromEvent(e);
      if (this.tool !== "eraser" && this.isShimmer) this.usedGoldFoil = true;
      if (this.tool === "spray" || this.tool === "marker") this.usedSpray = true;
      this.currentStroke = {
        tool: this.tool,
        color: this.tool === "eraser" ? "#fffdf7" : this.color,
        colorName: this.tool === "eraser" ? null : this.colorName,
        shimmer: this.tool !== "eraser" && this.isShimmer,
        size: this.tool === "marker" ? this.size * 2.8 : this.tool === "eraser" ? this.size * 3.4 : this.size,
        alpha: this.tool === "marker" ? 0.38 : 1.0,
        points: [pt],
      };
      this._drawSegment(this.currentStroke, pt, pt);
      this.onStrokeMove(this.tool);
    });

    this.canvas.addEventListener("pointermove", (e) => {
      if (!this.drawing || !this.currentStroke) return;
      e.preventDefault();
      const pt = this._pointFromEvent(e);
      const prev = this.currentStroke.points[this.currentStroke.points.length - 1];
      if (Math.hypot(pt.x - prev.x, pt.y - prev.y) < 1.8) return;
      this.currentStroke.points.push(pt);
      this._drawSegment(this.currentStroke, prev, pt);
      this.onStrokeMove(this.tool);
    });

    const end = () => {
      if (!this.drawing || !this.currentStroke) return;
      this.drawing = false;
      this.strokes.push(this.currentStroke);
      this.currentStroke = null;
      this._emitTelemetry();
    };
    this.canvas.addEventListener("pointerup", end);
    this.canvas.addEventListener("pointercancel", end);
  }

  _drawSegment(stroke, p1, p2) {
    this.ctx.save();
    if (stroke.tool === "spray") {
      this.ctx.fillStyle = stroke.color;
      const r = stroke.size * 2.6;
      for (let i = 0; i < 16; i++) {
        const ang = Math.random() * Math.PI * 2;
        const dist = Math.random() * r;
        this.ctx.globalAlpha = 0.25 + Math.random() * 0.45;
        this.ctx.fillRect(p2.x + Math.cos(ang) * dist, p2.y + Math.sin(ang) * dist, 2.2, 2.2);
      }
      this.ctx.restore();
      return;
    }

    this.ctx.globalAlpha = stroke.alpha;
    this.ctx.strokeStyle = stroke.color;
    this.ctx.lineWidth = stroke.size;
    this.ctx.lineCap = "round";
    this.ctx.lineJoin = "round";
    this.ctx.beginPath();
    this.ctx.moveTo(p1.x, p1.y);
    this.ctx.lineTo(p2.x, p2.y);
    this.ctx.stroke();

    // 24K Gold Foil sparkle specks!
    if (stroke.shimmer) {
      this.ctx.fillStyle = "#fef08a";
      for (let i = 0; i < 3; i++) {
        this.ctx.fillRect(p2.x + (Math.random() - 0.5) * 14, p2.y + (Math.random() - 0.5) * 14, 2.5, 2.5);
      }
    }
    this.ctx.restore();
  }

  _redrawAll() {
    this.ctx.fillStyle = "#fffdf7";
    this.ctx.fillRect(0, 0, this.canvas.width, this.canvas.height);
    this.ctx.strokeStyle = "rgba(212, 163, 72, 0.28)";
    this.ctx.lineWidth = 2;
    this.ctx.strokeRect(5, 5, this.canvas.width - 10, this.canvas.height - 10);
    for (const s of this.strokes) {
      if (s.points.length === 1) {
        this._drawSegment(s, s.points[0], s.points[0]);
      } else {
        for (let i = 1; i < s.points.length; i++) {
          this._drawSegment(s, s.points[i - 1], s.points[i]);
        }
      }
    }
  }

  // 按命题关键词动态差异化的程序化灵魂速写（严格只用当前已解锁画材，遵循禁色令！）
  drawSoulPreset(lotIndex = 1, promptMeta = null) {
    if (!this.enabled) return;
    this.clear(false);
    this.startTimestamp = performance.now() - 6200;

    const meta = promptMeta || {};
    const text = `${meta.title || ""} ${(meta.keywords || []).join(" ")}`.toLowerCase();
    const isMonoEdict = meta.stageModifierId === "monochrome_edict";
    const hasColor = !isMonoEdict && this.unlockedTools.includes("acrylic_colors");
    const hasGold = !isMonoEdict && this.unlockedTools.includes("gold_foil");

    const cMain = "#171717";
    const cAcc1 = hasColor ? "#ef4444" : "#64748b";
    const cAcc1Name = hasColor ? "红" : "灰";
    const cAcc2 = hasGold ? "#d4af37" : hasColor ? "#f97316" : "#171717";
    const cAcc2Name = hasGold ? "金" : hasColor ? "橙黄" : "黑";
    const cAcc3 = hasGold ? "#8b5cf6" : hasColor ? "#3b82f6" : "#64748b";
    const cAcc3Name = hasGold ? "紫" : hasColor ? "蓝" : "灰";
    const cAcc4 = hasColor ? "#ec4899" : "#64748b";
    const cAcc4Name = hasColor ? "粉" : "灰";

    if (hasGold) this.usedGoldFoil = true;

    const jitter = () => (Math.random() - 0.5) * 6;
    const addPoly = (pts, color, colorName, size = 5, shimmer = false) => {
      const jittered = pts.map((p) => ({ x: p.x + jitter() * 0.45, y: p.y + jitter() * 0.45 }));
      this.strokes.push({ tool: "pen", color, colorName, shimmer, size, alpha: 1, points: jittered });
    };
    const addCircle = (cx0, cy0, rx, ry, color, colorName, size = 5, shimmer = false) => {
      const pts = [];
      for (let i = 0; i <= 24; i++) {
        const a = (i / 24) * Math.PI * 2;
        pts.push({ x: cx0 + Math.cos(a) * rx, y: cy0 + Math.sin(a) * ry });
      }
      addPoly(pts, color, colorName, size, shimmer);
    };

    const W = this.canvas.width;
    const H = this.canvas.height;
    const cx = W * 0.5;
    const cy = H * 0.5;

    const has = (...words) => words.some((w) => text.includes(w));

    if (has("猫", "cat", "爪", "橘")) {
      // 戴墨镜/傲娇猫猫 + 小爪子 + 闪电光环
      addCircle(cx, cy + 4, 58, 50, cAcc2, cAcc2Name, 5, hasGold);
      addPoly([{ x: cx - 44, y: cy - 30 }, { x: cx - 56, y: cy - 84 }, { x: cx - 12, y: cy - 42 }], cMain, "黑", 5);
      addPoly([{ x: cx + 12, y: cy - 42 }, { x: cx + 56, y: cy - 82 }, { x: cx + 44, y: cy - 30 }], cMain, "黑", 5);
      addPoly([{ x: cx - 36, y: cy - 10 }, { x: cx - 6, y: cy - 10 }, { x: cx - 10, y: cy + 8 }, { x: cx - 34, y: cy + 8 }, { x: cx - 36, y: cy - 10 }], cMain, "黑", 5);
      addPoly([{ x: cx + 6, y: cy - 10 }, { x: cx + 36, y: cy - 10 }, { x: cx + 34, y: cy + 8 }, { x: cx + 10, y: cy + 8 }, { x: cx + 6, y: cy - 10 }], cMain, "黑", 5);
      addPoly([{ x: cx - 6, y: cy - 6 }, { x: cx + 6, y: cy - 6 }], cMain, "黑", 4);
      addPoly([{ x: cx - 16, y: cy + 20 }, { x: cx, y: cy + 12 }, { x: cx + 16, y: cy + 20 }], cAcc4, cAcc4Name, 5);
      addPoly([{ x: cx - 72, y: cy + 2 }, { x: cx - 42, y: cy + 8 }], cMain, "黑", 3);
      addPoly([{ x: cx + 42, y: cy + 8 }, { x: cx + 72, y: cy + 2 }], cMain, "黑", 3);
      addPoly([{ x: cx + 74, y: cy - 52 }, { x: cx + 98, y: cy - 28 }, { x: cx + 80, y: cy - 18 }, { x: cx + 106, y: cy + 8 }], cAcc2, cAcc2Name, 5, hasGold);
    } else if (has("奶茶", "咖啡", "水杯", "可乐", "杯")) {
      // 倾斜/冒热气的大杯 + 吸管 + 珍珠或冰块
      addPoly([{ x: cx - 44, y: cy - 46 }, { x: cx + 44, y: cy - 46 }, { x: cx + 34, y: cy + 68 }, { x: cx - 34, y: cy + 68 }, { x: cx - 44, y: cy - 46 }], cMain, "黑", 5);
      addPoly([{ x: cx - 50, y: cy - 46 }, { x: cx + 50, y: cy - 46 }], cAcc3, cAcc3Name, 6);
      addPoly([{ x: cx + 8, y: cy - 46 }, { x: cx + 24, y: cy - 102 }, { x: cx + 44, y: cy - 106 }], cAcc1, cAcc1Name, 6);
      for (let i = -2; i <= 2; i++) {
        addCircle(cx + i * 13, cy + 46 + (i % 2) * 8, 6, 6, cMain, "黑", 4);
      }
      addPoly([{ x: cx - 22, y: cy - 66 }, { x: cx - 14, y: cy - 82 }, { x: cx - 24, y: cy - 96 }], cAcc2, cAcc2Name, 4, hasGold);
      addPoly([{ x: cx - 80, y: cy + 72 }, { x: cx + 82, y: cy + 72 }], cAcc3, cAcc3Name, 5);
    } else if (has("路由", "电脑", "服务器", "代码", "ai", "机器", "信号")) {
      // 冒烟电脑/路由器 + 闪电 + 红色报错叉
      addPoly([{ x: cx - 82, y: cy - 50 }, { x: cx + 82, y: cy - 52 }, { x: cx + 78, y: cy + 38 }, { x: cx - 78, y: cy + 40 }, { x: cx - 82, y: cy - 50 }], cMain, "黑", 5);
      addPoly([{ x: cx - 98, y: cy + 48 }, { x: cx + 98, y: cy + 48 }, { x: cx + 114, y: cy + 82 }, { x: cx - 112, y: cy + 82 }, { x: cx - 98, y: cy + 48 }], cAcc3, cAcc3Name, 5);
      addPoly([{ x: cx - 42, y: cy - 52 }, { x: cx - 58, y: cy - 98 }], cMain, "黑", 5);
      addPoly([{ x: cx + 42, y: cy - 52 }, { x: cx + 58, y: cy - 98 }], cMain, "黑", 5);
      addPoly([{ x: cx - 26, y: cy - 22 }, { x: cx + 26, y: cy + 16 }], cAcc1, cAcc1Name, 6);
      addPoly([{ x: cx + 26, y: cy - 22 }, { x: cx - 26, y: cy + 16 }], cAcc1, cAcc1Name, 6);
      addPoly([{ x: cx + 104, y: cy - 64 }, { x: cx + 128, y: cy - 34 }, { x: cx + 110, y: cy - 26 }, { x: cx + 138, y: cy + 6 }], cAcc2, cAcc2Name, 5, hasGold);
    } else if (has("时钟", "黑洞", "周末", "闹钟", "时间")) {
      // 融化的达利时钟 + 旋涡黑洞
      addCircle(cx - 24, cy, 56, 66, cMain, "黑", 5);
      addPoly([{ x: cx - 24, y: cy }, { x: cx - 24, y: cy - 36 }], cAcc1, cAcc1Name, 5);
      addPoly([{ x: cx - 24, y: cy }, { x: cx + 16, y: cy + 12 }], cAcc3, cAcc3Name, 5);
      const spiral = [];
      for (let i = 0; i <= 36; i++) {
        const a = (i / 36) * Math.PI * 5;
        const r = 6 + i * 1.4;
        spiral.push({ x: cx + 92 + Math.cos(a) * r, y: cy - 8 + Math.sin(a) * r });
      }
      addPoly(spiral, cAcc3, cAcc3Name, 4);
      addPoly([{ x: cx - 64, y: cy - 72 }, { x: cx - 42, y: cy - 92 }], cAcc2, cAcc2Name, 5, hasGold);
      addPoly([{ x: cx + 14, y: cy - 72 }, { x: cx - 8, y: cy - 92 }], cAcc2, cAcc2Name, 5, hasGold);
    } else if (has("钱", "钱包", "财富", "美元", "自由", "王冠")) {
      // 皇冠 + 飞扬钞票 + 自由起飞小人
      addPoly([{ x: cx - 64, y: cy - 42 }, { x: cx - 42, y: cy - 92 }, { x: cx, y: cy - 58 }, { x: cx + 42, y: cy - 92 }, { x: cx + 64, y: cy - 42 }, { x: cx - 64, y: cy - 42 }], cAcc2, cAcc2Name, 6, hasGold);
      addCircle(cx, cy + 4, 34, 34, cMain, "黑", 5);
      addPoly([{ x: cx - 12, y: cy - 4 }, { x: cx - 4, y: cy - 4 }], cMain, "黑", 5);
      addPoly([{ x: cx + 4, y: cy - 4 }, { x: cx + 12, y: cy - 4 }], cMain, "黑", 5);
      addPoly([{ x: cx - 14, y: cy + 14 }, { x: cx, y: cy + 24 }, { x: cx + 14, y: cy + 14 }], cAcc1, cAcc1Name, 5);
      addPoly([{ x: cx - 115, y: cy - 20 }, { x: cx - 65, y: cy - 28 }, { x: cx - 60, y: cy + 6 }, { x: cx - 110, y: cy + 14 }, { x: cx - 115, y: cy - 20 }], cAcc3, cAcc3Name, 4);
      addPoly([{ x: cx + 65, y: cy + 12 }, { x: cx + 118, y: cy + 2 }, { x: cx + 122, y: cy + 36 }, { x: cx + 68, y: cy + 46 }, { x: cx + 65, y: cy + 12 }], cAcc1, cAcc1Name, 4);
      addPoly([{ x: cx, y: cy + 38 }, { x: cx, y: cy + 104 }], cMain, "黑", 5);
      addPoly([{ x: cx - 42, y: cy + 60 }, { x: cx + 42, y: cy + 60 }], cMain, "黑", 5);
    } else if (has("鸡腿", "炸鸡", "天平")) {
      // 炸鸡腿 vs 天平
      addPoly([{ x: cx - 95, y: cy + 34 }, { x: cx + 95, y: cy + 12 }], cMain, "黑", 5);
      addPoly([{ x: cx, y: cy + 23 }, { x: cx, y: cy + 88 }, { x: cx - 38, y: cy + 88 }, { x: cx + 38, y: cy + 88 }], cMain, "黑", 5);
      addCircle(cx - 72, cy - 18, 34, 24, cAcc2, cAcc2Name, 6, hasGold);
      addPoly([{ x: cx - 40, y: cy - 16 }, { x: cx - 14, y: cy - 12 }], cMain, "黑", 6);
      addPoly([{ x: cx + 54, y: cy - 42 }, { x: cx + 96, y: cy - 42 }, { x: cx + 92, y: cy + 6 }, { x: cx + 58, y: cy + 6 }, { x: cx + 54, y: cy - 42 }], cAcc1, cAcc1Name, 5);
    } else if (has("蒙娜丽莎", "灵魂", "周一", "打工", "老板", "人像")) {
      // 黑眼圈灵魂人物肖像 + 歪曲框/抓狂闪电
      addCircle(cx, cy - 2, 50, 58, cMain, "黑", 5);
      addPoly([{ x: cx - 54, y: cy - 26 }, { x: cx - 36, y: cy - 74 }, { x: cx + 36, y: cy - 74 }, { x: cx + 54, y: cy - 26 }], cMain, "黑", 5);
      addCircle(cx - 20, cy - 10, 12, 9, cAcc3, cAcc3Name, 4);
      addCircle(cx + 20, cy - 10, 12, 9, cAcc3, cAcc3Name, 4);
      addPoly([{ x: cx - 22, y: cy + 24 }, { x: cx - 6, y: cy + 18 }, { x: cx + 8, y: cy + 28 }, { x: cx + 22, y: cy + 20 }], cAcc1, cAcc1Name, 5);
      addPoly([{ x: cx - 38, y: cy + 56 }, { x: cx - 48, y: cy + 106 }], cMain, "黑", 5);
      addPoly([{ x: cx + 38, y: cy + 56 }, { x: cx + 48, y: cy + 106 }], cMain, "黑", 5);
      addPoly([{ x: cx + 76, y: cy - 62 }, { x: cx + 98, y: cy - 40 }, { x: cx + 84, y: cy - 30 }, { x: cx + 106, y: cy - 6 }], cAcc2, cAcc2Name, 5, hasGold);
    } else {
      // 通用后现代爆笑抽象组合（随 lotIndex 轮换，绝不单调）
      const v = ((Number(lotIndex) || 1) - 1) % 2;
      addCircle(cx, cy - 8, 52, 52, cMain, "黑", 5);
      if (v === 0) {
        addPoly([{ x: cx - 24, y: cy - 20 }, { x: cx - 8, y: cy - 8 }], cAcc1, cAcc1Name, 5);
        addPoly([{ x: cx + 8, y: cy - 8 }, { x: cx + 24, y: cy - 20 }], cAcc1, cAcc1Name, 5);
        addPoly([{ x: cx - 68, y: cy + 62 }, { x: cx + 68, y: cy + 62 }], cAcc3, cAcc3Name, 5);
      } else {
        addPoly([{ x: cx - 86, y: cy - 64 }, { x: cx + 86, y: cy - 64 }, { x: cx + 82, y: cy + 68 }, { x: cx - 82, y: cy + 68 }, { x: cx - 86, y: cy - 64 }], cAcc2, cAcc2Name, 5, hasGold);
      }
      addPoly([{ x: cx - 20, y: cy + 18 }, { x: cx, y: cy + 8 }, { x: cx + 20, y: cy + 20 }], cAcc4, cAcc4Name, 5);
      addPoly([{ x: cx + 72, y: cy - 56 }, { x: cx + 98, y: cy - 28 }, { x: cx + 78, y: cy - 18 }, { x: cx + 106, y: cy + 10 }], cAcc2, cAcc2Name, 5, hasGold);
    }

    this._redrawAll();
    this._emitTelemetry();
  }

  // 🧑‍🎨 美院枪手代画（道具消耗：自动画出繁复绚丽的博物馆级构图大师作；禁色令下自动切换黑金双色水墨大师作！）
  drawGhostPainterMasterpiece(stageModifierId = null) {
    if (!this.enabled) return;
    this.clear(false);
    this.startTimestamp = performance.now() - 18500;
    this.usedGhostPainter = true;
    this.usedGoldFoil = true;
    this.usedSpray = true;

    const isMonoEdict = stageModifierId === "monochrome_edict";
    const W = this.canvas.width;
    const H = this.canvas.height;
    const cx = W * 0.5;
    const cy = H * 0.5;

    const add = (pts, color, colorName, size = 5, tool = "pen", alpha = 1, shimmer = false) => {
      this.strokes.push({ tool, color, colorName, size, alpha, shimmer, points: pts });
    };

    // Rich starry-night meets cyber-museum swirls (18 structured strokes, symmetric + golden aura!)
    for (let ring = 0; ring < 4; ring++) {
      const pts = [];
      const rad = 38 + ring * 34;
      for (let i = 0; i <= 32; i++) {
        const a = (i / 32) * Math.PI * 2;
        pts.push({ x: cx + Math.cos(a) * rad * 1.35, y: cy + Math.sin(a) * rad * 0.82 });
      }
      const cols = isMonoEdict
        ? (ring % 2 === 0 ? ["#171717", "黑"] : ["#d4af37", "金"])
        : [
            ["#3b82f6", "蓝"],
            ["#8b5cf6", "紫"],
            ["#ec4899", "粉"],
            ["#d4af37", "金"],
          ][ring];
      add(pts, cols[0], cols[1], 10, "marker", 0.45, isMonoEdict ? ring % 2 === 1 : ring === 3);
    }
    // Radiant golden sun & geometric sacred frame
    add([{ x: 60, y: 36 }, { x: W - 60, y: 36 }, { x: W - 60, y: H - 36 }, { x: 60, y: H - 36 }, { x: 60, y: 36 }], "#d4af37", "金", 5, "pen", 1, true);
    for (let k = 0; k < 8; k++) {
      const a = (k / 8) * Math.PI * 2;
      const rayColor = isMonoEdict
        ? (k % 2 === 0 ? "#171717" : "#d4af37")
        : (k % 2 === 0 ? "#ef4444" : "#facc15");
      const rayName = isMonoEdict
        ? (k % 2 === 0 ? "黑" : "金")
        : (k % 2 === 0 ? "红" : "金");
      add([
        { x: cx + Math.cos(a) * 44, y: cy + Math.sin(a) * 44 },
        { x: cx + Math.cos(a) * 116, y: cy + Math.sin(a) * 90 },
      ], rayColor, rayName, 4, "pen", 0.9, k % 2 === 1);
    }
    // Expressive crowned cat/soul centerpiece
    const circle = [];
    for (let i = 0; i <= 28; i++) {
      const a = (i / 28) * Math.PI * 2;
      circle.push({ x: cx + Math.cos(a) * 46, y: cy + Math.sin(a) * 46 });
    }
    add(circle, "#171717", "黑", 5);
    add([{ x: cx - 34, y: cy - 30 }, { x: cx - 42, y: cy - 74 }, { x: cx - 8, y: cy - 42 }], "#171717", "黑", 5);
    add([{ x: cx + 8, y: cy - 42 }, { x: cx + 42, y: cy - 74 }, { x: cx + 34, y: cy - 30 }], "#171717", "黑", 5);
    add([{ x: cx - 20, y: cy - 6 }, { x: cx - 12, y: cy - 6 }], isMonoEdict ? "#d4af37" : "#facc15", "金", 8, "pen", 1, true);
    add([{ x: cx + 12, y: cy - 6 }, { x: cx + 20, y: cy - 6 }], isMonoEdict ? "#d4af37" : "#facc15", "金", 8, "pen", 1, true);
    add([{ x: cx - 18, y: cy + 16 }, { x: cx, y: cy + 28 }, { x: cx + 18, y: cy + 16 }], isMonoEdict ? "#d4af37" : "#ef4444", isMonoEdict ? "金" : "红", 5, "pen", 1, isMonoEdict);

    this._redrawAll();
    this._emitTelemetry();
  }

  getTelemetry() {
    const paintStrokes = this.strokes.filter((s) => s.tool !== "eraser");
    const strokeCount = paintStrokes.length;
    const img = this.ctx.getImageData(0, 0, this.canvas.width, this.canvas.height).data;
    const W = this.canvas.width;
    const H = this.canvas.height;
    let totalSampled = 0;
    let inkSampled = 0;
    let sumX = 0;
    let sumY = 0;
    let leftInk = 0;
    let rightInk = 0;

    for (let y = 8; y < H - 8; y += 4) {
      for (let x = 8; x < W - 8; x += 4) {
        totalSampled += 1;
        const idx = (y * W + x) * 4;
        if (img[idx] < 238 || img[idx + 1] < 235 || img[idx + 2] < 228) {
          inkSampled += 1;
          sumX += x;
          sumY += y;
          if (x < W / 2) leftInk += 1;
          else rightInk += 1;
        }
      }
    }

    const inkPct = totalSampled ? Number(((inkSampled / totalSampled) * 100).toFixed(2)) : 0;
    const colorCounts = {};
    let turns = 0;
    let segs = 0;
    for (const s of paintStrokes) {
      if (s.colorName) colorCounts[s.colorName] = (colorCounts[s.colorName] || 0) + s.points.length;
      for (let i = 2; i < s.points.length; i++) {
        const ax = s.points[i - 1].x - s.points[i - 2].x;
        const ay = s.points[i - 1].y - s.points[i - 2].y;
        const bx = s.points[i].x - s.points[i - 1].x;
        const by = s.points[i].y - s.points[i - 1].y;
        const mag = Math.hypot(ax, ay) * Math.hypot(bx, by);
        if (mag > 0.01) {
          if (Math.acos(Math.max(-1, Math.min(1, (ax * bx + ay * by) / mag))) > 0.55) turns += 1;
          segs += 1;
        }
      }
    }

    const dominantColors = Object.entries(colorCounts)
      .sort((a, b) => b[1] - a[1])
      .map(([n]) => n)
      .slice(0, 10);

    const chaosRaw = segs ? turns / segs : strokeCount > 0 ? 0.35 : 0;
    const chaosIndex = Number(Math.min(1, Math.max(0.08, chaosRaw * 1.85)).toFixed(2));
    const symmetryScore = inkSampled > 0 ? Number((1 - Math.abs(leftInk - rightInk) / inkSampled).toFixed(2)) : 0.5;

    let quadrant = "居中构图";
    if (inkSampled > 0) {
      const mx = sumX / inkSampled / W;
      const my = sumY / inkSampled / H;
      if (mx < 0.38) quadrant = "偏左侧构图";
      else if (mx > 0.62) quadrant = "偏右侧构图";
      else if (my < 0.38) quadrant = "偏上方构图";
      else if (my > 0.62) quadrant = "偏下方构图";
      else quadrant = inkPct > 10 ? "居中饱满构图" : "居中留白构图";
    }

    const drawSeconds = this.startTimestamp ? Number(((performance.now() - this.startTimestamp) / 1000).toFixed(1)) : 0;

    return {
      stroke_count: strokeCount,
      ink_coverage_pct: inkPct,
      draw_seconds: drawSeconds,
      undo_count: this.undoCount,
      color_count: Math.max(Object.keys(colorCounts).length, strokeCount > 0 ? 1 : 0),
      dominant_colors: dominantColors,
      chaos_index: chaosIndex,
      symmetry_score: symmetryScore,
      composition_quadrant: quadrant,
      is_blank: strokeCount === 0 || inkPct < 0.12,
      used_gold_foil: this.usedGoldFoil,
      used_spray: this.usedSpray,
      used_ghost_painter: this.usedGhostPainter,
    };
  }

  exportJpegDataUrl() {
    return this.canvas.toDataURL("image/jpeg", 0.84);
  }

  _emitTelemetry() {
    this.onTelemetryChange(this.getTelemetry());
  }
}
