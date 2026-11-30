"""局间画材与黑科技商店（累积现金经济：花现金买强力道具会直接拉远与下关目标现金的距离！）。"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class ShopItemSpec:
    item_id: str
    name: str
    icon: str
    category: str       # "tool" (永久解锁) | "consumable" (单次消耗)
    price: int
    desc: str
    stat_badges: tuple[str, ...] = ()


SHOP_CATALOG: list[ShopItemSpec] = [
    ShopItemSpec(
        item_id="acrylic_colors",
        name="丙烯六色颜料",
        icon="🎨",
        category="tool",
        price=600,
        desc="永久解锁红/橙/黄/绿/蓝/粉 6 色画笔！瞬间打开霜霜、王总、橘座的钱包",
        stat_badges=("🎨 +6色", "🎀 霜/王/橘+"),
    ),
    ShopItemSpec(
        item_id="spray_marker",
        name="喷枪与宽荧光笔",
        icon="🖌️",
        category="tool",
        price=850,
        desc="永久解锁雾化喷枪与宽荧光笔，轻松拉满覆盖率与氛围层次",
        stat_badges=("💨 喷枪", "🖍️ 荧光", "💧 覆盖++"),
    ),
    ShopItemSpec(
        item_id="gold_foil",
        name="24K 鎏金与玄紫墨",
        icon="✨",
        category="tool",
        price=1250,
        desc="永久解锁鎏金闪粉笔与神秘玄紫墨，王总与叶半仙见到直接疯狂举牌",
        stat_badges=("✨ 24K金", "🔮 玄紫", "💸 王/叶+"),
    ),
    ShopItemSpec(
        item_id="gold_frame",
        name="卢浮宫鎏金画框",
        icon="🖼️",
        category="consumable",
        price=450,
        desc="单幅消耗：画作自带奢华金框登场，全体评委兴趣 +13、基础估价 +30%",
        stat_badges=("🖼️ +13兴趣", "💰 ×1.30"),
    ),
    ShopItemSpec(
        item_id="champagne",
        name="微醺香槟招待",
        icon="🍷",
        category="consumable",
        price=400,
        desc="单幅消耗：开拍前灌醉评委，挑剔门槛 -14、互相抬杠冲动 +20",
        stat_badges=("🍷 -14门槛", "🔥 +20抬杠"),
    ),
    ShopItemSpec(
        item_id="ghost_painter",
        name="雇佣美院枪手",
        icon="🧑‍🎨",
        category="consumable",
        price=1400,
        desc="高风险偷懒外援：自动代画一幅高精彩绘神作（估价+65%），但有 22% 概率被毒舌评委现场验牌识破翻车！",
        stat_badges=("🧑‍🎨 代画", "💰 ×1.65", "⚠️ 22%翻车"),
    ),
]

SHOP_BY_ID: dict[str, ShopItemSpec] = {item.item_id: item for item in SHOP_CATALOG}


STAGE_CONFIGS: list[dict[str, object]] = [
    {"stage": 1, "name": "第1关 · 破旧地下画室", "cash_target": 1400, "strictness": 44, "budget_scale": 1.0},
    {"stage": 2, "name": "第2关 · 798 网红画廊", "cash_target": 5000, "strictness": 60, "budget_scale": 1.10},
    {"stage": 3, "name": "第3关 · 国际苏富比夜场", "cash_target": 15000, "strictness": 72, "budget_scale": 1.28},
    {"stage": 4, "name": "第4关 · 卢浮宫午夜特拍", "cash_target": 30000, "strictness": 75, "budget_scale": 1.65},
]


def get_stage_config(stage_num: int) -> dict[str, object]:
    if stage_num <= len(STAGE_CONFIGS):
        return STAGE_CONFIGS[stage_num - 1]
    extra = stage_num - len(STAGE_CONFIGS)
    return {
        "stage": stage_num,
        "name": f"第{stage_num}关 · 无尽艺术殿堂",
        "cash_target": int(30000 * (1.65 ** extra)),
        "strictness": min(82, 75 + extra * 2),
        "budget_scale": round(2.5 * (1.45 ** extra), 2),
    }


@dataclass(frozen=True)
class StageModifierSpec:
    """Balatro 盲注式场次词条定义。"""
    modifier_id: str
    name: str
    icon: str
    badge_color: str
    short_rule: str
    desc: str
    stat_badges: tuple[str, ...] = ()
    strictness_delta: int = 0
    budget_scale_mult: float = 1.0
    fomo_bonus: int = 0


STAGE_MODIFIERS: list[StageModifierSpec] = [
    StageModifierSpec(
        modifier_id="rich_gala",
        name="土豪狂欢夜",
        icon="💸",
        badge_color="#f5c542",
        short_rule="评委预算×1.40 · FOMO+18 · 估价×1.22",
        desc="全场评委资金暴涨 40% 且极度怕错过（FOMO+18），过线画作心理估价再 ×1.22！",
        stat_badges=("💸 预算×1.40", "🔥 FOMO+18", "💎 ×1.22"),
        strictness_delta=0,
        budget_scale_mult=1.40,
        fomo_bonus=18,
    ),
    StageModifierSpec(
        modifier_id="acid_critics",
        name="毒舌评审周",
        icon="🧐",
        badge_color="#fb7185",
        short_rule="挑剔门槛+5 · 过线估价×1.36",
        desc="高风险高回报：全场挑剔度 +5，但只要戳中评委胃口，出价上限直接 ×1.36！",
        stat_badges=("🧐 门槛+5", "💎 ×1.36"),
        strictness_delta=5,
        budget_scale_mult=1.12,
        fomo_bonus=6,
    ),
    StageModifierSpec(
        modifier_id="monochrome_edict",
        name="极简禁色令",
        icon="🖤",
        badge_color="#a78bfa",
        short_rule="≤2色兴趣+14/估价×1.28 · ≥3色反扣14",
        desc="本场崇尚克制美学：仅用 1~2 种颜色兴趣 +14 且估价 ×1.28；使用 ≥3 色触犯禁令反扣 14 兴趣！",
        stat_badges=("🖤 ≤2色 +14/×1.28", "🚫 ≥3色 -14"),
        strictness_delta=0,
        budget_scale_mult=1.10,
        fomo_bonus=4,
    ),
    StageModifierSpec(
        modifier_id="meme_carnival",
        name="流量整活夜",
        icon="🤡",
        badge_color="#38bdf8",
        short_rule="抽象/狂野签+15/×1.26 · 学院写实-10",
        desc="全网直播整活之夜：挂『整活抽象』或『狂野表现』兴趣 +15、估价 ×1.26；『学院写实』被嫌无聊 -10！",
        stat_badges=("🤡 抽象/狂野 +15/×1.26", "🚫 写实-10"),
        strictness_delta=0,
        budget_scale_mult=1.12,
        fomo_bonus=10,
    ),
    StageModifierSpec(
        modifier_id="craftsman_guild",
        name="学院派大考",
        icon="🏛️",
        badge_color="#34d399",
        short_rule="≥16笔工整画+16/×1.30 · ≤7笔敷衍-15",
        desc="老派大师坐镇督考：≥16 笔且构图不乱（凌乱≤0.65）兴趣 +16、估价 ×1.30；≤7 笔直接 -15！",
        stat_badges=("🏛️ ≥16笔 +16/×1.30", "🚫 ≤7笔 -15"),
        strictness_delta=2,
        budget_scale_mult=1.15,
        fomo_bonus=0,
    ),
    StageModifierSpec(
        modifier_id="luxury_vault",
        name="奢华鉴宝夜",
        icon="✨",
        badge_color="#fde047",
        short_rule="带画框/香槟/金箔+12/×1.28 · 裸画门槛+4",
        desc="名流包场专宠奢华包装：挂载画框、香槟或使用鎏金画笔兴趣 +12 且估价 ×1.28；无增益裸画门槛 +4！",
        stat_badges=("✨ 框/酒/金 +12/×1.28", "🚫 裸画门槛+4"),
        strictness_delta=0,
        budget_scale_mult=1.20,
        fomo_bonus=8,
    ),
]

MODIFIER_BY_ID: dict[str, StageModifierSpec] = {m.modifier_id: m for m in STAGE_MODIFIERS}


def roll_stage_modifier(
    rng: random.Random,
    stage_num: int,
    exclude_id: Optional[str] = None,
) -> Optional[StageModifierSpec]:
    """第 1 关保持常规热身（返回 None），第 2 关起随机抽取一条不与上关重复的场次词条。"""
    if stage_num < 2:
        return None
    pool = [m for m in STAGE_MODIFIERS if m.modifier_id != exclude_id] or STAGE_MODIFIERS
    return rng.choice(pool)
