"""玩梗与接梗引擎（移植自 dsh_pet/templates/meme-matcher.mjs，适配灵魂拍卖行）。"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from .models import MemeHit


@dataclass(frozen=True)
class MemeEntry:
    meme_id: str
    canonical: str
    aliases: tuple[str, ...]
    pinyin_keys: tuple[str, ...]
    reply_lines: tuple[str, ...]
    sticker_id: str
    category: str = "bilibili"
    fomo_boost: int = 10            # 甩梗激将带来的上头加成
    skepticism_delta: int = -4      # 对防骗值的影响


STICKER_CATALOG: dict[str, dict[str, str]] = {
    "verify_card": {"label": "我要验牌", "caption": "这画真不是AI画的？验牌！", "tone": "accuse"},
    "anxious": {"label": "急了急了", "caption": "他急了！加价加价！", "tone": "taunt"},
    "acting": {"label": "演都不演了", "caption": "这忽悠话术演都不演了", "tone": "accuse"},
    "nonsense": {"label": "听君一席话", "caption": "艺术解说如听一席话", "tone": "roast"},
    "sweating": {"label": "汗流浃背了", "caption": "钱包开始汗流浃背了", "tone": "taunt"},
    "real_or_fake": {"label": "尊嘟假嘟", "caption": "尊嘟假嘟？这能值一万？", "tone": "doubt"},
    "who_is_this": {"label": "查无此人", "caption": "画的啥玩意儿查无此人", "tone": "doubt"},
    "just_this": {"label": "就这？", "caption": "就这三根线也敢上拍？", "tone": "roast"},
    "classic": {"label": "典中典", "caption": "当代艺术装懂典中典", "tone": "roast"},
    "clown": {"label": "小丑竟是我", "caption": "溢价接盘小丑竟是我自己", "tone": "self"},
    "broken": {"label": "破防了", "caption": "别骂了打工人已经破防", "tone": "panic"},
    "advantage": {"label": "优势在我", "caption": "钱包厚度优势在我！", "tone": "smug"},
    "grass": {"label": "草生", "caption": "大草，抽象得笑不活了", "tone": "laugh"},
    "gotcha": {"label": "小本本记下", "caption": "抢我拍品？小本本记下了！", "tone": "accuse"},
    "taste_right": {"label": "太对味了", "caption": "懂王上线，这味太冲了！", "tone": "ally"},
    "shut_up_money": {"label": "别废话拿钱", "caption": "别废话，赶紧把钱拿走！", "tone": "hype"},
}


MEME_KB: list[MemeEntry] = [
    MemeEntry(
        meme_id="verify_card",
        canonical="我要验牌",
        aliases=("验牌", "擦皮鞋", "给窝擦皮鞋", "真迹", "鉴定"),
        pinyin_keys=("woyaoyanpai", "yanpai", "geiwocapixie"),
        reply_lines=("画没有问题！你小子别想压价", "验就验，这灵魂笔触全网找不出第二张"),
        sticker_id="verify_card",
        fomo_boost=12,
        skepticism_delta=-5,
    ),
    MemeEntry(
        meme_id="anxious",
        canonical="急了",
        aliases=("急了急了", "不敢加", "怕了", "囊中羞涩", "怂了", "红温"),
        pinyin_keys=("jile", "tajile", "hongwen", "songle"),
        reply_lines=("谁急了！我钱包厚着呢，加价就加价！", "激将法对我没用……行吧我再加一手！"),
        sticker_id="anxious",
        fomo_boost=18,
        skepticism_delta=-8,
    ),
    MemeEntry(
        meme_id="acting",
        canonical="演都不演了",
        aliases=("别演了", "忽悠", "画饼", "吹牛", "奥斯卡"),
        pinyin_keys=("yandoubuyanle", "bieyanle", "huabing"),
        reply_lines=("好家伙，画手亲自下场画大饼是吧", "这嘴炮功力放艺术圈早成策展人了"),
        sticker_id="acting",
        fomo_boost=6,
        skepticism_delta=6,
    ),
    MemeEntry(
        meme_id="nonsense",
        canonical="听君一席话",
        aliases=("废话文学", "如听一席话", "说了等于没说"),
        pinyin_keys=("tingjunyixihua", "feihuawenxue"),
        reply_lines=("如听一席话，但莫名觉得挺有高级感是怎么回事", "这废话文学讲得我都快信了"),
        sticker_id="nonsense",
        fomo_boost=8,
        skepticism_delta=-2,
    ),
    MemeEntry(
        meme_id="sweating",
        canonical="汗流浃背",
        aliases=("汗流浃背了吧", "流汗", "顶不住", "余额不足"),
        pinyin_keys=("hanliujiabei", "hanliujiabeileba"),
        reply_lines=("钱包确实有点汗流浃背了，但这波面子不能丢", "咬咬牙还能跟，绝不让对面捡漏"),
        sticker_id="sweating",
        fomo_boost=14,
        skepticism_delta=-4,
    ),
    MemeEntry(
        meme_id="real_or_fake",
        canonical="尊嘟假嘟",
        aliases=("真的假的", "真假", "香蕉贴墙", "六百万"),
        pinyin_keys=("zundujiadu", "zhendejiaode", "xiangjiaotieqiang"),
        reply_lines=("尊嘟假嘟，香蕉贴墙都能拍天价，这画好像也行", "等等，被你这么一讲好像真值点钱"),
        sticker_id="real_or_fake",
        fomo_boost=13,
        skepticism_delta=-6,
    ),
    MemeEntry(
        meme_id="advantage",
        canonical="优势在我",
        aliases=("稳了", "赢麻了", "拿下", "绝版", "孤品", "错过拍大腿"),
        pinyin_keys=("youshizaiwo", "yingmale", "jueban", "gupin"),
        reply_lines=("绝版孤品四个字直接戳中我死穴了", "行行行，这波优势在我，谁也别跟我抢"),
        sticker_id="advantage",
        fomo_boost=16,
        skepticism_delta=-6,
    ),
    MemeEntry(
        meme_id="classic",
        canonical="典中典",
        aliases=("典", "绷不住", "太典了", "懂艺术", "留白", "解构"),
        pinyin_keys=("dianzhongdian", "bengbuzhu", "liubai", "jiegou"),
        reply_lines=("绷不住了，但这留白确实有点东西", "典中典当代艺术话术，但我偏偏吃这一套"),
        sticker_id="classic",
        fomo_boost=14,
        skepticism_delta=-5,
    ),
    MemeEntry(
        meme_id="broken",
        canonical="破防了",
        aliases=("破防", "扎心", "班味", "打工人", "周一", "加班"),
        pinyin_keys=("pofang", "zhaxin", "banwei", "dagongren"),
        reply_lines=("别骂了别骂了，打工人已经当场破防掏钱包了", "太扎心了，这画的是我本人吧"),
        sticker_id="broken",
        fomo_boost=15,
        skepticism_delta=-7,
    ),
    MemeEntry(
        meme_id="just_this",
        canonical="就这",
        aliases=("就这？", "抽象", "离谱", "火柴人", "灵魂画手"),
        pinyin_keys=("jiuzhe", "chouxiang", "lipu"),
        reply_lines=("抽象得恰到好处，越看越魔性是怎么回事", "丑到极致居然生出一种诡异的艺术张力"),
        sticker_id="just_this",
        fomo_boost=9,
        skepticism_delta=-2,
    ),
    MemeEntry(
        meme_id="grass",
        canonical="草生",
        aliases=("笑死", "哈哈哈", "乐子", "整活", "压力马斯内", "鸡你太美", "小黑子"),
        pinyin_keys=("yalimasinei", "jinitaimei", "xiaoheizi", "xiaosi"),
        reply_lines=("律师函警告！笑死我了，冲这乐子必须加两百", "大草，这抽象整活值回票价"),
        sticker_id="grass",
        fomo_boost=12,
        skepticism_delta=-5,
    ),
    MemeEntry(
        meme_id="taste_right",
        canonical="太对味了",
        aliases=("对味", "懂王", "知音", "神作", "收藏价值"),
        pinyin_keys=("taiduiweile", "dongwang", "zhiyin", "shenzuo"),
        reply_lines=("知音啊！终于有人懂我的高级审美了，必须拿下", "味太正了，这幅画写着我的名字"),
        sticker_id="taste_right",
        fomo_boost=16,
        skepticism_delta=-8,
    ),
    MemeEntry(
        meme_id="shut_up_money",
        canonical="别废话拿钱",
        aliases=("拿钱", "冲了", "买爆", "梭哈", "加价"),
        pinyin_keys=("naqian", "maibao", "suoha", "jiajia"),
        reply_lines=("行！今天谁拦我我跟谁急，直接加码！", "上头了上头了，钱包先不管了"),
        sticker_id="shut_up_money",
        fomo_boost=17,
        skepticism_delta=-6,
    ),
]


_MINI_PINYIN: dict[str, str] = {
    "我": "wo", "要": "yao", "验": "yan", "牌": "pai", "急": "ji", "了": "le", "他": "ta",
    "破": "po", "防": "fang", "红": "hong", "温": "wen", "演": "yan", "都": "dou", "不": "bu",
    "别": "bie", "听": "ting", "君": "jun", "一": "yi", "席": "xi", "话": "hua", "废": "fei",
    "汗": "han", "流": "liu", "浃": "jia", "背": "bei", "尊": "zun", "嘟": "du", "假": "jia",
    "优": "you", "势": "shi", "在": "zai", "典": "dian", "中": "zhong", "绷": "beng", "住": "zhu",
    "小": "xiao", "丑": "chou", "就": "jiu", "这": "zhe", "压": "ya", "力": "li", "马": "ma",
    "斯": "si", "内": "nei", "鸡": "ji", "你": "ni", "太": "tai", "美": "mei", "黑": "hei",
    "子": "zi", "对": "dui", "味": "wei", "笑": "xiao", "死": "si", "给": "gei", "窝": "wo",
    "擦": "ca", "皮": "pi", "鞋": "xie", "抽": "chou", "象": "xiang", "离": "li", "谱": "pu",
    "留": "liu", "白": "bai", "解": "jie", "构": "gou", "绝": "jue", "版": "ban", "孤": "gu",
    "品": "pin", "班": "ban", "打": "da", "工": "gong", "人": "ren", "拿": "na", "钱": "qian",
    "梭": "suo", "哈": "ha", "加": "jia", "价": "jia", "香": "xiang", "蕉": "jiao", "贴": "tie",
    "墙": "qiang", "知": "zhi", "音": "yin", "神": "shen", "作": "zuo", "懂": "dong", "王": "wang",
    # Homophones / 空耳
    "眼": "yan", "拍": "pai", "吉": "ji", "坡": "po", "放": "fang", "寒": "han", "柳": "liu",
    "倍": "bei", "准": "zun", "度": "du", "家": "jia", "鸭": "ya", "梨": "li", "麻": "ma",
}


def fuzzy_norm_pinyin(syllable: str) -> str:
    s = syllable.lower()
    for src, dst in (("zh", "z"), ("ch", "c"), ("sh", "s")):
        if s.startswith(src):
            s = dst + s[2:]
            break
    if s.endswith("ng"):
        s = s[:-1]
    return s


def text_to_fuzzy_pinyin(text: str) -> str:
    out: list[str] = []
    for ch in text:
        if ch in _MINI_PINYIN:
            out.append(fuzzy_norm_pinyin(_MINI_PINYIN[ch]))
        elif ch.isascii() and ch.isalnum():
            out.append(ch.lower())
    return "".join(out)


def levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        curr = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            curr[j] = min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + cost)
        prev = curr
    return prev[-1]


def _normalize_plain(text: str) -> str:
    return re.sub(r"[\s，,。\.！!？?~～、:：\"'“”‘’（）()\[\]【】]", "", text).lower()


def match_meme(text: str, seed_idx: int = 0) -> Optional[MemeHit]:
    plain = _normalize_plain(text)
    if len(plain) < 2:
        return None

    for entry in MEME_KB:
        if _normalize_plain(entry.canonical) in plain:
            return MemeHit(
                meme_id=entry.meme_id,
                canonical=entry.canonical,
                matched_by="exact",
                reply_line=entry.reply_lines[seed_idx % len(entry.reply_lines)],
                sticker_id=entry.sticker_id,
                category=entry.category,
            )

    for entry in MEME_KB:
        for alias in entry.aliases:
            if _normalize_plain(alias) in plain:
                return MemeHit(
                    meme_id=entry.meme_id,
                    canonical=entry.canonical,
                    matched_by=f"alias:{alias}",
                    reply_line=entry.reply_lines[seed_idx % len(entry.reply_lines)],
                    sticker_id=entry.sticker_id,
                    category=entry.category,
                )

    py = text_to_fuzzy_pinyin(plain)
    if len(py) >= 4:
        for entry in MEME_KB:
            for key in entry.pinyin_keys:
                nkey = fuzzy_norm_pinyin(key)
                if len(nkey) < 5:
                    continue
                if nkey in py:
                    return MemeHit(
                        meme_id=entry.meme_id,
                        canonical=entry.canonical,
                        matched_by=f"fuzzy_pinyin:{key}",
                        reply_line=entry.reply_lines[seed_idx % len(entry.reply_lines)],
                        sticker_id=entry.sticker_id,
                        category=entry.category,
                    )
                if len(nkey) >= 8 and abs(len(py) - len(nkey)) <= 2 and levenshtein(py, nkey) <= 1:
                    return MemeHit(
                        meme_id=entry.meme_id,
                        canonical=entry.canonical,
                        matched_by=f"fuzzy_edit:{key}",
                        reply_line=entry.reply_lines[seed_idx % len(entry.reply_lines)],
                        sticker_id=entry.sticker_id,
                        category=entry.category,
                    )
    return None


def get_sticker_meta(sticker_id: str) -> dict[str, str]:
    return STICKER_CATALOG.get(
        sticker_id,
        {"label": "吃瓜围观", "caption": "前排吃瓜看大佬飙价", "tone": "laugh"},
    )


def get_entry_by_sticker(sticker_id: str) -> Optional[MemeEntry]:
    for entry in MEME_KB:
        if entry.sticker_id == sticker_id:
            return entry
    return None


def get_banter_options(highest_bid: int, artwork_title: str = "", ghost_busted: bool = False) -> list[dict[str, str]]:
    """根据当前拍卖战况动态生成 3 个零打字『活人嘴替』互动反击按钮！"""
    title_hint = (artwork_title or "这幅画").strip("《》")[:5]
    if ghost_busted:
        return [
            {"meme_id": "verify_card", "icon": "🃏", "label": "我认栽但值", "line": f"行吧枪手画的，可《{title_hint}》值这价！"},
            {"meme_id": "grass", "icon": "🤣", "label": "图一乐冲了", "line": "笑死，就冲这出大戏也得给个面子吧"},
            {"meme_id": "just_this", "icon": "🎭", "label": "艺术不问出处", "line": "懂艺术的都懂，好画就是好画别挑刺"},
        ]
    if highest_bid <= 0:
        return [
            {"meme_id": "anxious", "icon": "🔥", "label": "都不敢冲？", "line": f"不会吧不会吧，《{title_hint}》你们都不敢举牌？"},
            {"meme_id": "classic", "icon": "🎭", "label": "懂的都懂", "line": "典中典当代留白哲学，看不懂怪你审美没跟上"},
            {"meme_id": "real_or_fake", "icon": "🍌", "label": "香蕉都能卖", "line": "香蕉贴墙都能卖六百万，这灵魂画作才几百？"},
        ]
    return [
        {"meme_id": "anxious", "icon": "🔥", "label": "他急了！", "line": "笑死他急了他急了，有本事再加一口！"},
        {"meme_id": "advantage", "icon": "💸", "label": "绝版孤品", "line": f"《{title_hint}》全网绝版孤品，错过真拍大腿！"},
        {"meme_id": "sweating", "icon": "💦", "label": "汗流浃背了", "line": "钱包开始汗流浃背了吧，不敢跟就直说"},
    ]


def _clean_clause(text: str, max_len: int = 16) -> str:
    """按标点断句截短，绝不在半个词中间硬切。"""
    if len(text) <= max_len:
        return text
    clauses = [c.strip() for c in re.split(r"[，,。！!？?…]+", text) if c.strip()]
    if clauses and len(clauses[0]) <= max_len:
        out = clauses[0]
        for cl in clauses[1:]:
            if len(out) + 1 + len(cl) <= max_len:
                out = f"{out}，{cl}"
            else:
                break
        return out
    return text[:max_len]


def build_judge_meme_retort(
    collector_id: str,
    collector_name: str,
    entry: Optional[MemeEntry],
    did_bid: bool,
    new_bid: int = 0,
    seed_idx: int = 0,
) -> str:
    """结合评委性格与命中的梗库生成接梗回怼短句（由 mouth_filter 二次洗去 AI 腔）。"""
    if did_bid and new_bid > 0:
        if collector_id == "juzuo":
            return f"少拿话激本喵！行吧加到¥{new_bid:,}买罐头"
        if collector_id == "laolin":
            return f"俗人激将法真低级…算了，为了留白¥{new_bid:,}"
        if collector_id == "wangzong":
            return f"跟王总玩激将？直接砸¥{new_bid:,}闭嘴！"
        if entry:
            base = entry.reply_lines[seed_idx % len(entry.reply_lines)]
            return f"{_clean_clause(base, 16)}，¥{new_bid:,}"
        return f"行吧行吧被你拿捏了，¥{new_bid:,}"

    if collector_id == "juzuo":
        return "哼，本喵才不吃激将法这招喵"
    if collector_id == "laolin":
        return "少跟风玩梗，老夫的审美不吃这套"
    if collector_id == "qianlao":
        return "油嘴滑舌！画功没到位说破天也不加"
    if entry:
        return entry.reply_lines[seed_idx % len(entry.reply_lines)]
    return "行吧你嘴挺能说，但我钱包今天先忍住"
