"""脑嘴分离 & 反 AI 腔质检器（深度移植自 dsh_pet/templates/mouth.mjs & mouth-examples.json）。"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass
from typing import Any, Optional


CLICHE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("客服表态", re.compile(r"好的[，,。！!]?我记|我记下|记着了[，,]?放心|感谢.*分享|非常理解")),
    ("工整转折", re.compile(r"虽然.{1,35}但是|不是.{1,25}而是|归.{1,8}[，,]?但|尽管.{1,30}然而")),
    ("总分冒号", re.compile(r"[^\s]{2,12}[：:]\s*[^/\n]{4,}")),
    ("影评文艺腔", re.compile(r"最戳我|最戳你|写一封情书|真是感慨|感慨万千|一绝|张力拉满|灵魂深处|视觉盛宴|令人惊叹|堪称一绝")),
    ("论文连接词", re.compile(r"值得注意的是|总而言之|综上所述|显而易见|不可否认的是|从本质上讲|总体而言")),
    ("采访式反问", re.compile(r"你觉得呢[？?]?$|你怎么看[？?]?$")),
    ("过度标点", re.compile(r"[~～]{2,}|[!！]{2,}|[。]{2,}")),
]

# 提炼自 dsh_pet/templates/mouth-examples.json：供实时 LLM 学习的熟人群聊口语节奏
MOUTH_EXAMPLES_FEWSHOT = (
    "口语改写参考（只学松弛接茬与吐槽节奏，严禁照抄内容）：\n"
    "- 草稿：虽然略显潦草，但情感充沛 → 输出：这几笔歪得要命，不过莫名还挺戳人的\n"
    "- 草稿：我记下了，这画很有视觉张力 → 输出：行吧行吧，冲这股疯劲我加一手\n"
    "- 草稿：前一位藏家的评价十分精准 → 输出：老林你少装了，刚嫌素现在又偷偷瞄两眼"
)


@dataclass
class MouthAuditResult:
    brain_draft: str
    mouth_output: str
    cliches_found: list[str]
    living_human_score: int
    was_washed: bool


def detect_cliches(text: str) -> list[str]:
    return [label for label, pat in CLICHE_PATTERNS if pat.search(text)]


def compute_living_human_score(text: str, cliches: list[str] | None = None) -> int:
    found = cliches if cliches is not None else detect_cliches(text)
    score = 96 - len(found) * 16
    stripped = text.strip()
    if stripped.endswith("。"):
        score -= 5
    if len(stripped) > 80:
        score -= min(18, (len(stripped) - 80) // 4)
    if re.search(r"首先|其次|最后", stripped):
        score -= 14
    if any(w in stripped for w in ("笑死", "讲真", "行吧", "等下", "不是", "啥", "贼", "玩意", "有一说一", "离谱", "好家伙")):
        score += 5
    return max(20, min(99, score))


def wash_to_living_human(draft: str) -> MouthAuditResult:
    raw = str(draft or "").strip()
    cliches_before = detect_cliches(raw)

    out = raw
    replacements = [
        (r"^(?:好的[，,。！!]?\s*)?(?:值得注意的是|总而言之|综上所述|不可否认的是|总体而言)[，,：:\s]*", ""),
        (r"感谢大家的分享[，,。！!]*", ""),
        (r"虽然([^，,。]{1,28})[，,]\s*但是", r"\1倒是真的，不过"),
        (r"不是([^，,。]{1,22})[，,]\s*而是", r"压根不是\1，其实就是"),
        (r"([^\s\d:/]{2,10})[：:]\s*", r"\1，"),
        (r"[~～]+", ""),
        (r"[！!]{2,}", "！"),
        (r"你觉得呢[？?]?$", ""),
        (r"你怎么看[？?]?$", ""),
    ]
    for pat, repl in replacements:
        out = re.sub(pat, repl, out)

    out = re.sub(r"\s{2,}", " ", out.strip().rstrip("。")).strip() or raw.rstrip("。")
    cliches_after = detect_cliches(out)
    score_after = compute_living_human_score(out, cliches_after)
    return MouthAuditResult(
        brain_draft=raw,
        mouth_output=out,
        cliches_found=cliches_before,
        living_human_score=score_after,
        was_washed=(out != raw),
    )


def short_title(artwork_title: str, max_len: int = 7) -> str:
    clean = str(artwork_title or "").strip().strip("《》")
    if not clean:
        return "这幅画"
    if len(clean) > max_len:
        clean = clean[:max_len] + "…"
    return f"《{clean}》"


def format_visual_detail(telemetry: Any, appraisal: Any = None) -> str:
    """提取真实画布视觉特征短语（4~9字），让每句台词都踩在真实笔触/配色上。"""
    if not telemetry:
        return "这股抽象劲"
    if getattr(telemetry, "is_blank", False) or getattr(telemetry, "stroke_count", 0) == 0:
        return "纯白空气画布"
    colors = list(getattr(telemetry, "dominant_colors", []) or [])
    strokes = int(getattr(telemetry, "stroke_count", 0))
    cov = float(getattr(telemetry, "ink_coverage_pct", 0.0))
    chaos = float(getattr(telemetry, "chaos_index", 0.3))
    if getattr(telemetry, "used_gold_foil", False):
        return "24K金闪粉"
    if strokes <= 4:
        return f"就这{strokes}笔火柴线"
    if len(colors) <= 1 and cov < 8.5:
        return "单色大留白"
    if any(c in ("红", "金", "橙黄") for c in colors) and cov >= 10:
        return "红金满屏撞色"
    if any(c in ("紫", "蓝", "青") for c in colors):
        return "紫蓝神秘色块"
    if len(colors) >= 4:
        return f"{len(colors)}色大乱炖"
    if chaos >= 0.62:
        return "狂野歪扭线条"
    if appraisal and getattr(appraisal, "roast_hooks", None):
        hook = str(appraisal.roast_hooks[0] or "").strip()
        if 3 <= len(hook) <= 10:
            return hook
    return f"{strokes}笔写生"


def _fit_banter_line(cands: list[str], picked: str, max_len: int = 38) -> str:
    """保证气泡台词紧凑且绝不截断 ¥ 金额数字。"""
    if len(picked) <= max_len:
        return picked
    short_cands = [c for c in cands if len(c) <= max_len]
    if short_cands:
        return short_cands[0]
    # Keep trailing ¥amount intact when shortening
    m = re.search(r"¥[\d,]+[^\d]*$", picked)
    if m and m.start() > 4:
        tail = picked[m.start():]
        head_budget = max(6, max_len - len(tail) - 1)
        head = picked[:head_budget].rstrip("，,！! ")
        return f"{head}…{tail}"[:max_len]
    return picked[:max_len]


def compose_living_banter(
    *,
    mode: str,  # "bid" | "raise" | "reject" | "banter"
    collector_id: str,
    artwork_title: str,
    visual_detail: str,
    bid_val: int = 0,
    rival_name: str = "",
    rival_bid: int = 0,
    prev_speaker_id: str = "",
    prev_speaker_name: str = "",
    prev_beat_type: str = "",
    sucker_note: str = "",
    rng: Optional[random.Random] = None,
) -> Optional[str]:
    """生成带画名/真实画面细节/前后文接茬/冤大头记忆的活人化短句（绝不截断报价）。"""
    chooser = rng or random
    title = short_title(artwork_title, 4)
    cands: list[str] = []

    if mode == "reject":
        if prev_speaker_id and prev_speaker_name and prev_beat_type in ("bid", "rivalry") and chooser.random() < 0.55:
            cands.extend([
                f"{prev_speaker_name}真敢拍？{title}才{visual_detail}啊",
                f"等下，{prev_speaker_name}你管{visual_detail}叫艺术？我不买",
            ])
        if collector_id == "laolin":
            cands.extend([f"{title}这{visual_detail}太吵眼睛，不要", f"少来这套，{visual_detail}毫无留白可言"])
        elif collector_id == "shuangshuang":
            cands.extend([f"{title}只有{visual_detail}太素了，颜控撤了", f"连点糖果色都不给？本小姐拒拍"])
        elif collector_id == "wangzong":
            cands.extend([f"{title}留那么多白当王总冤大头？0元", f"就{visual_detail}？颜料钱都省了我不收"])
        elif collector_id == "qianlao":
            cands.extend([f"{title}只见{visual_detail}不见章法，拿回去重练", f"几笔糊弄老夫？{visual_detail}零分"])
        elif collector_id == "juzuo":
            cands.extend([f"{title}看着就犯困喵，{visual_detail}没兴趣", f"打哈欠，{visual_detail}不如小鱼干香"])
        elif collector_id == "xiaochen":
            cands.extend([f"讲真{title}这{visual_detail}跟打工人无关，溜了", f"月底吃土，{visual_detail}真掏不出钱"])
        else:
            cands.extend([f"笑死{title}这{visual_detail}太规矩了没乐子", f"讲真{visual_detail}不够疯，今天钱包焊死"])

    elif mode == "banter" and rival_name:
        if sucker_note and chooser.random() < 0.45:
            cands.append(f"{sucker_note}，{rival_name}又冲¥{rival_bid:,}")
        if collector_id == "ajing":
            cands.extend([f"笑死{rival_name}花¥{rival_bid:,}买{visual_detail}？", f"不是，{rival_name}真要¥{rival_bid:,}收{title}？"])
        elif collector_id == "laolin":
            cands.extend([f"{rival_name}管{visual_detail}叫收藏？典中典", f"花¥{rival_bid:,}买{title}，审美堪忧"])
        elif collector_id == "juzuo":
            cands.extend([f"{rival_name}花¥{rival_bid:,}买{title}够买几箱罐头喵", f"人类为了{visual_detail}抢成这样好笑喵"])
        elif collector_id == "shuangshuang":
            cands.extend([f"尊嘟假嘟，{rival_name}为{visual_detail}出¥{rival_bid:,}？", f"{rival_name}急了急了，{title}才出¥{rival_bid:,}"])
        elif collector_id == "wangzong":
            cands.extend([f"{rival_name}才出¥{rival_bid:,}？{title}打发叫花子呢", f"就¥{rival_bid:,}也好意思买{visual_detail}？"])
        else:
            cands.extend([f"有一说一{rival_name}出¥{rival_bid:,}拿下{title}挺狠", f"围观{rival_name}接盘{visual_detail}，心跳停了"])

    elif mode == "bid":
        if prev_speaker_id and prev_speaker_name and prev_beat_type == "reject" and chooser.random() < 0.65:
            cands.extend([
                f"{prev_speaker_name}不识货拉倒，{title}我出¥{bid_val:,}",
                f"楼上懂个啥，{visual_detail}配{title}出¥{bid_val:,}",
            ])
        cands.extend([
            f"{title}这{visual_detail}太对胃了，¥{bid_val:,}拿号",
            f"讲真冲{title}这股{visual_detail}，¥{bid_val:,}我先出",
        ])

    elif mode == "raise" and rival_name:
        if sucker_note and chooser.random() < 0.42:
            cands.append(f"{sucker_note}！{title}加到¥{bid_val:,}")
        cands.extend([
            f"{rival_name}别抢{title}！{visual_detail}我出¥{bid_val:,}",
            f"行吧{rival_name}你狠，冲{visual_detail}加到¥{bid_val:,}",
        ])

    if not cands:
        return None
    picked = chooser.choice(cands)
    return _fit_banter_line(cands, picked, max_len=38)
