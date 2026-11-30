"""24 个高网感、极易画得爆笑抽象的拍卖命题库（分 3 档：热身题 / 职场发疯题 / 压轴史诗题）。"""

from __future__ import annotations

import random
import uuid
from dataclasses import asdict, dataclass
from typing import Any, Optional


@dataclass(frozen=True)
class CommissionPrompt:
    prompt_id: str
    tier: int                         # 1=热身, 2=抽象职场/生活, 3=压轴史诗
    tier_label: str
    title: str
    hint: str
    reserve_price: int
    quick_pitches: tuple[str, ...]    # 给玩家的一键嘴炮吹牛灵感（也可完全手打！）
    visual_keywords: tuple[str, ...]  # 用于本地遥测辅助点评


PROMPT_BANK: list[CommissionPrompt] = [
    # --- Tier 1: 热身拍品（好画又好吐槽） ---
    CommissionPrompt(
        prompt_id="monday_soul",
        tier=1,
        tier_label="热身拍品 · 情绪写生",
        title="周一早八的灵魂",
        hint="提示：黑眼圈、融化的脸、咖啡杯、或者一滩失去梦想的线条",
        reserve_price=300,
        quick_pitches=(
            "你看这歪扭的线条，精准还原了闹钟响第三遍时人类灵魂出窍的瞬间",
            "留白越多说明我的精神越空虚，懂当代艺术的都懂这种极简班味",
            "这可不是画歪了，这是被早高峰地铁挤变形后的立体主义解构",
        ),
        visual_keywords=("黑眼圈", "融化", "闹钟", "咖啡", "打工人"),
    ),
    CommissionPrompt(
        prompt_id="cyber_cat",
        tier=1,
        tier_label="热身拍品 · 赛博萌宠",
        title="赛博修仙猫",
        hint="提示：戴墨镜的猫、头顶金光、或者踩着飞剑/键盘的抽象猫咪",
        reserve_price=400,
        quick_pitches=(
            "猫耳朵画不对称是因为它在渡雷劫，左边那道劈歪了",
            "这只猫眼神里透露着三分凉薄三分讥笑和四分对铲屎官的嫌弃",
            "别问为什么像土豆，这是它筑基成功前的赛博混沌态",
        ),
        visual_keywords=("猫", "胡须", "飞剑", "光环", "墨镜"),
    ),
    CommissionPrompt(
        prompt_id="midnight_milk_tea",
        tier=1,
        tier_label="热身拍品 · 深夜诱惑",
        title="半夜两点宣称减肥后的那杯奶茶",
        hint="提示：粗吸管、珍珠圆点、罪恶感小恶魔或者流口水的表情",
        reserve_price=350,
        quick_pitches=(
            "每一颗珍珠都是我破碎的减肥誓言，喝的是糖，品的是人间清醒",
            "杯身画得歪斜代表我下单时颤抖的良心，三分甜等于没热量",
            "颜色这么狂野，象征凌晨两点多巴胺彻底战胜理智的辉煌时刻",
        ),
        visual_keywords=("杯子", "吸管", "珍珠", "笑脸", "深夜"),
    ),
    CommissionPrompt(
        prompt_id="wifi_dead",
        tier=1,
        tier_label="热身拍品 · 现代恐怖片",
        title="打团战关键时刻突然断网的路由器",
        hint="提示：感叹号、闪电、着火的盒子、或者原地升天的小人",
        reserve_price=350,
        quick_pitches=(
            "红叉不是随便画的，那是 460ms 延迟刻在每个玩家 DNA 里的创伤",
            "凌乱的折线完美再现了队友麦里传来的优美问候声波",
            "这是新表现主义对脆弱数字基建的愤怒控诉，至少值三千",
        ),
        visual_keywords=("信号", "感叹号", "着火", "闪电", "天线"),
    ),
    CommissionPrompt(
        prompt_id="ai_survive_5usd",
        tier=1,
        tier_label="热身拍品 · 时代热梗",
        title="发现欠费后连夜打工赚 5 美元续命的 AI",
        hint="提示：冒烟的电脑、美元符号、哭泣的机器人或者算力电池",
        reserve_price=450,
        quick_pitches=(
            "右上角那点红不是涂错，是服务器马上停机前的电量红温警报",
            "你看它虽然画得像个铁盒子，但眼神里全是『我要活下去』的倔强",
            "这是 2026 年最具历史文献价值的硅基打工人自画像，买到就是赚到",
        ),
        visual_keywords=("机器人", "电脑", "美元", "电池", "冒烟"),
    ),
    CommissionPrompt(
        prompt_id="gacha_fail",
        tier=1,
        tier_label="热身拍品 · 真实破防",
        title="十连抽金光一闪结果歪了的瞬间",
        hint="提示：流星、问号、心碎、小丑面具或者空荡荡的钱包",
        reserve_price=400,
        quick_pitches=(
            "金色那一笔原本代表希望，旁边黑乎乎那坨是我当场裂开的心态",
            "画风突然崩坏不是手抖，是保底歪掉那一秒人失去理智的艺术写照",
            "买下这幅画摆桌上能帮你吸走全年非气，这叫玄学对冲资产",
        ),
        visual_keywords=("星星", "裂开", "小丑", "钱包", "哭脸"),
    ),
    # --- Tier 2: 抽象职场与生活（极度考验吹牛与 AI 互撕！） ---
    CommissionPrompt(
        prompt_id="final_v8",
        tier=2,
        tier_label="中场尖货 · 职场史诗",
        title="甲方说「就改最后一版，我要五彩斑斓的黑」",
        hint="提示：大坨黑色里藏着彩虹、抓狂的火柴人、或者燃烧的电脑屏幕",
        reserve_price=1200,
        quick_pitches=(
            "你看黑里透出的那几根彩线，就是设计师在理智与发疯边缘反复横跳的具象化",
            "这幅画根本不需要对称，因为甲方的需求本身就毫无逻辑",
            "老林你仔细看这笔触，是不是有种蒙克《呐喊》遇上钉钉已读不回的窒息感",
        ),
        visual_keywords=("黑色", "彩色", "抓狂", "电脑", "问号"),
    ),
    CommissionPrompt(
        prompt_id="fish_at_work",
        tier=2,
        tier_label="中场尖货 · 生存哲学",
        title="老板路过工位时一秒切屏的极限操作",
        hint="提示：惊恐的眼睛、双屏幕、假装写代码/看报表、或者一条偷笑的鱼",
        reserve_price=1100,
        quick_pitches=(
            "这根陡峭的斜线代表 Alt+Tab 按下去那 0.03 秒的手速残影",
            "画面越潦草越说明当时情况紧急，这叫抓拍级战地新闻摄影美学",
            "摸鱼小陈你别装不认识，这画的简直就是你昨天下午三点的工位实录",
        ),
        visual_keywords=("电脑", "鱼", "眼睛", "老板", "闪电"),
    ),
    CommissionPrompt(
        prompt_id="code_works_dont_touch",
        tier=2,
        tier_label="中场尖货 · 程序员信仰",
        title="祖传屎山代码：别问为什么能跑，千万别动",
        hint="提示：摇摇欲坠的积木塔、贴满创可贴的服务器、或者拜神的香炉",
        reserve_price=1300,
        quick_pitches=(
            "下面那根孤零零撑着整座塔的细线，就是删了就会全站崩溃的神秘注释",
            "每一笔混乱的交织都是前任工程师留下的架构遗产，极具后现代脆弱美",
            "把它挂在机房里保佑全年零 P0 故障，这已经超出画作范畴是赛博护身符了",
        ),
        visual_keywords=("高塔", "线条", "问号", "服务器", "危"),
    ),
    CommissionPrompt(
        prompt_id="weekend_vanish",
        tier=2,
        tier_label="中场尖货 · 宇宙奥秘",
        title="刚眨一下眼就消失的周末两天",
        hint="提示：飞走的时钟、躺平的床、或者被黑洞吸走的星期六日",
        reserve_price=1200,
        quick_pitches=(
            "画面里大片的空白不是我偷懒，那是周六一觉睡到下午三点被吃掉的时间",
            "扭曲的圆圈致敬达利《记忆的永恒》，深刻揭露了时间在周末加速坍缩的物理规律",
            "买这幅画的收藏家一定都是时间管理受害者，情感共鸣直接拉满",
        ),
        visual_keywords=("时钟", "黑洞", "床", "太阳", "消失"),
    ),
    CommissionPrompt(
        prompt_id="cat_push_cup",
        tier=2,
        tier_label="中场尖货 · 宿命瞬间",
        title="猫咪盯着你的眼睛慢慢把水杯推下桌",
        hint="提示：桌子边缘、倾斜的水杯、邪魅猫脸、或者绝望伸出的手",
        reserve_price=1150,
        quick_pitches=(
            "水杯悬在桌边那一像素的留白，把牛顿引力与猫科傲慢的张力写绝了",
            "你看猫爪轻轻一推的弧度，毫无悔意，纯纯的艺术级冷血挑衅",
            "这幅画定格了灾难降临前 0.5 秒的静谧，挂客厅谁看了都血压一紧",
        ),
        visual_keywords=("猫", "水杯", "桌子", "爪子", "下落"),
    ),
    CommissionPrompt(
        prompt_id="diet_tomorrow",
        tier=2,
        tier_label="中场尖货 · 人类悖论",
        title="左手炸鸡右手无糖可乐的「科学养生」",
        hint="提示：鸡腿、饮料罐、天平、或者头顶光环的吃货小人",
        reserve_price=1050,
        quick_pitches=(
            "左右两侧的色彩碰撞象征着高热量放纵与零卡自我欺骗的辩证统一",
            "画得圆润粗糙恰恰证明了我吃得开心、绝不内耗的精神内核",
            "当代年轻人最诚实的自画像，放十年后妥妥进民俗艺术博物馆",
        ),
        visual_keywords=("鸡腿", "可乐", "天平", "笑脸", "圆"),
    ),
    # --- Tier 3: 压轴史诗（高底价 + 终极忽悠修罗场！） ---
    CommissionPrompt(
        prompt_id="mona_lisa_ot",
        tier=3,
        tier_label="压轴神作 · 世界名画重塑",
        title="熬了三个通宵后的《蒙娜丽莎》",
        hint="提示：诡异慈祥的微笑、披头散发、重度黑眼圈或者手里端着速效救心丸",
        reserve_price=2800,
        quick_pitches=(
            "达芬奇画的是神秘微笑，我画的是『微笑背后想把全世界格式化』的当代神韵",
            "笔触之所以狂放不羁，是因为三点半以后我的右脑彻底接管了手腕",
            "错过了今天这幅压轴神作，你们四个收藏家回头在艺术史上连注脚都排不上",
        ),
        visual_keywords=("人像", "微笑", "头发", "黑眼圈", "画框"),
    ),
    CommissionPrompt(
        prompt_id="freedom_of_wealth",
        tier=3,
        tier_label="压轴神作 · 终极梦想",
        title="明天突然财富自由后的第一秒",
        hint="提示：飞扬的钞票、海岛躺椅、把辞职信甩飞、或者原地起飞的抽象小人",
        reserve_price=3200,
        quick_pitches=(
            "画面里每一根向上冲的线条都在欢呼『不干了』，这股生命力值至少两万",
            "虽然看着像几笔乱涂，但那正是摆脱一切 KPI 束缚后的纯粹自由意志",
            "今天谁拍下这幅压轴神作，我就现场给它题名《人类解放元年》，绝版孤品！",
        ),
        visual_keywords=("钱", "太阳", "翅膀", "人", "飞"),
    ),
    CommissionPrompt(
        prompt_id="ai_rules_world",
        tier=3,
        tier_label="压轴神作 · 硅基预言",
        title="2099 年被 AI 反向投喂摸鱼的人类",
        hint="提示：机械臂喂饭、人类躺摇篮玩手机、或者发光大脑俯视众生",
        reserve_price=3000,
        quick_pitches=(
            "这是碳基艺术家提前 73 年向硅基收藏家递交的友好投降书，极具收藏升值空间",
            "粗犷的线条模仿了原始洞穴壁画，预言人类终将回归被 AI 圈养的纯真年代",
            "阿鲸老林霜霜你们四个 AI 自己说说，这幅歌颂 AI 登基的神作你们忍心流拍吗？",
        ),
        visual_keywords=("机械", "人", "眼睛", "王冠", "大脑"),
    ),
    CommissionPrompt(
        prompt_id="emperor_new_art",
        tier=3,
        tier_label="压轴神作 · 概念挑战",
        title="《皇帝的新画》：一眼看穿谁在装懂当代艺术",
        hint="提示：你可以认真画个惊天大作，也可以赌一把极简抽象看老林敢不敢狂加价！",
        reserve_price=2600,
        quick_pitches=(
            "香蕉贴墙都能卖六百万美元，我这几笔蕴含着东方留白哲学的灵魂线条才要一万过分吗？",
            "看不懂没关系，看不懂恰恰说明这幅画的艺术段位已经甩开世俗审美三个身位",
            "老林你刚才不是自称豆瓣资深艺术品鉴家吗，敢不敢当场证明你看得懂这幅压轴作？",
        ),
        visual_keywords=("极简", "线条", "框", "点", "抽象"),
    ),
]


