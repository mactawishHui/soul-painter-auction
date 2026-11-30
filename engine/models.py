"""《灵魂画手拍卖行 v2.0》核心数据模型（Roguelike 闯关 × 8 人角色池 × 实时倒计时演出帧 × 画材经济博弈）。"""

from __future__ import annotations

from enum import Enum
from typing import Any, Optional
from pydantic import BaseModel, Field


class GamePhase(str, Enum):
    DRAWING = "drawing"            # 自由作画阶段（可挂载消耗品、查看台下4位评委偏好）
    AUCTION_LIVE = "auction_live"  # 实时倒计时拍卖演出阶段（错峰气泡+举牌动画+聚光灯/催拍）
    LOT_RESULT = "lot_result"      # 单幅拍品落槌结算（若提前达标可立刻通关进商店！）
    SHOP = "shop"                  # 关间画材与黑科技商店（花钱买装备，同时抬高下关博弈门槛）
    GAME_OVER = "game_over"        # 交不起房租倒闭 / 主动收官结算（生成真迹手账证 PNG）


class CanvasTelemetry(BaseModel):
    stroke_count: int = 0
    ink_coverage_pct: float = 0.0
    draw_seconds: float = 0.0
    undo_count: int = 0
    color_count: int = 1
    dominant_colors: list[str] = Field(default_factory=list)
    chaos_index: float = 0.3
    symmetry_score: float = 0.5
    composition_quadrant: str = "居中构图"
    is_blank: bool = False
    used_gold_foil: bool = False
    used_spray: bool = False
    used_ghost_painter: bool = False


class VisionAppraisal(BaseModel):
    engine_mode: str = "local_telemetry_fallback"
    model_used: str = "canvas-telemetry-v2"
    visual_description: str
    resemblance_score: int
    abstract_vibe: str
    base_intrinsic_value: int
    roast_hooks: list[str] = Field(default_factory=list)
    art_bs_hooks: list[str] = Field(default_factory=list)
    latency_ms: int = 0
    raw_vlm_note: str = ""


class MemeHit(BaseModel):
    meme_id: str
    canonical: str
    matched_by: str
    reply_line: str
    sticker_id: str
    category: str = "bilibili"


class MemoryCallback(BaseModel):
    source_lot: int
    collector_id: str
    collector_name: str
    note: str
    reason: str


class CollectorState(BaseModel):
    collector_id: str
    name: str
    title: str
    visual_archetype: str          # PixiJS 角色骨骼外观 ID
    avatar_emoji: str
    avatar_color: str
    taste_short: str               # 一眼看懂的 6-10 字喜好签
    dislike_short: str             # 一眼看懂的雷区签
    taste_detail: str
    preferred_tags: list[str] = Field(default_factory=list)
    disliked_tags: list[str] = Field(default_factory=list)
    budget: int
    initial_budget: int
    # Quantified 4D NPC state
    interest_score: int = 0        # 本幅画的严格审美兴趣分 (0-100)
    fomo: int = 40
    skepticism: int = 50
    mood: int = 75
    rivalry_map: dict[str, int] = Field(default_factory=dict)
    current_lot_bid: int = 0
    refused_lot: bool = False      # 不喜欢直接拒绝出价（¥0）！
    won_lots: int = 0
    living_score_avg: int = 94
    voice_pitch: float = 1.0
    voice_rate: float = 1.06


class AuctionBeat(BaseModel):
    """前端 PixiJS 舞台按时间轴逐条演绎的一帧（错开 2s 依次冒气泡，不刷屏）。"""
    beat_id: str
    actor_id: str                  # collector_id 或 "auctioneer"
    actor_name: str
    avatar_color: str = "#f5c542"
    beat_type: str                 # opening / critique / banter / bid / reject / rivalry / ghost_busted / spotlight / urge
    anim_state: str                # idle / talking / bidding / hyped / angry / disgusted / bored / amazed
    speech: str                    # 严格精炼短句（≤32字），直接冒在角色头顶气泡！
    bid_amount: int = 0            # >0 代表正式举牌加价
    bid_delta: int = 0             # 相比上一口最高价的增量
    is_surge: bool = False         # 仅在真正大跳价/暴走猛涨时为 True
    sticker_id: Optional[str] = None
    target_actor_id: Optional[str] = None
    memory_callback: Optional[MemoryCallback] = None
    delay_ms: int = 2100           # 与上一条的建议演出间隔
    voice_pitch: float = 1.0
    voice_rate: float = 1.06
    living_human_score: Optional[int] = None
    xray_step_id: Optional[str] = None
    taste_reason: str = ""         # Balatro式透明归因签（直接告诉玩家评委为何心动或拒拍！）


class HistoryEntry(BaseModel):
    stage_num: int
    lot_in_stage: int
    lot_title: str
    actor_name: str
    avatar_color: str
    beat_type: str
    speech: str
    bid_amount: int = 0
    sticker_id: Optional[str] = None
    memory_note: Optional[str] = None


