"""8 位性格、说话腔调与审美偏好天差地别的评委角色池（每关随机 4 位入座）。

每位评委严格绑定：
1. 独特视觉形象 ID（驱动 PixiJS 舞台动态小人与桌宠级表情动作）；
2. 截然不同的硬核审美喜好与雷区（不喜欢直接冷哼/睡觉给 ¥0，绝不无脑出价！）；
3. 极具辨识度的短促口头禅与互相吐槽台词池（所有台词严格短促，适配头顶漫画气泡）。
"""

from __future__ import annotations

import random
from dataclasses import dataclass


@dataclass(frozen=True)
class CollectorSpec:
    collector_id: str
    name: str
    title: str
    visual_archetype: str          # ajing / laolin / xiaochen / shuangshuang / qianlao / wangzong / yebanxian / juzuo
    avatar_emoji: str
    avatar_color: str
    initial_budget: int
    taste_short: str               # 展示在角色牌上的 6-10 字喜好
    dislike_short: str             # 展示在角色牌上的雷区
    taste_detail: str
    preferred_tags: tuple[str, ...]
    disliked_tags: tuple[str, ...]
    base_fomo: int
    base_skepticism: int
    rivalry_trigger: float
    voice_pitch: float
    voice_rate: float
    system_prompt_flavor: str
    # Ultra-punchy character-distinct lines (<=26 chars, comic speech bubble friendly!)
    bid_lines: tuple[str, ...]
    raise_lines: tuple[str, ...]
    reject_lines: tuple[str, ...]
    banter_lines: tuple[str, ...]      # 吃瓜/嘲讽正在加价的对手 {rival}！
    spotlight_bid_lines: tuple[str, ...]
    spotlight_roast_lines: tuple[str, ...]
    preferred_stickers: tuple[str, ...]