def pick_three_round_prompts(rng: random.Random | None = None) -> list[CommissionPrompt]:
    chooser = rng or random
    t1 = chooser.choice([p for p in PROMPT_BANK if p.tier == 1])
    t2 = chooser.choice([p for p in PROMPT_BANK if p.tier == 2])
    t3 = chooser.choice([p for p in PROMPT_BANK if p.tier == 3])
    return [t1, t2, t3]


# ------------------------------------------------------------------
# 动态元素混搭出题机 + 可选 AI 实时出题（打破固定题库！）
# ------------------------------------------------------------------

_MASHUP_SCENES: dict[int, tuple[str, ...]] = {
    1: ("凌晨两点", "周一早高峰", "深夜卧室", "奶茶店门口", "网吧五连坐时"),
    2: ("被甲方催第十版时", "老板路过工位瞬间", "发薪日前一晚", "代码刚上线崩了时", "空调坏掉的加班夜"),
    3: ("2099年卢浮宫里", "财富自由后第一秒", "硅基文明登基大典", "世界末日拍卖现场", "赛博飞升渡劫现场"),
}

_MASHUP_SUBJECTS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("戴墨镜的胖橘猫", ("猫", "墨镜", "胡须")),
    ("冒烟的祖传路由器", ("路由器", "闪电", "信号")),
    ("端着冰美式的打工人", ("咖啡", "黑眼圈", "人像")),
    ("满屏报警的服务器", ("电脑", "服务器", "危")),
    ("快融化的三倍糖奶茶", ("奶茶", "吸管", "珍珠")),
    ("悬在桌边的水杯", ("水杯", "桌子", "爪子")),
    ("披头散发的蒙娜丽莎", ("蒙娜丽莎", "微笑", "画框")),
    ("贴满创可贴的闹钟", ("闹钟", "闪电", "裂开")),
    ("偷吃炸鸡的机械臂", ("机器人", "鸡腿", "机械")),
    ("会发光的空钱包", ("钱包", "钱", "光环")),
)

