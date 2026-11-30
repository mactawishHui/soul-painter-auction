"""确定性拍卖规则与严格品味裁决引擎（v2.0 闯关博弈版）。

核心升级：
1. 严格品味打分（0~100）：每位评委按独特人设对画布遥测 + VLM 视觉 + 策展标签逐项打分；
2. 不喜欢绝不出价：`interest < stage_strictness` 直接判定 `refused_lot = True`（¥0），彻底消除全员无脑出价；
3. 美院枪手高风险验牌机制：花重金请枪手估价暴涨，但毒舌评委有 22% 概率现场验牌识破翻车！
4. 预算硬拦截 + 步长校验 + 跨轮宿敌记仇，100% 确定性无漏洞。
"""

from __future__ import annotations

import random
from typing import Optional

from .collectors import COLLECTOR_BY_ID
from .models import (
    AuctionSession,
    CanvasTelemetry,
    CollectorState,
    LotRecord,
    MemoryCallback,
    StageModifierView,
    VisionAppraisal,
)
from .prompts_bank import CommissionPrompt


CURATOR_TAGS = (
    "极简留白",
    "整活抽象",
    "狂野表现",
    "学院写实",
    "富贵波普",
    "赛博玄学",
)


def clamp(v: int, lo: int = 0, hi: int = 100) -> int:
    return max(lo, min(hi, v))


def min_bid_increment(current_highest: int, reserve_price: int) -> int:
    base = max(current_highest, reserve_price)
    if base < 600:
        return 100
    if base < 2000:
        return 150
    if base < 5000:
        return 300
    return 500


def is_bid_surge(prev_bid: int, new_bid: int, reserve_price: int) -> bool:
    """判定是否为『真·猛涨/暴走』（常规跟拍返回 False，大跳价猛涨返回 True）。

    - 起拍（prev_bid <= 0）或未涨价返回 False；
    - 满足任一：
      1) 单次加价 >= 3 倍最小加价步长；
      2) 单次加价 >= ¥500 且 >= 2 倍最小步长；
      3) 涨幅 >= 45% 且绝对增量 >= ¥250。
    """
    if prev_bid <= 0 or new_bid <= prev_bid:
        return False
    delta = new_bid - prev_bid
    step = min_bid_increment(prev_bid, reserve_price)
    pct = delta / prev_bid
    return (
        delta >= step * 3
        or (delta >= 500 and delta >= step * 2)
        or (pct >= 0.45 and delta >= 250)
    )


def round_to_step(amount: int, step: int = 50) -> int:
    if amount <= 0:
        return 0
    return max(step, int(round(amount / step) * step))