class XRayRecord(BaseModel):
    step_id: str
    stage_num: int
    lot_num: int
    stage: str
    actor_id: str
    actor_name: str
    engine_mode: str
    inner_thought: str
    interest_score: Optional[int] = None
    strictness_threshold: Optional[int] = None
    proposed_bid: Optional[int] = None
    approved_bid: Optional[int] = None
    brain_draft: str = ""
    mouth_output: str = ""
    cliches_detected: list[str] = Field(default_factory=list)
    living_human_score: int = 94
    rule_checks: list[str] = Field(default_factory=list)
    rule_blocked: bool = False
    meme_hit: Optional[MemeHit] = None
    memory_callback: Optional[MemoryCallback] = None
    latency_ms: int = 0


class ShopItemView(BaseModel):
    item_id: str
    name: str
    icon: str
    category: str                  # tool | consumable
    price: int
    desc: str
    stat_badges: list[str] = Field(default_factory=list)
    owned: bool = False
    quantity: int = 0
    affordable: bool = False


class StageModifierView(BaseModel):
    """Balatro 盲注式场次词条（第2关起随机抽取，并在商店提前预告供玩家针对性备战）。"""
    modifier_id: str
    name: str
    icon: str
    badge_color: str = "#f5c542"
    short_rule: str
    desc: str
    stat_badges: list[str] = Field(default_factory=list)
    strictness_delta: int = 0
    budget_scale_mult: float = 1.0
    fomo_bonus: int = 0


class LotRecord(BaseModel):
    global_lot_index: int
    stage_num: int
    lot_in_stage: int
    prompt_id: str
    prompt_title: str
    prompt_hint: str
    prompt_keywords: list[str] = Field(default_factory=list)
    is_dynamic_prompt: bool = False
    artwork_title: str = ""        # 玩家自拟的 2-10 字作品题名
    curator_tag: str = "整活抽象"  # 风格策展签
    reserve_price: int
    image_data_url: str = ""
    telemetry: Optional[CanvasTelemetry] = None
    appraisal: Optional[VisionAppraisal] = None
    buffs_used: list[str] = Field(default_factory=list)
    beats: list[AuctionBeat] = Field(default_factory=list)
    highest_bid: int = 0
    highest_bidder_id: Optional[str] = None
    highest_bidder_name: Optional[str] = None
    settled: bool = False
    sold: bool = False
    ghost_busted: bool = False
    best_quote: str = ""


class AuctionCertificate(BaseModel):
    title: str
    date_label: str
    artist_name: str
    artist_rank: str
    stages_cleared: int
    total_lifetime_revenue: int
    ending_wallet_cash: int
    most_expensive_lot: str
    top_patron_id: str = ""
    top_patron_name: str
    top_patron_spent: int = 0
    strictest_judge_id: str = ""
    strictest_judge_name: str = ""
    strictest_judge_refusals: int = 0
    best_lot_buyer_id: str = ""
    roast_diary: str
    highlights: list[str] = Field(default_factory=list)
    stats_summary: dict[str, Any] = Field(default_factory=dict)


class AuctionMetrics(BaseModel):
    vlm_calls_live: int = 0
    vlm_calls_fallback: int = 0
    llm_calls_live: int = 0
    llm_calls_fallback: int = 0
    rule_blocks_total: int = 0
    strict_refusals_total: int = 0     # 评委因不喜欢直接给 ¥0 拒拍的次数！
    cliches_washed_total: int = 0
    meme_hits_total: int = 0
    memory_callbacks_total: int = 0
    shop_spent_total: int = 0


class AuctionSession(BaseModel):
    game_id: str
    artist_name: str = "灵魂画手"
    phase: GamePhase = GamePhase.DRAWING
    # Roguelike Stage Progression
    stage_num: int = 1
    stage_name: str = "第1关 · 破旧地下画室"
    stage_quota: int = 1400            # 本关累计现金达标线（手头 wallet_cash >= stage_quota 即过关！）
    stage_revenue: int = 0             # 本关成交额统计
    stage_strictness: int = 36         # 评委最低兴趣门槛（逐关升高！）
    lot_in_stage: int = 1
    max_lots_per_stage: int = 3
    stage_cleared: bool = False
    stages_cleared_total: int = 0
    stage_modifier: Optional[StageModifierView] = None
    next_stage_modifier: Optional[StageModifierView] = None
    # Economy & Shop (Cumulative Wallet Cash!)
    wallet_cash: int = 0               # 当前手头累计现金（同时决定商店购买力与过关达标进度！）
    lifetime_revenue: int = 0
    unlocked_tools: list[str] = Field(default_factory=lambda: ["pencil", "eraser"])
    inventory: dict[str, int] = Field(
        default_factory=lambda: {"gold_frame": 0, "champagne": 0, "ghost_painter": 0}
    )
    # Live lot interactive counters
    spotlight_left: int = 1
    urge_left: int = 1
    banter_left: int = 2
    reroll_left: int = 2
    dynamic_prompts: dict[str, dict[str, Any]] = Field(default_factory=dict)
    # Seated 4 judges (randomly drawn from 8-character pool each stage!)
    collectors: list[CollectorState] = Field(default_factory=list)
    lots: list[LotRecord] = Field(default_factory=list)
    history: list[HistoryEntry] = Field(default_factory=list)
    xray_traces: list[XRayRecord] = Field(default_factory=list)
    memory_log: list[str] = Field(default_factory=list)
    certificate: Optional[AuctionCertificate] = None
    metrics: AuctionMetrics = Field(default_factory=AuctionMetrics)
    vlm_provider_label: str = "笔触遥测引擎（可接魔搭Qwen-VL）"
    game_over_reason: str = ""