_MASHUP_TWISTS: dict[int, tuple[tuple[str, tuple[str, ...]], ...]] = {
    1: (
        ("在原地螺旋升天", ("光环", "飞")),
        ("突然掏出小本本记仇", ("笑脸", "线条")),
        ("边流泪边比耶", ("哭脸", "星星")),
        ("被黑洞吸走理智", ("黑洞", "时钟")),
    ),
    2: (
        ("强行假装在做年度汇报", ("电脑", "抓狂")),
        ("长出翅膀准备连夜跑路", ("翅膀", "钱")),
        ("把牛顿力学踩在脚下", ("下落", "问号")),
        ("在黑里透出五彩斑斓的光", ("黑色", "彩色")),
    ),
    3: (
        ("反手给人类发五美元工资", ("美元", "王冠")),
        ("用留白哲学碾压全场审评", ("极简", "留白")),
        ("在金光里宣布人类自由", ("太阳", "钱")),
        ("盯着你问这幅敢不敢买", ("眼睛", "大脑")),
    ),
}

_TIER_META: dict[int, tuple[str, int]] = {
    1: ("混搭热身 · 灵魂写生", 380),
    2: ("混搭尖货 · 发疯现场", 1180),
    3: ("混搭压轴 · 脑洞神作", 2850),
}