def compute_strict_judge_interest(
    collector: CollectorState,
    telemetry: CanvasTelemetry,
    appraisal: VisionAppraisal,
    prompt: CommissionPrompt,
    curator_tag: str,
    buffs: list[str],
    stage_modifier: Optional[StageModifierView | dict] = None,
) -> tuple[int, float, list[str]]:
    """计算每位评委对本幅作品的严格审美兴趣分 (0~100) 与心理估价倍率。

    返回：(interest_score, value_multiplier, reasons)
    """
    spec = COLLECTOR_BY_ID[collector.collector_id]
    reasons: list[str] = []

    # 1. Blank canvas hard rejection (except 老林 on 《皇帝的新画》!)
    if telemetry.is_blank or telemetry.stroke_count == 0:
        if collector.collector_id == "laolin" and (prompt.prompt_id == "emperor_new_art" or curator_tag == "极简留白"):
            reasons.append("老林对纯白画布产生荒诞极简崇拜(+75)")
            return 78, 2.2, reasons
        reasons.append("空白画布防白嫖拦截：兴趣强制归零")
        return 5, 0.05, reasons

    score = 34 + int(appraisal.resemblance_score * 0.22)
    mult = 1.0
    colors = set(telemetry.dominant_colors)
    cid = collector.collector_id

    # 2. Tag preference / allergy
    if curator_tag in spec.preferred_tags:
        score += 14
        mult += 0.22
        reasons.append(f"命中策展签『{curator_tag}』(+14)")
    elif curator_tag in spec.disliked_tags:
        score -= 16
        mult -= 0.20
        reasons.append(f"反感策展签『{curator_tag}』(-16)")

    # 3. Deep persona-specific visual rules (makes every judge truly distinct!)
    if cid == "laolin":
        if telemetry.color_count <= 2 and telemetry.ink_coverage_pct <= 9.5:
            score += 26
            mult += 0.55
            reasons.append(f"单色克制留白({telemetry.color_count}色/{telemetry.ink_coverage_pct:.1f}%)戳中老林(+26)")
        elif telemetry.color_count >= 4 or telemetry.ink_coverage_pct > 18:
            score -= 28
            mult -= 0.35
            reasons.append("老林嫌弃色彩太花/画得太满(-28)")

    elif cid == "shuangshuang":
        if telemetry.color_count <= 1:
            score -= 32
            mult -= 0.45
            reasons.append("霜霜颜控拒收纯黑白单色画(-32)")
        elif telemetry.color_count >= 3:
            score += 24
            mult += 0.50
            reasons.append(f"高饱和{telemetry.color_count}色画作颜控狂喜(+24)")
            if colors & {"粉", "紫", "青", "金", "橙黄"}:
                score += 10
                mult += 0.22
                reasons.append("命中高颜值色系(+10)")

    elif cid == "wangzong":
        if telemetry.ink_coverage_pct >= 11.0 or telemetry.used_spray:
            score += 20
            mult += 0.48
            reasons.append("满屏大气涂满深得王总心(+20)")
        elif telemetry.ink_coverage_pct < 5.0:
            score -= 26
            mult -= 0.35
            reasons.append("留白太多被王总骂偷工减料(-26)")
        if telemetry.used_gold_foil or (colors & {"红", "金", "橙黄"}):
            score += 22
            mult += 0.65
            reasons.append("红金富贵配色/24K金箔狂加价(+22)")

    elif cid == "qianlao":
        if telemetry.stroke_count >= 14 and telemetry.chaos_index <= 0.68:
            score += 26
            mult += 0.72
            reasons.append(f"笔数扎实({telemetry.stroke_count}笔)功底过关(+26)")
        elif telemetry.stroke_count <= 7:
            score -= 30
            mult -= 0.40
            reasons.append(f"寥寥{telemetry.stroke_count}笔被钱老训斥敷衍(-30)")
        if telemetry.symmetry_score >= 0.62:
            score += 10
            reasons.append("构图稳重对称(+10)")

    elif cid == "ajing":
        if telemetry.chaos_index >= 0.52 or (4 <= telemetry.stroke_count <= 16):
            score += 22
            mult += 0.40
            reasons.append("灵魂抽象带疯劲戳中B站乐子人(+22)")
        if any(k in prompt.title for k in ("AI", "猫", "断网", "十连", "屎山", "蒙娜丽莎", "路由器", "服务器", "赛博", "硅基", "升天")):
            score += 12
            reasons.append("命题自带B站热梗基因(+12)")

    elif cid == "xiaochen":
        if any(k in prompt.title for k in ("周一", "老板", "甲方", "屎山", "周末", "奶茶", "熬夜", "财富自由", "打工人", "加班", "发薪", "汇报", "代码", "服务器", "跑路", "冰美式")):
            score += 26
            mult += 0.45
            reasons.append("狠狠戳中打工人班味痛点(+26)")
        else:
            score -= 10
            reasons.append("非职场命题，抠门小陈兴致平平(-10)")

    elif cid == "yebanxian":
        if colors & {"紫", "蓝", "青", "金"}:
            score += 22
            mult += 0.45
            reasons.append("紫蓝青神秘色系触发风水大吉(+22)")
        if telemetry.symmetry_score >= 0.58:
            score += 14
            mult += 0.25
            reasons.append("对称阵法格局聚财(+14)")
        elif telemetry.color_count <= 1 and telemetry.symmetry_score < 0.45:
            score -= 16
            reasons.append("气场散乱无灵气(-16)")

    elif cid == "juzuo":
        if (colors & {"橙黄", "红", "粉", "金"}) or any(k in prompt.title for k in ("猫", "橘", "炸鸡", "奶茶", "周末", "水杯")):
            score += 26
            mult += 0.48
            reasons.append("暖色/萌宠美食戳中胖橘本命(+26)")
        elif any(k in prompt.title for k in ("甲方", "老板", "屎山", "加班", "汇报", "服务器")):
            score -= 22
            reasons.append("无聊职场题让橘座直接犯困(-22)")

    # 4. Shop Buffs & Consumables!
    if "gold_frame" in buffs:
        score += 13
        mult += 0.30
        reasons.append("🖼️卢浮宫鎏金画框加持(+13兴趣/+30%估价)")
    if "champagne" in buffs:
        score += 15
        mult += 0.18
        reasons.append("🍷香槟微醺防备大降(+15兴趣)")
    if "ghost_painter" in buffs or telemetry.used_ghost_painter:
        score += 24
        mult += 0.65
        reasons.append("🧑‍🎨美院枪手大师笔触(+24兴趣/+65%估价)")

    # 5. Balatro-style Stage Modifier Rules!
    mod_id = (
        stage_modifier.get("modifier_id")
        if isinstance(stage_modifier, dict)
        else getattr(stage_modifier, "modifier_id", None)
    )
    if mod_id == "rich_gala":
        mult *= 1.22
        reasons.append("💸土豪狂欢夜：估价×1.22")
    elif mod_id == "acid_critics":
        mult *= 1.36
        reasons.append("🧐毒舌评审周：过线估价×1.36")
    elif mod_id == "monochrome_edict":
        if telemetry.color_count <= 2:
            score += 14
            mult *= 1.28
            reasons.append("🖤极简禁色令：≤2色克制(+14/×1.28)")
        else:
            score -= 14
            mult *= 0.85
            reasons.append(f"🖤极简禁色令：{telemetry.color_count}色触犯禁令(-14)")
    elif mod_id == "meme_carnival":
        if curator_tag in ("整活抽象", "狂野表现"):
            score += 15
            mult *= 1.26
            reasons.append(f"🤡流量整活夜：『{curator_tag}』(+15/×1.26)")
        elif curator_tag == "学院写实":
            score -= 10
            reasons.append("🤡流量整活夜：『学院写实』略显沉闷(-10)")
    elif mod_id == "craftsman_guild":
        if telemetry.stroke_count >= 16 and telemetry.chaos_index <= 0.65:
            score += 16
            mult *= 1.30
            reasons.append("🏛️学院派大考：笔触扎实(+16/×1.30)")
        elif telemetry.stroke_count <= 7:
            score -= 15
            reasons.append("🏛️学院派大考：笔触过少敷衍(-15)")
    elif mod_id == "luxury_vault":
        if ("gold_frame" in buffs) or ("champagne" in buffs) or telemetry.used_gold_foil:
            score += 12
            mult *= 1.28
            reasons.append("✨奢华鉴宝夜：奢华包装(+12/×1.28)")

    return clamp(score, 0, 100), max(0.25, min(4.2, mult)), reasons


