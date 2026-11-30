// 16 张原创高网感矢量 SVG 梗图贴纸（零外链死图、毫秒加载、高辨识度漫画风格）

const STICKER_THEMES = {
  verify_card: { bg: "#1e293b", border: "#38bdf8", accent: "#38bdf8", icon: "🃏", top: "我要验牌", sub: "画没有问题！" },
  anxious:     { bg: "#2e1018", border: "#fb7185", accent: "#fb7185", icon: "🔥", top: "急了急了", sub: "加价加价！" },
  acting:      { bg: "#29182e", border: "#c084fc", accent: "#c084fc", icon: "🎭", top: "演都不演了", sub: "奥斯卡欠你小金人" },
  nonsense:    { bg: "#1e1b2e", border: "#94a3b8", accent: "#cbd5e1", icon: "🫖", top: "听君一席话", sub: "如听一席话" },
  sweating:    { bg: "#10232e", border: "#22d3ee", accent: "#22d3ee", icon: "💦", top: "汗流浃背", sub: "钱包顶不住了" },
  real_or_fake:{ bg: "#2c1c28", border: "#f472b6", accent: "#f472b6", icon: "🤨", top: "尊嘟假嘟", sub: "这能值一万？" },
  who_is_this: { bg: "#1f2430", border: "#64748b", accent: "#94a3b8", icon: "❓", top: "查无此人", sub: "画的啥玩意儿" },
  just_this:   { bg: "#272115", border: "#f59e0b", accent: "#fbbf24", icon: "😑", top: "就这？", sub: "三根线也敢上拍" },
  classic:     { bg: "#241b35", border: "#a78bfa", accent: "#c4b5fd", icon: "🧐", top: "典中典", sub: "当代艺术装懂" },
  clown:       { bg: "#2e1515", border: "#f87171", accent: "#fca5a5", icon: "🤡", top: "小丑竟是我", sub: "溢价接盘侠" },
  broken:      { bg: "#162624", border: "#34d399", accent: "#6ee7b7", icon: "💔", top: "破防了", sub: "打工人含泪买单" },
  advantage:   { bg: "#2b2210", border: "#f5c542", accent: "#fde047", icon: "👑", top: "优势在我", sub: "钱包厚度碾压" },
  grass:       { bg: "#12261a", border: "#4ade80", accent: "#86efac", icon: "🌿", top: "大草生", sub: "抽象得笑不活" },
  gotcha:      { bg: "#2a1911", border: "#fb923c", accent: "#fdba74", icon: "📓", top: "小本本记下", sub: "下轮必抬死你" },
  taste_right: { bg: "#172536", border: "#60a5fa", accent: "#93c5fd", icon: "👌", top: "太对味了", sub: "懂王知音上线" },
  shut_up_money:{ bg: "#2f220c", border: "#facc15", accent: "#fde047", icon: "💸", top: "别废话拿钱", sub: "这画写着我名字" },
};

export function renderMemeStickerHTML(stickerId, compact = false) {
  const t = STICKER_THEMES[stickerId] || STICKER_THEMES.grass;
  const w = compact ? 112 : 148;
  const h = compact ? 54 : 74;
  return `
    <svg class="meme-svg ${compact ? "compact" : ""}" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="${t.top}">
      <defs>
        <linearGradient id="g-${stickerId}-${compact ? "c" : "f"}" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stop-color="${t.bg}"/>
          <stop offset="100%" stop-color="#0b0d14"/>
        </linearGradient>
      </defs>
      <rect x="1.5" y="1.5" width="${w - 3}" height="${h - 3}" rx="12" fill="url(#g-${stickerId}-${compact ? "c" : "f"})" stroke="${t.border}" stroke-width="2"/>
      <circle cx="${compact ? 22 : 28}" cy="${h / 2}" r="${compact ? 14 : 18}" fill="${t.accent}" fill-opacity="0.16"/>
      <text x="${compact ? 22 : 28}" y="${h / 2 + (compact ? 6 : 7)}" text-anchor="middle" font-size="${compact ? 18 : 23}">${t.icon}</text>
      <text x="${compact ? 42 : 54}" y="${compact ? 24 : 33}" fill="#ffffff" font-size="${compact ? 12 : 15}" font-weight="800" font-family="PingFang SC, Microsoft YaHei, sans-serif">${t.top}</text>
      <text x="${compact ? 42 : 54}" y="${compact ? 41 : 54}" fill="${t.accent}" font-size="${compact ? 9.5 : 11}" font-weight="600" font-family="PingFang SC, Microsoft YaHei, sans-serif">${t.sub}</text>
    </svg>
  `;
}

export const PICKABLE_STICKERS = [
  "anxious",
  "classic",
  "verify_card",
  "broken",
  "taste_right",
  "shut_up_money",
  "real_or_fake",
  "grass",
];