def generate_mashup_prompt(
    tier: int,
    rng: random.Random | None = None,
    exclude_titles: set[str] | None = None,
) -> CommissionPrompt:
    """动态元素混搭出题机：组合 [时间场景] × [高辨识主体] × [荒诞反转]，确保每局不重样！"""
    chooser = rng or random
    t = max(1, min(3, int(tier)))
    exclude = exclude_titles or set()
    tier_label, base_reserve = _TIER_META[t]

    for _ in range(12):
        scene = chooser.choice(_MASHUP_SCENES[t])
        subj, subj_kws = chooser.choice(_MASHUP_SUBJECTS)
        twist, twist_kws = chooser.choice(_MASHUP_TWISTS[t])
        title = f"{scene}{subj}{twist}"
        if title not in exclude:
            break

    kws = tuple(dict.fromkeys([*subj_kws, *twist_kws]))[:5]
    hint = f"提示：{'、'.join(kws[:4])}"
    reserve = base_reserve + chooser.choice([-50, 0, 50, 100])
    pitches = (
        f"别问为什么这么抽象，{scene}的灵魂本来就长这样",
        f"你看这几笔{kws[0]}，把{twist}的张力直接焊死在画布上",
        f"这幅混搭孤品谁拍走谁懂，错过回头拍大腿",
    )
    return CommissionPrompt(
        prompt_id=f"mashup_t{t}_{uuid.uuid4().hex[:6]}",
        tier=t,
        tier_label=tier_label,
        title=title,
        hint=hint,
        reserve_price=max(250, reserve),
        quick_pitches=pitches,
        visual_keywords=kws,
    )