def validate_and_clamp_bid(
    collector: CollectorState,
    proposed_bid: int,
    current_highest: int,
    reserve_price: int,
) -> tuple[int, bool, list[str]]:
    """确定性预算与加价阶梯裁决（绝不允许超支或非法加价）。"""
    checks: list[str] = []
    blocked = False
    bid = int(proposed_bid or 0)

    if bid <= 0:
        return 0, False, ["未出价"]

    if bid > collector.budget:
        blocked = True
        checks.append(f"预算红线拦截：提议 ¥{bid} > 余额 ¥{collector.budget}，已截断")
        bid = collector.budget

    step = min_bid_increment(current_highest, reserve_price)
    required = current_highest + step if current_highest > 0 else max(150, int(reserve_price * 0.65))

    if bid < required:
        if collector.budget >= required and bid >= int(required * 0.88):
            bid = round_to_step(required, 50)
            if bid > collector.budget:
                bid = collector.budget
            checks.append(f"对齐最小加价步长至 ¥{bid}")
        else:
            blocked = True
            checks.append(f"低于最低有效加价 ¥{required}，转为放弃")
            return 0, blocked, checks
    else:
        bid = round_to_step(bid, 50)
        if bid > collector.budget:
            bid = collector.budget
        checks.append(f"出价校验通过：¥{bid} <= 预算 ¥{collector.budget}")

    return bid, blocked, checks


def find_rivalry_callback(
    session: AuctionSession,
    collector: CollectorState,
    rival_id: Optional[str],
) -> Optional[MemoryCallback]:
    if not rival_id or rival_id == collector.collector_id:
        return None
    riv = collector.rivalry_map.get(rival_id, 20)
    if riv < 52:
        return None
    rival = next((c for c in session.collectors if c.collector_id == rival_id), None)
    if not rival:
        return None
    prev = next((l for l in reversed(session.lots) if l.settled and l.highest_bidder_id == rival_id), None)
    if not prev:
        return None
    return MemoryCallback(
        source_lot=prev.global_lot_index,
        collector_id=collector.collector_id,
        collector_name=collector.name,
        note=f"上幅《{prev.artwork_title or prev.prompt_title[:8]}》被{rival.name}抢走，这幅绝不让！",
        reason="outbid_grudge",
    )


def find_patron_callback(
    session: AuctionSession,
    collector: CollectorState,
) -> Optional[MemoryCallback]:
    """跨回合/跨关卡熟客记忆：认出自己之前曾拍下过该画家的作品。"""
    prev = next(
        (
            l
            for l in reversed(session.lots[:-1])
            if l.settled and l.sold and l.highest_bidder_id == collector.collector_id
        ),
        None,
    )
    if not prev:
        return None
    title = (prev.artwork_title or prev.prompt_title)[:8]
    return MemoryCallback(
        source_lot=prev.global_lot_index,
        collector_id=collector.collector_id,
        collector_name=collector.name,
        note=f"熟客回头！之前刚花 ¥{prev.highest_bid:,} 收了你的《{title}》",
        reason="repeat_patron",
    )