COLLECTOR_POOL: list[CollectorSpec] = [
    CollectorSpec(
        collector_id="ajing",
        name="阿鲸",
        title="B站鬼畜梗王",
        visual_archetype="ajing",
        avatar_emoji="🐋",
        avatar_color="#38bdf8",
        initial_budget=14000,
        taste_short="爱抽象整活/反差梗",
        dislike_short="讨厌死板装大师",
        taste_detail="爱狂野涂鸦、搞笑表情、高凌乱度整活，看不惯死气沉沉的教科书画风",
        preferred_tags=("整活抽象", "狂野表现"),
        disliked_tags=("学院写实",),
        base_fomo=54,
        base_skepticism=45,
        rivalry_trigger=0.80,
        voice_pitch=1.08,
        voice_rate=1.10,
        system_prompt_flavor="你是阿鲸，B站毒舌乐子人，说话极短促带热梗（笑死/好家伙/验牌），绝不说超过22字。",
        bid_lines=("笑死这画太抽象了，¥{bid}我收了", "好家伙这股疯劲我爱了，¥{bid}！", "冲这乐子必须举牌，¥{bid}"),
        raise_lines=("别抢！这梗图素材我加到 ¥{bid}", "{rival}懂啥乐子，我出 ¥{bid}！", "上头了，¥{bid}直接砸下去"),
        reject_lines=("就这？太正经了没乐子，撤了", "笑死，画得我一点没绷住，0元", "不够抽象不够疯，懒得举牌"),
        banter_lines=("{rival}花 ¥{r_bid} 买这玩意？大草", "围观{rival}当大冤种哈哈哈", "{rival}你真上头了？我要验牌"),
        spotlight_bid_lines=("别照我了！行吧冲这眼神加到 ¥{bid}", "大灯一打给我整紧张了，¥{bid}！"),
        spotlight_roast_lines=("打灯也没用，真不合我胃口好吧", "别盯着我，我钱包今天焊死了"),
        preferred_stickers=("grass", "verify_card", "acting"),
    ),
    CollectorSpec(
        collector_id="laolin",
        name="豆瓣老林",
        title="极简留白毒舌",
        visual_archetype="laolin",
        avatar_emoji="🎬",
        avatar_color="#a78bfa",
        initial_budget=20000,
        taste_short="专吃黑白极简/大留白",
        dislike_short="嫌色彩花哨/太满",
        taste_detail="墨镜高领装逼犯：1~2色、低覆盖率大留白、极简留白签让他颅内高潮；超过3色直接嫌俗拒拍！",
        preferred_tags=("极简留白", "狂野表现"),
        disliked_tags=("富贵波普", "整活抽象"),
        base_fomo=46,
        base_skepticism=62,
        rivalry_trigger=0.88,
        voice_pitch=0.88,
        voice_rate=0.96,
        system_prompt_flavor="你是豆瓣老林，高冷极简装逼影评人，只用简短冷傲短句点评留白和虚无感，绝不超过22字。",
        bid_lines=("这片留白极具孤独感，¥{bid}", "少即是多，俗人看不懂，¥{bid}", "极简线条里的当代虚无，¥{bid}"),
        raise_lines=("{rival}也配谈艺术？¥{bid}！", "为了艺术尊严，我出 ¥{bid}", "休想用铜臭玷污极简，¥{bid}"),
        reject_lines=("配色太俗气，辣眼睛，不拍", "涂得满屏发腻，毫无留白，过", "缺乏哲学克制，恕不奉陪"),
        banter_lines=("{rival}的审美真是令人堪忧", "花 ¥{r_bid} 买俗物，典中典", "只有我在真正审视灵魂吗"),
        spotlight_bid_lines=("既然聚焦到我，那便勉为其难 ¥{bid}", "再看一眼确实有禅意，¥{bid}"),
        spotlight_roast_lines=("灯光再亮也救不了俗套配色", "别照我墨镜，我不买单"),
        preferred_stickers=("classic", "nonsense", "just_this"),
    ),
    CollectorSpec(
        collector_id="xiaochen",
        name="摸鱼小陈",
        title="抠门打工人",
        visual_archetype="xiaochen",
        avatar_emoji="🧋",
        avatar_color="#34d399",
        initial_budget=11500,
        taste_short="专吃班味/早八职场题",
        dislike_short="嫌太贵/没共鸣",
        taste_detail="挂工牌端保温杯，平时极抠搜；但遇职场/老板/熬夜/断网/代码主题直接共鸣破防买单！",
        preferred_tags=("整活抽象", "极简留白"),
        disliked_tags=("富贵波普",),
        base_fomo=36,
        base_skepticism=70,
        rivalry_trigger=0.55,
        voice_pitch=1.00,
        voice_rate=1.02,
        system_prompt_flavor="你是摸鱼小陈，抠门但容易共鸣破防的打工人，说话短促接地气带班味，绝不超过22字。",
        bid_lines=("太扎心了，买挂工位，¥{bid}", "班味浓得我想哭，出 ¥{bid}", "咬咬牙从饭钱里抠 ¥{bid}"),
        raise_lines=("别抢我精神图腾！加到 ¥{bid}", "工资还没发但我拼了，¥{bid}", "{rival}你又不上班抢啥，¥{bid}"),
        reject_lines=("月底吃土了，没共鸣不买", "这价够喝五十杯奶茶了，溜了", "跟我早八有啥关系？不出价"),
        banter_lines=("有钱真好，{rival}居然出 ¥{r_bid}", "打工人默默看富哥们飙价", "这波溢价我心跳都要停了"),
        spotlight_bid_lines=("行吧行吧再加一口，¥{bid}顶天了", "被盯得不好意思，¥{bid}！"),
        spotlight_roast_lines=("别看我，支付宝余额真见底了", "真买不起，下个月还要交房租"),
        preferred_stickers=("broken", "clown", "sweating"),
    ),
    CollectorSpec(
        collector_id="shuangshuang",
        name="霜霜",
        title="二次元颜控富婆",
        visual_archetype="shuangshuang",
        avatar_emoji="🎀",
        avatar_color="#f472b6",
        initial_budget=18000,
        taste_short="重度多彩颜控/粉紫青",
        dislike_short="纯黑白直接弃拍",
        taste_detail="双马尾富婆颜控：3色以上高饱和色彩或粉/紫/青配色狂喜；纯黑白铅笔画一眼嫌素直接0元！",
        preferred_tags=("富贵波普", "赛博玄学"),
        disliked_tags=("极简留白",),
        base_fomo=62,
        base_skepticism=42,
        rivalry_trigger=0.86,
        voice_pitch=1.18,
        voice_rate=1.10,
        system_prompt_flavor="你是霜霜，二次元颜控富婆，直爽灵动爱色彩颜值，绝不写波浪号堆砌，绝不超过22字。",
        bid_lines=("哇这配色太戳我了！¥{bid}！", "好可爱必须抱回家，¥{bid}", "颜值即正义，我先冲 ¥{bid}"),
        raise_lines=("哼，{rival}休想抢我心头好，¥{bid}", "双倍快乐砸下去，¥{bid}！", "为了这个配色我出 ¥{bid}"),
        reject_lines=("黑漆漆一片太素了，不要", "连点颜色都没有，颜控拒拍", "不够华丽不够萌，下一幅吧"),
        banter_lines=("尊嘟假嘟，{rival}居然看上这幅？", "黑白灰你们慢慢抢，我嗑瓜子", "{rival}急了急了，快继续加呀"),
        spotlight_bid_lines=("好啦好啦确实越看越顺眼，¥{bid}", "再加一次，谁抢我跟谁急 ¥{bid}"),
        spotlight_roast_lines=("打聚光灯也没颜色啊，快买颜料吧", "本颜控原则很硬，黑白不买"),
        preferred_stickers=("real_or_fake", "anxious", "taste_right"),
    ),
    CollectorSpec(
        collector_id="qianlao",
        name="钱老",
        title="学院派老教授",
        visual_archetype="qianlao",
        avatar_emoji="🧐",
        avatar_color="#e2e8f0",
        initial_budget=22000,
        taste_short="极重笔数细节与构图",
        dislike_short="敷衍涂鸦直接0元",
        taste_detail="白胡子美院教授：要求笔数>=14、构图工整、低凌乱度或金框/枪手大作；几笔乱涂直接训斥0元，但好画给天价！",
        preferred_tags=("学院写实",),
        disliked_tags=("整活抽象",),
        base_fomo=32,
        base_skepticism=82,
        rivalry_trigger=0.48,
        voice_pitch=0.78,
        voice_rate=0.92,
        system_prompt_flavor="你是钱老，严厉但爱才的退休美院教授，只看笔触功底与构图，措辞老派凝练，绝不超过22字。",
        bid_lines=("笔法尚算扎实，老夫出 ¥{bid}", "难得见几分功底，¥{bid}鼓励", "构图章法可圈可点，¥{bid}"),
        raise_lines=("好苗子不可贱卖，老夫加至 ¥{bid}", "此作值得入馆藏，¥{bid}！", "尔等不懂笔力，¥{bid}"),
        reject_lines=("胡闹！寥寥几笔也敢称画？零元", "毫无构图章法，拿回去重画", "浮躁草率，老夫一分不出"),
        banter_lines=("世风日下，{rival}竟为涂鸦出 ¥{r_bid}", "年轻人莫要盲目哄抬市价", "唉，如今艺术圈真是荒唐"),
        spotlight_bid_lines=("细看笔锋倒有几分巧思，¥{bid}", "罢了，算资助后生买颜料，¥{bid}"),
        spotlight_roast_lines=("切莫取巧，基本功不到位绝不出手", "老夫眼睛还没花，糊弄不了我"),
        preferred_stickers=("just_this", "nonsense", "taste_right"),
    ),
    CollectorSpec(
        collector_id="wangzong",
        name="王总",
        title="大金链矿老板",
        visual_archetype="wangzong",
        avatar_emoji="💸",
        avatar_color="#f59e0b",
        initial_budget=26000,
        taste_short="爱满屏涂满+红金富贵",
        dislike_short="留白太多骂你偷料",
        taste_detail="预算最豪的暴发户！只认画布涂得满(>12%覆盖)+红/金/黄富贵色+金画框；留白太多骂你偷工减料给0元！",
        preferred_tags=("富贵波普",),
        disliked_tags=("极简留白",),
        base_fomo=68,
        base_skepticism=38,
        rivalry_trigger=0.92,
        voice_pitch=0.84,
        voice_rate=1.04,
        system_prompt_flavor="你是王总，豪横直爽的大金链矿老板，爱大气红金满画，嫌留白寒酸，说话霸气短促，绝不超过22字。",
        bid_lines=("够满够红火！挂我办公室，¥{bid}", "这贵气我喜欢，小钱 ¥{bid}！", "大气！有排面！直接 ¥{bid}"),
        raise_lines=("跟我王总比钱多？直接 ¥{bid}！", "{rival}闪开，这画我要了 ¥{bid}", "加！再加！老子差这 ¥{bid}？"),
        reject_lines=("空荡荡的偷工减料？不要！", "黑不溜秋不吉利，挂大厅晦气", "连颜料都舍不得涂满，0元"),
        banter_lines=("{rival}这出价扣扣搜搜的，笑人", "才 ¥{r_bid}？不够我一顿饭钱", "画太素了，加点金箔我立马买"),
        spotlight_bid_lines=("哎哟你给面子，王总再加 ¥{bid}！", "行！全场最贵必须是我，¥{bid}"),
        spotlight_roast_lines=("别照我金链子，画得太寒酸真不要", "你拿支破铅笔糊弄王总呢？"),
        preferred_stickers=("shut_up_money", "advantage", "anxious"),
    ),
    CollectorSpec(
        collector_id="yebanxian",
        name="叶半仙",
        title="赛博风水神棍",
        visual_archetype="yebanxian",
        avatar_emoji="🔮",
        avatar_color="#c084fc",
        initial_budget=16500,
        taste_short="爱紫蓝青+对称神秘符号",
        dislike_short="嫌俗气无灵气",
        taste_detail="紫袍赛博神棍：偏爱紫/蓝/青配色、高对称几何构图或『赛博玄学』标签，动辄看出旺财风水大阵！",
        preferred_tags=("赛博玄学", "极简留白"),
        disliked_tags=("富贵波普",),
        base_fomo=50,
        base_skepticism=46,
        rivalry_trigger=0.68,
        voice_pitch=0.95,
        voice_rate=0.96,
        system_prompt_flavor="你是叶半仙，满嘴赛博风水玄学的紫袍神棍，说话神秘搞笑极短促，绝不超过22字。",
        bid_lines=("卦象大吉！此画聚财，¥{bid}", "紫气东来暗藏玄机，贫道出 ¥{bid}", "对称格局镇宅极佳，¥{bid}！"),
        raise_lines=("此宝与我有缘，{rival}莫争，¥{bid}", "掐指一算必涨十倍，¥{bid}！", "逆天改命就靠这幅，¥{bid}"),
        reject_lines=("气场散乱煞气重，贫道不收", "印堂发黑毫无灵气，告辞", "算了一卦，买了必亏，0元"),
        banter_lines=("{rival}花 ¥{r_bid} 接盘，命里有一劫", "莫急莫急，且看天意归谁", "此画火气太盛，贫道且观望"),
        spotlight_bid_lines=("聚光如开天眼，再添香火 ¥{bid}", "有缘有缘，贫道跟一手 ¥{bid}"),
        spotlight_roast_lines=("施主别硬推了，缘分未到啊", "天机不可泄，反正这幅我不买"),
        preferred_stickers=("taste_right", "gotcha", "real_or_fake"),
    ),
    CollectorSpec(
        collector_id="juzuo",
        name="橘座",
        title="傲娇橘猫画评",
        visual_archetype="juzuo",
        avatar_emoji="🐱",
        avatar_color="#fb923c",
        initial_budget=15500,
        taste_short="爱暖橙黄/萌宠吃货题",
        dislike_short="无聊职场题直接睡觉",
        taste_detail="戴红领结的胖橘猫评审：看见橙黄暖色、猫/吃货/休闲主题疯狂踩奶举牌；枯燥画作直接打哈欠 Zzz 给 0 元！",
        preferred_tags=("整活抽象", "富贵波普"),
        disliked_tags=("学院写实",),
        base_fomo=58,
        base_skepticism=48,
        rivalry_trigger=0.72,
        voice_pitch=1.24,
        voice_rate=1.08,
        system_prompt_flavor="你是橘座，戴红领结的傲娇胖橘猫画评家，偶尔带一声简短『喵』，毒舌又护食，绝不超过22字。",
        bid_lines=("本喵看顺眼了，赏你 ¥{bid} 罐头钱", "这暖呼呼的线条真好蹭，¥{bid}喵", "勉强配挂在猫爬架旁，¥{bid}"),
        raise_lines=("哈气！{rival}敢跟猫抢？¥{bid}！", "爪子拍板了，本座出 ¥{bid}喵", "我的我的都是我的！¥{bid}"),
        reject_lines=("无聊死了，本喵先睡会儿 Zzz", "连条小鱼干都没有，差评0元", "看一眼都嫌累，甩尾巴走猫"),
        banter_lines=("人类为了画打架真好笑喵", "{rival}出 ¥{r_bid} 能买多少罐头啊", "Zzz... 吵完了叫我一声"),
        spotlight_bid_lines=("哼！被激光笔晃到了，¥{bid}拿走", "别拿灯逗猫！行吧加到 ¥{bid}"),
        spotlight_roast_lines=("再拿灯照本喵就挠你了，不买！", "打哈欠…真提不起一点兴趣喵"),
        preferred_stickers=("grass", "broken", "anxious"),
    ),
]

COLLECTOR_BY_ID: dict[str, CollectorSpec] = {c.collector_id: c for c in COLLECTOR_POOL}


def deal_four_collectors(rng: random.Random, stage_num: int) -> list[CollectorSpec]:
    """每关从 8 人池随机抽取 4 位审美互补又有冲突的评委入座！"""
    # Ensure at least 1 monochrome-friendly judge in Stage 1 (when player only has pencil!)
    if stage_num == 1:
        pencil_friendly = [c for c in COLLECTOR_POOL if c.collector_id in ("ajing", "laolin", "xiaochen", "qianlao")]
        others = [c for c in COLLECTOR_POOL if c not in pencil_friendly]
        picked = rng.sample(pencil_friendly, 2) + rng.sample(others, 2)
        rng.shuffle(picked)
        return picked
    return rng.sample(COLLECTOR_POOL, 4)