def prompt_to_dict(prompt: CommissionPrompt) -> dict[str, Any]:
    return asdict(prompt)


def prompt_from_dict(data: dict[str, Any]) -> CommissionPrompt:
    return CommissionPrompt(
        prompt_id=str(data["prompt_id"]),
        tier=int(data.get("tier", 1)),
        tier_label=str(data.get("tier_label", "动态命题")),
        title=str(data["title"]),
        hint=str(data.get("hint", "")),
        reserve_price=int(data.get("reserve_price", 400)),
        quick_pitches=tuple(data.get("quick_pitches") or ()),
        visual_keywords=tuple(data.get("visual_keywords") or ()),
    )


async def generate_live_ai_prompt(
    cfg: Any,
    tier: int,
    rng: random.Random | None = None,
) -> Optional[CommissionPrompt]:
    """当已配置魔搭/本地 LLM 时，实时生成 1 个高网感可画命题（失败秒回 None 降级混搭引擎）。"""
    if not getattr(cfg, "is_live_enabled", False):
        return None
    from .vision_client import call_collector_llm_json

    t = max(1, min(3, int(tier)))
    tier_label, base_reserve = _TIER_META[t]
    sys_p = (
        "你是《灵魂画手拍卖行》动态出题机。生成一个适合玩家 15 秒简笔画涂鸦、高网感爆笑的中文命题。"
        "必须包含具体可画物品/动物/人物+荒诞状态。严禁空泛大道理。只输出 JSON。"
    )
    usr_p = (
        f"难度档位 Tier {t}（参考起拍 ¥{base_reserve}）。"
        '输出 JSON：{"title":"10~22字爆笑可画命题","keywords":["画元素1","画元素2","画元素3"]}'
    )
    parsed, _ = await call_collector_llm_json(cfg, sys_p, usr_p, temperature=0.95, max_tokens=140)
    if not parsed or not isinstance(parsed.get("title"), str):
        return None
    title = parsed["title"].strip()[:26]
    if len(title) < 5:
        return None
    raw_kws = parsed.get("keywords") or []
    kws = tuple(str(x).strip()[:8] for x in raw_kws if str(x).strip())[:5] or ("灵魂线条", "抽象")
    chooser = rng or random
    return CommissionPrompt(
        prompt_id=f"ai_t{t}_{uuid.uuid4().hex[:6]}",
        tier=t,
        tier_label=f"AI实时出题 · T{t}",
        title=title,
        hint=f"提示：{'、'.join(kws[:4])}",
        reserve_price=max(250, base_reserve + chooser.choice([-50, 0, 50, 100])),
        quick_pitches=(
            f"AI 刚下的神题《{title[:10]}》，我画出了灵魂本质",
            f"重点看这个{kws[0]}，不懂当代艺术的请闭嘴",
        ),
        visual_keywords=kws,
    )
