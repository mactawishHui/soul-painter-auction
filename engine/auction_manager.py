"""《灵魂画手拍卖行 v2.0》Roguelike 闯关 × 实时倒计时拍卖编排引擎。

核心循环：
1. create_show() -> 第1关破旧地下画室，仅持 2B 铅笔，从 8 人池随机抽取 4 位评委入座；
2. submit_painting() -> 1 次多模态 VLM 鉴画 + 严格品味阈值判定（不喜欢直接拒拍 ¥0！）+ 生成错峰演绎的 `AuctionBeat` 时间轴（含互相玩梗吐槽与真实飙价战）；
3. spotlight_judge() / urge_auction() -> 实时倒计时中的真实拍卖场互动（零打字负担！）；
4. settle_lot() -> 倒计时归零落槌结算，扣减买家预算、入账玩家现金；若当前手头累计现金（wallet_cash）已达到本关目标，立刻弹出「🎉 提前通关进商店」选项！若第3轮结束仍未达标则破产 GAME OVER；
5. enter_shop() / buy_item() / next_stage() -> 花现金买画材与黑科技道具（直接扣减手头现金，自然拉远与下关目标的距离！），并随机换 4 位新评委挑战更高难度关卡！
"""

from __future__ import annotations

import datetime as dt
import random
import uuid
from typing import Any, Optional

from .auction_rules import (
    CURATOR_TAGS,
    clamp,
    compute_strict_judge_interest,
    find_patron_callback,
    find_rivalry_callback,
    is_bid_surge,
    min_bid_increment,
    round_to_step,
    validate_and_clamp_bid,
)
from .collectors import COLLECTOR_BY_ID, deal_four_collectors
from .meme_engine import (
    STICKER_CATALOG,
    build_judge_meme_retort,
    get_banter_options,
    get_entry_by_sticker,
    match_meme,
)
from .models import (
    AuctionBeat,
    AuctionCertificate,
    AuctionSession,
    CanvasTelemetry,
    CollectorState,
    GamePhase,
    HistoryEntry,
    LotRecord,
    ShopItemView,
    StageModifierView,
    XRayRecord,
)
from .mouth_filter import (
    MOUTH_EXAMPLES_FEWSHOT,
    compose_living_banter,
    format_visual_detail,
    short_title,
    wash_to_living_human,
)
from .prompts_bank import (
    PROMPT_BANK,
    CommissionPrompt,
    generate_live_ai_prompt,
    generate_mashup_prompt,
    prompt_from_dict,
    prompt_to_dict,
)
from .shop import (
    SHOP_BY_ID,
    SHOP_CATALOG,
    StageModifierSpec,
    get_stage_config,
    roll_stage_modifier,
)
from .vision_client import (
    VLMConfig,
    appraise_painting,
    call_collector_llm_json,
    resolve_vlm_config,
)


PROMPT_BY_ID = {p.prompt_id: p for p in PROMPT_BANK}


class AuctionManager:
    MAX_SESSIONS = 120

    def __init__(self, max_sessions: int = MAX_SESSIONS) -> None:
        self.max_sessions = max(8, int(max_sessions))
        self.sessions: dict[str, AuctionSession] = {}
        self.vlm_overrides: dict[str, dict[str, str]] = {}
        self.rngs: dict[str, random.Random] = {}

    def _rng(self, game_id: str) -> random.Random:
        if game_id not in self.rngs:
            self.rngs[game_id] = random.Random()
        return self.rngs[game_id]

    def _cfg(self, game_id: str) -> VLMConfig:
        return resolve_vlm_config(self.vlm_overrides.get(game_id))

    def _uid(self, prefix: str) -> str:
        return f"{prefix}_{uuid.uuid4().hex[:8]}"

    def _current_lot(self, session: AuctionSession) -> LotRecord:
        return session.lots[-1]

    def _resolve_prompt(self, session: AuctionSession, lot: LotRecord) -> CommissionPrompt:
        if lot.prompt_id in PROMPT_BY_ID:
            return PROMPT_BY_ID[lot.prompt_id]
        raw = session.dynamic_prompts.get(lot.prompt_id)
        if raw:
            return prompt_from_dict(raw)
        return CommissionPrompt(
            prompt_id=lot.prompt_id,
            tier=min(3, session.stage_num),
            tier_label="动态命题",
            title=lot.prompt_title,
            hint=lot.prompt_hint,
            reserve_price=lot.reserve_price,
            quick_pitches=(),
            visual_keywords=tuple(lot.prompt_keywords or ()),
        )

    def _pick_prompt_for_lot(self, session: AuctionSession, rng: random.Random) -> tuple[CommissionPrompt, bool]:
        used_ids = {l.prompt_id for l in session.lots}
        used_titles = {l.prompt_title for l in session.lots}
        target_tier = min(3, session.stage_num)
        # Mix ~60% fresh mashup prompts with ~40% curated bank prompts so every run feels alive!
        if rng.random() < 0.6:
            dyn = generate_mashup_prompt(target_tier, rng, exclude_titles=used_titles)
            session.dynamic_prompts[dyn.prompt_id] = prompt_to_dict(dyn)
            return dyn, True
        pool = [p for p in PROMPT_BANK if p.tier == target_tier and p.prompt_id not in used_ids]
        if not pool:
            dyn = generate_mashup_prompt(target_tier, rng, exclude_titles=used_titles)
            session.dynamic_prompts[dyn.prompt_id] = prompt_to_dict(dyn)
            return dyn, True
        return rng.choice(pool), False

    def _spawn_collectors(self, session: AuctionSession, rng: random.Random) -> list[CollectorState]:
        st_cfg = get_stage_config(session.stage_num)
        mod = session.stage_modifier
        scale = float(st_cfg["budget_scale"]) * (mod.budget_scale_mult if mod else 1.0)
        fomo_bonus = mod.fomo_bonus if mod else 0
        specs = deal_four_collectors(rng, session.stage_num)
        prior_wins_by_id: dict[str, int] = {}
        for prev_lot in session.lots:
            if prev_lot.settled and prev_lot.sold and prev_lot.highest_bidder_id:
                jid = prev_lot.highest_bidder_id
                prior_wins_by_id[jid] = prior_wins_by_id.get(jid, 0) + 1

        out: list[CollectorState] = []
        for s in specs:
            bud = round_to_step(int(s.initial_budget * scale), 500)
            prior_wins = prior_wins_by_id.get(s.collector_id, 0)
            rivalry = {o.collector_id: 28 for o in specs if o.collector_id != s.collector_id}
            if s.collector_id == "ajing" and "laolin" in rivalry:
                rivalry["laolin"] = 56
            if s.collector_id == "laolin" and "ajing" in rivalry:
                rivalry["ajing"] = 56
            if s.collector_id == "wangzong" and "laolin" in rivalry:
                rivalry["laolin"] = 58
            out.append(
                CollectorState(
                    collector_id=s.collector_id,
                    name=s.name,
                    title=s.title,
                    visual_archetype=s.visual_archetype,
                    avatar_emoji=s.avatar_emoji,
                    avatar_color=s.avatar_color,
                    taste_short=s.taste_short,
                    dislike_short=s.dislike_short,
                    taste_detail=s.taste_detail,
                    preferred_tags=list(s.preferred_tags),
                    disliked_tags=list(s.disliked_tags),
                    budget=bud,
                    initial_budget=bud,
                    fomo=clamp(s.base_fomo + fomo_bonus + min(8, prior_wins * 4), 0, 100),
                    skepticism=s.base_skepticism,
                    mood=clamp(78 + min(12, prior_wins * 5), 0, 100),
                    rivalry_map=rivalry,
                    voice_pitch=s.voice_pitch,
                    voice_rate=s.voice_rate,
                )
            )
        return out

    def _start_new_lot(self, session: AuctionSession, rng: random.Random) -> LotRecord:
        prompt, is_dyn = self._pick_prompt_for_lot(session, rng)
        st_cfg = get_stage_config(session.stage_num)
        scale = float(st_cfg["budget_scale"])
        reserve = round_to_step(int(prompt.reserve_price * scale), 50)
        lot = LotRecord(
            global_lot_index=len(session.lots) + 1,
            stage_num=session.stage_num,
            lot_in_stage=session.lot_in_stage,
            prompt_id=prompt.prompt_id,
            prompt_title=prompt.title,
            prompt_hint=prompt.hint,
            prompt_keywords=list(prompt.visual_keywords),
            is_dynamic_prompt=is_dyn,
            reserve_price=reserve,
        )
        session.lots.append(lot)
        session.phase = GamePhase.DRAWING
        session.spotlight_left = 1
        session.urge_left = 1
        session.banter_left = 2
        session.reroll_left = 2
        for c in session.collectors:
            c.current_lot_bid = 0
            c.refused_lot = False
            c.interest_score = 0
        return lot

    async def reroll_prompt(self, game_id: str) -> AuctionSession:
        """作画前动态换题（优先尝试 AI 实时出题，无 Key 秒切元素混搭出题机）。"""
        session = self.sessions[game_id]
        if session.phase != GamePhase.DRAWING:
            raise ValueError("当前不在作画阶段")
        if session.reroll_left <= 0:
            raise ValueError("本幅拍品的换题次数已用完")

        rng = self._rng(game_id)
        cfg = self._cfg(game_id)
        lot = self._current_lot(session)
        target_tier = min(3, session.stage_num)
        used_titles = {l.prompt_title for l in session.lots}

        ai_prompt = await generate_live_ai_prompt(cfg, target_tier, rng)
        new_prompt = ai_prompt or generate_mashup_prompt(target_tier, rng, exclude_titles=used_titles)
        session.dynamic_prompts[new_prompt.prompt_id] = prompt_to_dict(new_prompt)

        st_cfg = get_stage_config(session.stage_num)
        scale = float(st_cfg["budget_scale"])
        lot.prompt_id = new_prompt.prompt_id
        lot.prompt_title = new_prompt.title
        lot.prompt_hint = new_prompt.hint
        lot.prompt_keywords = list(new_prompt.visual_keywords)
        lot.is_dynamic_prompt = True
        lot.reserve_price = round_to_step(int(new_prompt.reserve_price * scale), 50)
        session.reroll_left -= 1
        return session

    @staticmethod
    def _effective_lot_threshold(
        session: AuctionSession, applied_buffs: list[str], used_gold_foil: bool
    ) -> int:
        mod_strict_extra = 0
        if (
            session.stage_modifier
            and session.stage_modifier.modifier_id == "luxury_vault"
            and not any(b in applied_buffs for b in ("gold_frame", "champagne"))
            and not used_gold_foil
        ):
            mod_strict_extra = 4
        return max(
            20,
            session.stage_strictness
            + mod_strict_extra
            - (14 if "champagne" in applied_buffs else 0),
        )

    def _record_history(self, session: AuctionSession, lot: LotRecord, beat: AuctionBeat) -> None:
        session.history.append(
            HistoryEntry(
                stage_num=session.stage_num,
                lot_in_stage=session.lot_in_stage,
                lot_title=lot.artwork_title or lot.prompt_title,
                actor_name=beat.actor_name,
                avatar_color=beat.avatar_color,
                beat_type=beat.beat_type,
                speech=beat.speech,
                bid_amount=beat.bid_amount,
                sticker_id=beat.sticker_id,
                memory_note=beat.memory_callback.note if beat.memory_callback else None,
            )
        )

    @staticmethod
    def _to_modifier_view(spec: Optional[StageModifierSpec]) -> Optional[StageModifierView]:
        if not spec:
            return None
        return StageModifierView(
            modifier_id=spec.modifier_id,
            name=spec.name,
            icon=spec.icon,
            badge_color=spec.badge_color,
            short_rule=spec.short_rule,
            desc=spec.desc,
            stat_badges=list(spec.stat_badges),
            strictness_delta=spec.strictness_delta,
            budget_scale_mult=spec.budget_scale_mult,
            fomo_bonus=spec.fomo_bonus,
        )

    # ------------------------------------------------------------------
    # 1. 开启全新 Roguelike 闯关
    # ------------------------------------------------------------------
    def create_show(
        self,
        artist_name: str = "灵魂画手",
        seed: Optional[int] = None,
        vlm_override: Optional[dict[str, str]] = None,
    ) -> AuctionSession:
        game_id = self._uid("auc")
        rng = random.Random(seed) if seed is not None else random.Random()
        self.rngs[game_id] = rng
        if vlm_override:
            self.vlm_overrides[game_id] = vlm_override
        cfg = self._cfg(game_id)
        st1 = get_stage_config(1)
        next_mod = self._to_modifier_view(roll_stage_modifier(rng, 2))

        session = AuctionSession(
            game_id=game_id,
            artist_name=(artist_name or "灵魂画手").strip()[:12] or "灵魂画手",
            phase=GamePhase.DRAWING,
            stage_num=1,
            stage_name=str(st1["name"]),
            stage_quota=int(st1["cash_target"]),
            stage_revenue=0,
            stage_strictness=int(st1["strictness"]),
            stage_modifier=None,
            next_stage_modifier=next_mod,
            lot_in_stage=1,
            max_lots_per_stage=3,
            wallet_cash=0,
            vlm_provider_label=cfg.provider_label,
        )
        session.collectors = self._spawn_collectors(session, rng)
        self._start_new_lot(session, rng)
        self.sessions[game_id] = session
        while len(self.sessions) > self.max_sessions:
            oldest_gid = next(iter(self.sessions))
            self.sessions.pop(oldest_gid, None)
            self.vlm_overrides.pop(oldest_gid, None)
            self.rngs.pop(oldest_gid, None)
        return session

    def update_vlm_config(self, game_id: str, override: dict[str, str]) -> AuctionSession:
        session = self.sessions[game_id]
        self.vlm_overrides[game_id] = override
        session.vlm_provider_label = self._cfg(game_id).provider_label
        return session

    # ------------------------------------------------------------------
    # 2. 交画上拍：多模态鉴画 + 严格品味筛选 + 生成错峰演绎的真实拍卖时间轴
    # ------------------------------------------------------------------
    async def submit_painting(
        self,
        game_id: str,
        image_data_url: str,
        telemetry: CanvasTelemetry,
        artwork_title: str = "",
        curator_tag: str = "整活抽象",
        use_buffs: Optional[list[str]] = None,
    ) -> AuctionSession:
        session = self.sessions[game_id]
        if session.phase != GamePhase.DRAWING:
            raise ValueError("当前不在作画阶段")

        lot = self._current_lot(session)
        prompt = self._resolve_prompt(session, lot)
        rng = self._rng(game_id)
        cfg = self._cfg(game_id)

        # Validate & consume selected single-lot buffs (deduplicated)
        applied_buffs: list[str] = []
        for b in dict.fromkeys(use_buffs or []):
            if b in session.inventory and session.inventory[b] > 0:
                session.inventory[b] -= 1
                applied_buffs.append(b)
        if telemetry.used_ghost_painter and "ghost_painter" not in applied_buffs:
            if session.inventory.get("ghost_painter", 0) > 0:
                session.inventory["ghost_painter"] -= 1
                applied_buffs.append("ghost_painter")

        lot.buffs_used = applied_buffs
        lot.artwork_title = (artwork_title or "").strip()[:14] or f"《{prompt.title[:10]}》"
        lot.curator_tag = curator_tag if curator_tag in CURATOR_TAGS else "整活抽象"
        lot.image_data_url = image_data_url
        lot.telemetry = telemetry

        # Step 1: Single-pass Multimodal VLM Appraisal (or telemetry fallback)
        appraisal = await appraise_painting(cfg, prompt, image_data_url, telemetry, rng)
        lot.appraisal = appraisal
        if appraisal.engine_mode == "live_vlm":
            session.metrics.vlm_calls_live += 1
        else:
            session.metrics.vlm_calls_fallback += 1

        # X-Ray Vision record
        session.xray_traces.append(
            XRayRecord(
                step_id=self._uid("xr"),
                stage_num=session.stage_num,
                lot_num=lot.global_lot_index,
                stage="vision_appraisal",
                actor_id="vision_critic",
                actor_name="多模态鉴画官",
                engine_mode=appraisal.engine_mode,
                inner_thought=f"画风「{appraisal.abstract_vibe}」· 还原度 {appraisal.resemblance_score}/100 · 基准 ¥{appraisal.base_intrinsic_value}",
                brain_draft=appraisal.visual_description,
                mouth_output=appraisal.visual_description,
                rule_checks=[
                    appraisal.raw_vlm_note,
                    f"遥测：{telemetry.stroke_count}笔 / 覆盖{telemetry.ink_coverage_pct:.1f}% / {telemetry.color_count}色 / 凌乱{telemetry.chaos_index:.2f}",
                    f"生效增益：{', '.join(applied_buffs) or '无'}",
                    f"场次词条：{session.stage_modifier.icon + session.stage_modifier.name + ' (' + session.stage_modifier.short_rule + ')' if session.stage_modifier else '常规场'}",
                ],
                rule_blocked=telemetry.is_blank,
                latency_ms=appraisal.latency_ms,
            )
        )

        # Step 2: Strict individual evaluation for all 4 seated judges!
        effective_strictness = self._effective_lot_threshold(session, applied_buffs, telemetry.used_gold_foil)
        judge_ceilings: dict[str, int] = {}
        judge_reasons: dict[str, list[str]] = {}
        interested_judges: list[CollectorState] = []
        refused_judges: list[CollectorState] = []

        # Ghost painter bust gamble (22% chance sharp critic catches fake!)
        ghost_busted = False
        busted_by: Optional[CollectorState] = None
        if "ghost_painter" in applied_buffs:
            sharp = [c for c in session.collectors if c.collector_id in ("ajing", "laolin", "qianlao")]
            if sharp and rng.random() < 0.22:
                ghost_busted = True
                busted_by = rng.choice(sharp)
                lot.ghost_busted = True

        for col in session.collectors:
            if "champagne" in applied_buffs:
                col.fomo = clamp(col.fomo + 20)
            interest, mult, reasons = compute_strict_judge_interest(
                col, telemetry, appraisal, prompt, lot.curator_tag, applied_buffs, session.stage_modifier
            )
            if ghost_busted:
                interest = max(10, interest - 38)
                mult *= 0.45
                reasons.append("🚨枪手代笔被现场识破！估价腰斩")

            col.interest_score = interest
            judge_reasons[col.collector_id] = reasons

            # STRICT REFUSAL GATE: If judge dislikes it, they REFUSE to bid ¥0!
            if interest < effective_strictness:
                col.refused_lot = True
                judge_ceilings[col.collector_id] = 0
                refused_judges.append(col)
                session.metrics.strict_refusals_total += 1
            else:
                col.refused_lot = False
                # Scale valuation smoothly with interest surplus & stage scale
                st_scale = float(get_stage_config(session.stage_num)["budget_scale"])
                surplus_factor = 0.55 + ((interest - effective_strictness) / 55.0)
                ceiling = int(appraisal.base_intrinsic_value * mult * surplus_factor * st_scale * rng.uniform(0.85, 1.12))
                ceiling = min(col.budget, round_to_step(max(200, ceiling), 50))
                judge_ceilings[col.collector_id] = ceiling
                if ceiling >= max(150, int(lot.reserve_price * 0.55)):
                    interested_judges.append(col)
                else:
                    col.refused_lot = True
                    refused_judges.append(col)
                    session.metrics.strict_refusals_total += 1

        # Step 3: Build theatrical paced AuctionBeats timeline (staggered ~2.1s per beat!)
        beats: list[AuctionBeat] = []
        running_high = 0
        running_leader: Optional[CollectorState] = None

        # Opening auctioneer plaque call
        buff_tag = "✨鎏金画框加持 · " if "gold_frame" in applied_buffs else ""
        mod_tag = f"【{session.stage_modifier.icon}{session.stage_modifier.name}】" if session.stage_modifier and lot.lot_in_stage == 1 else ""
        beats.append(
            AuctionBeat(
                beat_id=self._uid("b"),
                actor_id="auctioneer",
                actor_name="拍卖官",
                avatar_color="#f5c542",
                beat_type="opening",
                anim_state="talking",
                speech=f"{mod_tag}{buff_tag}拍品 {lot.artwork_title}（{lot.curator_tag}）开拍！",
                delay_ms=700,
            )
        )

        # Optional dramatic Ghost Painter bust beat!
        if ghost_busted and busted_by:
            b_speech = f"我要验牌！这画功根本不是你画的，请枪手了吧！"
            bust_xr_id = self._uid("xr")
            bust_meme = match_meme(b_speech, seed_idx=len(session.history))
            session.xray_traces.append(
                XRayRecord(
                    step_id=bust_xr_id,
                    stage_num=session.stage_num,
                    lot_num=lot.global_lot_index,
                    stage="ghost_bust_check",
                    actor_id=busted_by.collector_id,
                    actor_name=busted_by.name,
                    engine_mode="anti_fraud_inspector",
                    inner_thought=f"{busted_by.name} 识破枪手代笔（22% 概率命中），触发验牌惩罚！",
                    interest_score=busted_by.interest_score,
                    strictness_threshold=effective_strictness,
                    proposed_bid=0,
                    approved_bid=0,
                    rule_blocked=True,
                    brain_draft=b_speech,
                    mouth_output=b_speech,
                    living_human_score=98,
                    rule_checks=[
                        "22% 验牌概率命中：枪手代笔识破",
                        "惩罚生效：全体评委兴趣 -38，心理估价 ×0.45",
                    ],
                    meme_hit=bust_meme,
                )
            )
            b_beat = AuctionBeat(
                beat_id=self._uid("b"),
                actor_id=busted_by.collector_id,
                actor_name=busted_by.name,
                avatar_color=busted_by.avatar_color,
                beat_type="ghost_busted",
                anim_state="angry",
                speech=b_speech,
                sticker_id="verify_card",
                delay_ms=1900,
                voice_pitch=busted_by.voice_pitch,
                voice_rate=busted_by.voice_rate,
                living_human_score=98,
                xray_step_id=bust_xr_id,
                taste_reason="枪手代笔当场识破 (-38兴趣/×0.45)",
            )
            beats.append(b_beat)
            session.metrics.meme_hits_total += 1
            session.metrics.rule_blocks_total += 1

        # Optional 1-2 short live LLM critiques (parallel, crisp <=24 chars!) when VLM/LLM key is active
        visual_detail = format_visual_detail(telemetry, appraisal)
        sucker_note = self._find_prev_sucker_note(session)
        llm_lines: dict[str, str] = {}
        if cfg.is_live_enabled:
            llm_lines = await self._fetch_short_llm_reactions(
                session, lot, prompt, appraisal, judge_ceilings, cfg, sucker_note
            )

        # Interleave rejections (strict ¥0!) and opening bids naturally
        rng.shuffle(refused_judges)
        interested_judges.sort(key=lambda c: judge_ceilings[c.collector_id])

        # Beat A: First critic who dislikes it immediately reacts (shows strict taste!)
        if refused_judges:
            r0 = refused_judges[0]
            beats.append(self._make_reject_beat(
                session, lot, r0, judge_reasons[r0.collector_id], effective_strictness,
                llm_lines.get(r0.collector_id), rng, visual_detail=visual_detail, prev_beat=beats[-1] if beats else None,
            ))

        # Beat B: Opening bid from an interested judge!
        if interested_judges:
            opener = interested_judges[0]
            open_target = max(
                int(lot.reserve_price * 0.65),
                int(judge_ceilings[opener.collector_id] * rng.uniform(0.45, 0.62)),
            )
            bid_val, blocked, checks = validate_and_clamp_bid(opener, open_target, running_high, lot.reserve_price)
            if blocked:
                session.metrics.rule_blocks_total += 1
            if bid_val > 0:
                running_high = bid_val
                running_leader = opener
                opener.current_lot_bid = bid_val
                beats.append(
                    self._make_bid_beat(
                        session, lot, opener, bid_val, None, judge_ceilings[opener.collector_id],
                        effective_strictness, checks, judge_reasons[opener.collector_id],
                        llm_lines.get(opener.collector_id), rng, is_raise=False, prev_bid=0,
                        visual_detail=visual_detail, prev_beat=beats[-1] if beats else None, sucker_note=sucker_note,
                    )
                )

        # Beat C: Another refusing judge chimes in — either roasting the painting OR mocking the bidder (pure banter!)
        for r_other in refused_judges[1:3]:
            if running_leader and rng.random() < 0.65:
                beats.append(self._make_banter_beat(
                    session, lot, r_other, running_leader, running_high, rng,
                    visual_detail=visual_detail, sucker_note=sucker_note,
                ))
            else:
                beats.append(self._make_reject_beat(
                    session, lot, r_other, judge_reasons[r_other.collector_id], effective_strictness,
                    llm_lines.get(r_other.collector_id), rng, visual_detail=visual_detail, prev_beat=beats[-1] if beats else None,
                ))

        # Beat D: Genuine Bidding War between multiple interested judges (up to 5 counter-raises!)
        if len(interested_judges) >= 2 and running_leader:
            war_rounds = 0
            surge_used_in_lot = False
            while war_rounds < 5:
                war_rounds += 1
                step = min_bid_increment(running_high, lot.reserve_price)
                challengers = [
                    c for c in interested_judges
                    if c.collector_id != running_leader.collector_id
                    and judge_ceilings[c.collector_id] >= running_high + step
                    and c.budget >= running_high + step
                ]
                if not challengers:
                    break
                challenger = max(
                    challengers,
                    key=lambda c: judge_ceilings[c.collector_id] + c.rivalry_map.get(running_leader.collector_id, 25) * 8,
                )
                rival_score = challenger.rivalry_map.get(running_leader.collector_id, 25)
                can_surge = (
                    not surge_used_in_lot
                    and challenger.interest_score >= effective_strictness + 14
                    and (challenger.fomo >= 65 or rival_score >= 48)
                    and judge_ceilings[challenger.collector_id] >= running_high + step * 3
                    and challenger.budget >= running_high + step * 3
                )
                if can_surge and rng.random() < 0.42:
                    jump = rng.choice([3, 4])
                    surge_used_in_lot = True
                else:
                    jump = rng.choice([1, 1, 2]) if challenger.fomo >= 55 else 1
                proposed = min(judge_ceilings[challenger.collector_id], running_high + step * jump)
                bid_val, blocked, checks = validate_and_clamp_bid(challenger, proposed, running_high, lot.reserve_price)
                if blocked:
                    session.metrics.rule_blocks_total += 1
                if bid_val <= running_high:
                    break

                prev_high = running_high
                prev_leader = running_leader
                running_high = bid_val
                running_leader = challenger
                challenger.current_lot_bid = bid_val
                beats.append(
                    self._make_bid_beat(
                        session, lot, challenger, bid_val, prev_leader, judge_ceilings[challenger.collector_id],
                        effective_strictness, checks, judge_reasons[challenger.collector_id],
                        None, rng, is_raise=True, prev_bid=prev_high,
                        visual_detail=visual_detail, prev_beat=beats[-1] if beats else None, sucker_note=sucker_note,
                    )
                )
                # Occasionally insert a spectator meme banter beat mid-war!
                if war_rounds == 2 and refused_judges and rng.random() < 0.6:
                    spectator = rng.choice(refused_judges)
                    beats.append(self._make_banter_beat(
                        session, lot, spectator, challenger, running_high, rng,
                        visual_detail=visual_detail, sucker_note=sucker_note,
                    ))

        # If NO ONE bid at all -> dramatic silence warning!
        if running_high == 0:
            beats.append(
                AuctionBeat(
                    beat_id=self._uid("b"),
                    actor_id="auctioneer",
                    actor_name="拍卖官",
                    avatar_color="#fb7185",
                    beat_type="critique",
                    anim_state="talking",
                    speech="全场冷场无人举牌！快试着用🔦聚光灯盯住一位评委救场！",
                    delay_ms=1800,
                )
            )

        lot.beats = beats
        lot.highest_bid = running_high
        lot.highest_bidder_id = running_leader.collector_id if running_leader else None
        lot.highest_bidder_name = running_leader.name if running_leader else None
        if beats:
            win_beat = (
                next(
                    (
                        b
                        for b in reversed(beats)
                        if b.actor_id == running_leader.collector_id and b.bid_amount > 0
                    ),
                    None,
                )
                if running_leader
                else None
            )
            chosen_quote_beat = win_beat or next(
                (b for b in beats if b.actor_id != "auctioneer"),
                beats[0],
            )
            lot.best_quote = f"{chosen_quote_beat.actor_name}：「{chosen_quote_beat.speech}」"

        for b in beats:
            self._record_history(session, lot, b)

        session.phase = GamePhase.AUCTION_LIVE
        return session

    def _find_prev_sucker_note(self, session: AuctionSession) -> str:
        settled = [l for l in session.lots[:-1] if l.settled and l.sold and l.highest_bidder_name]
        if not settled:
            return ""
        last = settled[-1]
        t = short_title(last.artwork_title or last.prompt_title, 5)
        return f"上幅{t}花¥{last.highest_bid:,}还不够"

    async def _fetch_short_llm_reactions(
        self,
        session: AuctionSession,
        lot: LotRecord,
        prompt: CommissionPrompt,
        appraisal: Any,
        ceilings: dict[str, int],
        cfg: VLMConfig,
        sucker_note: str = "",
    ) -> dict[str, str]:
        """当接入魔搭 Qwen/本地大模型时，一次聚合生成 4 位评委活人接茬互怼（注入 dsh_pet 口语规范）。"""
        roster = "\n".join(
            f"- {c.collector_id}({c.name}, {c.title}, 喜好:{c.taste_short}, 状态:{'愿意出价' if ceilings[c.collector_id]>0 else '不喜欢拒拍0元'})"
            for c in session.collectors
        )
        sys_p = (
            "你是熟人群聊口语对话编剧，负责写拍卖场 4 位活人评委对画作的实时接茬互怼（每人 8~24 字）。"
            "铁律：紧扣画名和画面真实细节，后说话的人尽量顺嘴怼前一位或提上幅冤大头；"
            "严禁冒号总分结构、严禁虽然但是、严禁客服腔和影评腔、句尾不加句号、不堆波浪号。只输出 JSON。\n"
            f"{MOUTH_EXAMPLES_FEWSHOT}"
        )
        usr_p = (
            f"命题：{prompt.title}；画作名：{lot.artwork_title}（{lot.curator_tag}）；"
            f"视觉实况：{appraisal.visual_description}；槽点：{appraisal.roast_hooks}"
            f"{'；前情记忆：' + sucker_note if sucker_note else ''}\n"
            f"四位评委：\n{roster}\n"
            '输出 JSON：{"评委id":"8~24字活人短句", ...}'
        )
        parsed, _ = await call_collector_llm_json(cfg, sys_p, usr_p, temperature=0.88, max_tokens=240)
        if not parsed:
            session.metrics.llm_calls_fallback += 1
            return {}
        session.metrics.llm_calls_live += 1
        out: dict[str, str] = {}
        for c in session.collectors:
            val = parsed.get(c.collector_id)
            if isinstance(val, str) and len(val.strip()) >= 4:
                out[c.collector_id] = val.strip()[:28]
        return out

    def _make_reject_beat(
        self,
        session: AuctionSession,
        lot: LotRecord,
        col: CollectorState,
        reasons: list[str],
        threshold: int,
        llm_override: Optional[str],
        rng: random.Random,
        visual_detail: str = "",
        prev_beat: Optional[AuctionBeat] = None,
    ) -> AuctionBeat:
        spec = COLLECTOR_BY_ID[col.collector_id]
        ctx_line = None
        if not llm_override and rng.random() < 0.72:
            ctx_line = compose_living_banter(
                mode="reject",
                collector_id=col.collector_id,
                artwork_title=lot.artwork_title or lot.prompt_title,
                visual_detail=visual_detail or "这画风",
                prev_speaker_id=prev_beat.actor_id if prev_beat and prev_beat.actor_id != "auctioneer" else "",
                prev_speaker_name=prev_beat.actor_name if prev_beat and prev_beat.actor_id != "auctioneer" else "",
                prev_beat_type=prev_beat.beat_type if prev_beat else "",
                rng=rng,
            )
        raw = llm_override or ctx_line or rng.choice(spec.reject_lines)
        mouth = wash_to_living_human(raw)
        if mouth.was_washed:
            session.metrics.cliches_washed_total += 1
        anim = "bored" if col.collector_id in ("juzuo", "xiaochen") else "disgusted"
        sticker = "just_this" if rng.random() < 0.35 else None
        if sticker:
            session.metrics.meme_hits_total += 1
        xr_id = self._uid("xr")
        session.xray_traces.append(
            XRayRecord(
                step_id=xr_id,
                stage_num=session.stage_num,
                lot_num=lot.global_lot_index,
                stage="strict_reject",
                actor_id=col.collector_id,
                actor_name=col.name,
                engine_mode="live_llm" if llm_override else "strict_taste_engine",
                inner_thought=f"兴趣分 {col.interest_score} < 本关门槛 {threshold}，严格拒绝出价！依据：{'; '.join(reasons)}",
                interest_score=col.interest_score,
                strictness_threshold=threshold,
                proposed_bid=0,
                approved_bid=0,
                brain_draft=mouth.brain_draft,
                mouth_output=mouth.mouth_output,
                cliches_detected=mouth.cliches_found,
                living_human_score=mouth.living_human_score,
                rule_checks=[f"严格品味门控触发：{col.interest_score} < {threshold} ➔ 拒拍 ¥0"],
            )
        )
        return AuctionBeat(
            beat_id=self._uid("b"),
            actor_id=col.collector_id,
            actor_name=col.name,
            avatar_color=col.avatar_color,
            beat_type="reject",
            anim_state=anim,
            speech=mouth.mouth_output,
            bid_amount=0,
            sticker_id=sticker,
            delay_ms=2000,
            voice_pitch=col.voice_pitch,
            voice_rate=col.voice_rate,
            living_human_score=mouth.living_human_score,
            xray_step_id=xr_id,
            taste_reason=reasons[0] if reasons else f"兴趣 {col.interest_score} < 门槛 {threshold}",
        )

    def _make_banter_beat(
        self,
        session: AuctionSession,
        lot: LotRecord,
        speaker: CollectorState,
        rival: CollectorState,
        rival_bid: int,
        rng: random.Random,
        visual_detail: str = "",
        sucker_note: str = "",
    ) -> AuctionBeat:
        spec = COLLECTOR_BY_ID[speaker.collector_id]
        ctx_line = None
        if rng.random() < 0.78:
            ctx_line = compose_living_banter(
                mode="banter",
                collector_id=speaker.collector_id,
                artwork_title=lot.artwork_title or lot.prompt_title,
                visual_detail=visual_detail or "这几笔",
                rival_name=rival.name,
                rival_bid=rival_bid,
                sucker_note=sucker_note,
                rng=rng,
            )
        raw = ctx_line or rng.choice(spec.banter_lines).format(rival=rival.name, r_bid=f"{rival_bid:,}")
        mouth = wash_to_living_human(raw)
        meme_hit = match_meme(mouth.mouth_output, seed_idx=len(session.history))
        sticker = meme_hit.sticker_id if meme_hit else (rng.choice(spec.preferred_stickers) if rng.random() < 0.55 else None)
        if sticker:
            session.metrics.meme_hits_total += 1
        return AuctionBeat(
            beat_id=self._uid("b"),
            actor_id=speaker.collector_id,
            actor_name=speaker.name,
            avatar_color=speaker.avatar_color,
            beat_type="banter",
            anim_state="talking",
            speech=mouth.mouth_output,
            bid_amount=0,
            sticker_id=sticker,
            target_actor_id=rival.collector_id,
            delay_ms=2000,
            voice_pitch=speaker.voice_pitch,
            voice_rate=speaker.voice_rate,
            living_human_score=mouth.living_human_score,
        )

    def _make_bid_beat(
        self,
        session: AuctionSession,
        lot: LotRecord,
        col: CollectorState,
        bid_val: int,
        prev_leader: Optional[CollectorState],
        ceiling: int,
        threshold: int,
        checks: list[str],
        reasons: list[str],
        llm_override: Optional[str],
        rng: random.Random,
        is_raise: bool,
        prev_bid: int = 0,
        visual_detail: str = "",
        prev_beat: Optional[AuctionBeat] = None,
        sucker_note: str = "",
    ) -> AuctionBeat:
        spec = COLLECTOR_BY_ID[col.collector_id]
        cb = find_rivalry_callback(session, col, prev_leader.collector_id if prev_leader else None)
        if cb is None:
            already_patroled = any(
                xr.lot_num == lot.global_lot_index
                and xr.actor_id == col.collector_id
                and xr.memory_callback is not None
                for xr in session.xray_traces
            )
            if not already_patroled:
                cb = find_patron_callback(session, col)
        if cb:
            session.metrics.memory_callbacks_total += 1

        delta = max(0, bid_val - prev_bid)
        surge = is_bid_surge(prev_bid, bid_val, lot.reserve_price)

        if llm_override and not is_raise:
            raw = f"{llm_override}，¥{bid_val:,}" if str(bid_val) not in llm_override else llm_override
        elif is_raise and prev_leader:
            ctx_raise = None
            if rng.random() < 0.68:
                ctx_raise = compose_living_banter(
                    mode="raise",
                    collector_id=col.collector_id,
                    artwork_title=lot.artwork_title or lot.prompt_title,
                    visual_detail=visual_detail or "这画风",
                    bid_val=bid_val,
                    rival_name=prev_leader.name,
                    sucker_note=sucker_note,
                    rng=rng,
                )
            raw = ctx_raise or rng.choice(spec.raise_lines).format(bid=f"{bid_val:,}", rival=prev_leader.name)
        else:
            ctx_bid = None
            if rng.random() < 0.68:
                ctx_bid = compose_living_banter(
                    mode="bid",
                    collector_id=col.collector_id,
                    artwork_title=lot.artwork_title or lot.prompt_title,
                    visual_detail=visual_detail or "这几笔",
                    bid_val=bid_val,
                    prev_speaker_id=prev_beat.actor_id if prev_beat and prev_beat.actor_id != "auctioneer" else "",
                    prev_speaker_name=prev_beat.actor_name if prev_beat and prev_beat.actor_id != "auctioneer" else "",
                    prev_beat_type=prev_beat.beat_type if prev_beat else "",
                    rng=rng,
                )
            raw = ctx_bid or rng.choice(spec.bid_lines).format(bid=f"{bid_val:,}")

        mouth = wash_to_living_human(raw)
        if mouth.was_washed:
            session.metrics.cliches_washed_total += 1
        col.living_score_avg = int(round(col.living_score_avg * 0.6 + mouth.living_human_score * 0.4))

        meme_hit = match_meme(mouth.mouth_output, seed_idx=len(session.history))
        sticker = meme_hit.sticker_id if meme_hit else (rng.choice(spec.preferred_stickers) if (surge and rng.random() < 0.55) else None)
        if sticker:
            session.metrics.meme_hits_total += 1

        xr_id = self._uid("xr")
        session.xray_traces.append(
            XRayRecord(
                step_id=xr_id,
                stage_num=session.stage_num,
                lot_num=lot.global_lot_index,
                stage="surge_raise" if surge else ("rivalry_raise" if is_raise else "opening_bid"),
                actor_id=col.collector_id,
                actor_name=col.name,
                engine_mode="live_llm" if (llm_override and not is_raise) else "tactical_auction_engine",
                inner_thought=f"兴趣 {col.interest_score} >= 门槛 {threshold}，心理上限 ¥{ceiling}｜{'; '.join(reasons)}",
                interest_score=col.interest_score,
                strictness_threshold=threshold,
                proposed_bid=bid_val,
                approved_bid=bid_val,
                brain_draft=mouth.brain_draft,
                mouth_output=mouth.mouth_output,
                cliches_detected=mouth.cliches_found,
                living_human_score=mouth.living_human_score,
                rule_checks=checks,
                meme_hit=meme_hit,
                memory_callback=cb,
            )
        )

        return AuctionBeat(
            beat_id=self._uid("b"),
            actor_id=col.collector_id,
            actor_name=col.name,
            avatar_color=col.avatar_color,
            beat_type="rivalry" if is_raise else "bid",
            anim_state="hyped" if surge else "bidding",
            speech=mouth.mouth_output,
            bid_amount=bid_val,
            bid_delta=delta,
            is_surge=surge,
            sticker_id=sticker,
            target_actor_id=prev_leader.collector_id if prev_leader else None,
            memory_callback=cb,
            delay_ms=2250,
            voice_pitch=col.voice_pitch,
            voice_rate=col.voice_rate,
            living_human_score=mouth.living_human_score,
            xray_step_id=xr_id,
            taste_reason=reasons[0] if reasons else f"兴趣 {col.interest_score} ≥ 门槛 {threshold}",
        )

    # ------------------------------------------------------------------
    # 3. 实时拍卖场自然交互：🔦 聚光灯点名 / 🔔 拍卖官催拍（零打字负担！）
    # ------------------------------------------------------------------
    def spotlight_judge(self, game_id: str, collector_id: str, xray: bool = False) -> dict[str, Any]:
        """把舞台聚光灯打向指定评委，逼其当场表态或被激出最后一秒加价！"""
        session = self.sessions[game_id]
        if session.phase != GamePhase.AUCTION_LIVE:
            raise ValueError("当前不在实时拍卖阶段")
        if session.spotlight_left <= 0:
            raise ValueError("本幅拍品的聚光灯机会已用完")

        lot = self._current_lot(session)
        col = next((c for c in session.collectors if c.collector_id == collector_id), None)
        if not col:
            raise ValueError("未找到该评委")

        rng = self._rng(game_id)
        spec = COLLECTOR_BY_ID[col.collector_id]
        session.spotlight_left -= 1

        step = min_bid_increment(lot.highest_bid, lot.reserve_price)
        used_foil = bool(lot.telemetry and lot.telemetry.used_gold_foil)
        threshold = self._effective_lot_threshold(session, lot.buffs_used, used_foil)

        # Can spotlight nudge them into a clutch bid?
        # Works if: not already leader, has budget, and interest isn't rock bottom (within 14 pts of threshold or above!)
        can_nudge = (
            col.collector_id != lot.highest_bidder_id
            and col.budget >= (lot.highest_bid + step if lot.highest_bid > 0 else int(lot.reserve_price * 0.65))
            and col.interest_score >= threshold - 14
            and not (lot.telemetry and lot.telemetry.is_blank and col.collector_id != "laolin")
        )

        new_beats: list[AuctionBeat] = []
        proposed = 0
        approved_bid = 0
        blocked = False
        checks: list[str] = []

        if can_nudge and (col.interest_score >= threshold or rng.random() < 0.65):
            prev_high = lot.highest_bid
            spot_jump = rng.choice([1, 2, 3]) if (col.interest_score >= threshold + 14 or col.fomo >= 72) else rng.choice([1, 2])
            proposed = (prev_high + step * spot_jump) if prev_high > 0 else round_to_step(int(lot.reserve_price * 0.8), 50)
            bid_val, blocked, checks = validate_and_clamp_bid(col, proposed, prev_high, lot.reserve_price)
            if blocked:
                session.metrics.rule_blocks_total += 1
            if bid_val > prev_high:
                was_refused = col.refused_lot
                approved_bid = bid_val
                delta = max(0, bid_val - prev_high)
                surge = is_bid_surge(prev_high, bid_val, lot.reserve_price)
                col.refused_lot = False
                if was_refused:
                    col.interest_score = max(col.interest_score, threshold)
                col.fomo = clamp(col.fomo + 14)
                col.current_lot_bid = bid_val
                lot.highest_bid = bid_val
                lot.highest_bidder_id = col.collector_id
                lot.highest_bidder_name = col.name
                raw_speech = rng.choice(spec.spotlight_bid_lines).format(bid=f"{bid_val:,}")
                washed = wash_to_living_human(raw_speech)
                if washed.was_washed:
                    session.metrics.cliches_washed_total += 1
                meme_hit = match_meme(washed.mouth_output, seed_idx=len(session.history))
                xr_id = self._uid("xr")
                session.xray_traces.append(
                    XRayRecord(
                        step_id=xr_id,
                        stage_num=session.stage_num,
                        lot_num=lot.global_lot_index,
                        stage="spotlight_nudge",
                        actor_id=col.collector_id,
                        actor_name=col.name,
                        engine_mode="tactical_auction_engine",
                        inner_thought=f"聚光灯点名施压{'（🔥真香反水！）' if was_refused else ''}（兴趣 {col.interest_score} vs 门槛 {threshold}，FOMO升至 {col.fomo}）➔ 逼出加价 ¥{bid_val:,}",
                        interest_score=col.interest_score,
                        strictness_threshold=threshold,
                        proposed_bid=proposed,
                        approved_bid=bid_val,
                        rule_blocked=blocked,
                        brain_draft=washed.brain_draft,
                        mouth_output=washed.mouth_output,
                        cliches_detected=washed.cliches_found,
                        living_human_score=washed.living_human_score,
                        rule_checks=checks or [f"聚光灯{'反水' if was_refused else '施压'}激活出价 ¥{bid_val:,}"],
                        meme_hit=meme_hit,
                    )
                )
                b = AuctionBeat(
                    beat_id=self._uid("b"),
                    actor_id=col.collector_id,
                    actor_name=col.name,
                    avatar_color=col.avatar_color,
                    beat_type="spotlight",
                    anim_state="hyped" if surge else "bidding",
                    speech=washed.mouth_output,
                    bid_amount=bid_val,
                    bid_delta=delta,
                    is_surge=surge,
                    sticker_id=meme_hit.sticker_id if meme_hit else ("shut_up_money" if col.fomo >= 70 else "anxious"),
                    delay_ms=500,
                    voice_pitch=col.voice_pitch,
                    voice_rate=col.voice_rate,
                    living_human_score=washed.living_human_score,
                    xray_step_id=xr_id,
                    taste_reason=(
                        f"🔥 真香反水举牌 (兴趣 {col.interest_score})"
                        if was_refused
                        else f"聚光灯施压举牌 (兴趣 {col.interest_score})"
                    ),
                )
                session.metrics.meme_hits_total += 1
                lot.best_quote = f"{col.name}：「{b.speech}」"
                new_beats.append(b)
        if not new_beats:
            is_leader = col.collector_id == lot.highest_bidder_id
            raw_speech = (
                "我都领跑了别照我了，快落槌！"
                if is_leader
                else rng.choice(spec.spotlight_roast_lines)
            )
            washed = wash_to_living_human(raw_speech)
            if washed.was_washed:
                session.metrics.cliches_washed_total += 1
            meme_hit = match_meme(washed.mouth_output, seed_idx=len(session.history))
            xr_id = self._uid("xr")
            roast_reason = (
                "当前已是最高领跑者"
                if is_leader
                else f"兴趣 {col.interest_score} / 预算 ¥{col.budget:,} 未触发跟拍"
            )
            session.xray_traces.append(
                XRayRecord(
                    step_id=xr_id,
                    stage_num=session.stage_num,
                    lot_num=lot.global_lot_index,
                    stage="spotlight_nudge",
                    actor_id=col.collector_id,
                    actor_name=col.name,
                    engine_mode="tactical_auction_engine",
                    inner_thought=f"聚光灯打向 {col.name}（{roast_reason}，门槛 {threshold}）",
                    interest_score=col.interest_score,
                    strictness_threshold=threshold,
                    proposed_bid=proposed,
                    approved_bid=approved_bid,
                    rule_blocked=blocked,
                    brain_draft=washed.brain_draft,
                    mouth_output=washed.mouth_output,
                    cliches_detected=washed.cliches_found,
                    living_human_score=washed.living_human_score,
                    rule_checks=checks or [roast_reason],
                    meme_hit=meme_hit,
                )
            )
            b = AuctionBeat(
                beat_id=self._uid("b"),
                actor_id=col.collector_id,
                actor_name=col.name,
                avatar_color=col.avatar_color,
                beat_type="spotlight",
                anim_state="talking" if is_leader else "disgusted",
                speech=washed.mouth_output,
                bid_amount=0,
                sticker_id=meme_hit.sticker_id if meme_hit else ("sweating" if is_leader else "nonsense"),
                delay_ms=500,
                voice_pitch=col.voice_pitch,
                voice_rate=col.voice_rate,
                living_human_score=washed.living_human_score,
                xray_step_id=xr_id,
                taste_reason="" if is_leader else roast_reason,
            )
            if b.sticker_id:
                session.metrics.meme_hits_total += 1
            new_beats.append(b)

        lot.beats.extend(new_beats)
        for nb in new_beats:
            self._record_history(session, lot, nb)

        return {"new_beats": [b.model_dump() for b in new_beats], "state": self.serialize_view(game_id, xray=xray)}

    def urge_auction(self, game_id: str, xray: bool = False) -> dict[str, Any]:
        """🔔 拍卖官敲钟催拍（「最后机会！还有没有加价？」），刺激宿敌压哨绝杀！"""
        session = self.sessions[game_id]
        if session.phase != GamePhase.AUCTION_LIVE:
            raise ValueError("当前不在实时拍卖阶段")
        if session.urge_left <= 0:
            raise ValueError("本幅拍品已催拍过一次")

        lot = self._current_lot(session)
        rng = self._rng(game_id)
        session.urge_left -= 1

        step = min_bid_increment(lot.highest_bid, lot.reserve_price)
        used_foil = bool(lot.telemetry and lot.telemetry.used_gold_foil)
        threshold = self._effective_lot_threshold(session, lot.buffs_used, used_foil)

        candidates = [
            c for c in session.collectors
            if c.collector_id != lot.highest_bidder_id
            and not c.refused_lot
            and c.interest_score >= threshold
            and c.budget >= (lot.highest_bid + step if lot.highest_bid > 0 else lot.reserve_price)
        ]

        new_beats: list[AuctionBeat] = [
            AuctionBeat(
                beat_id=self._uid("b"),
                actor_id="auctioneer",
                actor_name="拍卖官",
                avatar_color="#f5c542",
                beat_type="urge",
                anim_state="talking",
                speech=f"🔔 最后倒计时！当前 ¥{lot.highest_bid:,}，还有没有压哨加价？",
                delay_ms=300,
            )
        ]

        bid_landed = False
        if candidates and rng.random() < 0.72:
            clutch = max(candidates, key=lambda c: c.interest_score + c.fomo)
            spec = COLLECTOR_BY_ID[clutch.collector_id]
            prev_high = lot.highest_bid
            urge_jump = rng.choice([1, 2, 3]) if clutch.fomo >= 68 else rng.choice([1, 2])
            proposed = (prev_high + step * urge_jump) if prev_high > 0 else lot.reserve_price
            bid_val, blocked, checks = validate_and_clamp_bid(clutch, proposed, prev_high, lot.reserve_price)
            if blocked:
                session.metrics.rule_blocks_total += 1
            if bid_val > prev_high:
                bid_landed = True
                delta = max(0, bid_val - prev_high)
                surge = is_bid_surge(prev_high, bid_val, lot.reserve_price)
                prev_name = lot.highest_bidder_name or "对面"
                clutch.fomo = clamp(clutch.fomo + 10)
                clutch.current_lot_bid = bid_val
                lot.highest_bid = bid_val
                lot.highest_bidder_id = clutch.collector_id
                lot.highest_bidder_name = clutch.name
                raw_speech = f"{'暴走截胡！' if surge else '压哨跟一手！'}{rng.choice(spec.raise_lines).format(bid=f'{bid_val:,}', rival=prev_name)}"
                washed = wash_to_living_human(raw_speech)
                if washed.was_washed:
                    session.metrics.cliches_washed_total += 1
                meme_hit = match_meme(washed.mouth_output, seed_idx=len(session.history))
                xr_id = self._uid("xr")
                session.xray_traces.append(
                    XRayRecord(
                        step_id=xr_id,
                        stage_num=session.stage_num,
                        lot_num=lot.global_lot_index,
                        stage="urge_clutch",
                        actor_id=clutch.collector_id,
                        actor_name=clutch.name,
                        engine_mode="tactical_auction_engine",
                        inner_thought=f"催拍敲钟激活压哨加价（兴趣 {clutch.interest_score} ≥ 门槛 {threshold}，FOMO={clutch.fomo}）➔ ¥{bid_val:,}",
                        interest_score=clutch.interest_score,
                        strictness_threshold=threshold,
                        proposed_bid=proposed,
                        approved_bid=bid_val,
                        rule_blocked=blocked,
                        brain_draft=washed.brain_draft,
                        mouth_output=washed.mouth_output,
                        cliches_detected=washed.cliches_found,
                        living_human_score=washed.living_human_score,
                        rule_checks=checks or [f"催拍压哨竞价成功 ¥{bid_val:,}"],
                        meme_hit=meme_hit,
                    )
                )
                urge_beat = AuctionBeat(
                        beat_id=self._uid("b"),
                        actor_id=clutch.collector_id,
                        actor_name=clutch.name,
                        avatar_color=clutch.avatar_color,
                        beat_type="rivalry",
                        anim_state="hyped" if surge else "bidding",
                        speech=washed.mouth_output,
                        bid_amount=bid_val,
                        bid_delta=delta,
                        is_surge=surge,
                        sticker_id=meme_hit.sticker_id if meme_hit else ("advantage" if surge else None),
                        delay_ms=1300,
                        voice_pitch=clutch.voice_pitch,
                        voice_rate=clutch.voice_rate,
                        living_human_score=washed.living_human_score,
                        xray_step_id=xr_id,
                        taste_reason=f"催拍压哨加价 (FOMO {clutch.fomo})",
                )
                new_beats.append(urge_beat)
                lot.best_quote = f"{clutch.name}：「{urge_beat.speech}」"
                session.metrics.meme_hits_total += 1

        if not bid_landed:
            silence_line = "全场鸦雀无声，看来已到各位藏家心理极限！"
            xr_id = self._uid("xr")
            session.xray_traces.append(
                XRayRecord(
                    step_id=xr_id,
                    stage_num=session.stage_num,
                    lot_num=lot.global_lot_index,
                    stage="urge_clutch",
                    actor_id="auctioneer",
                    actor_name="拍卖官",
                    engine_mode="tactical_auction_engine",
                    inner_thought=f"催拍敲钟未触发新出价（门槛 {threshold}，当前最高 ¥{lot.highest_bid:,}，可加价候选 {len(candidates)} 位）",
                    strictness_threshold=threshold,
                    proposed_bid=0,
                    approved_bid=0,
                    brain_draft=silence_line,
                    mouth_output=silence_line,
                    living_human_score=95,
                    rule_checks=[f"候选取舍：{len(candidates)} 位未突破心理上限"],
                )
            )
            new_beats.append(
                AuctionBeat(
                    beat_id=self._uid("b"),
                    actor_id="auctioneer",
                    actor_name="拍卖官",
                    avatar_color="#94a3b8",
                    beat_type="urge",
                    anim_state="talking",
                    speech=silence_line,
                    delay_ms=1100,
                    xray_step_id=xr_id,
                )
            )

        lot.beats.extend(new_beats)
        for nb in new_beats:
            self._record_history(session, lot, nb)

        return {"new_beats": [b.model_dump() for b in new_beats], "state": self.serialize_view(game_id, xray=xray)}

    def player_banter(
        self, game_id: str, meme_id: str = "", custom_line: str = "", xray: bool = False
    ) -> dict[str, Any]:
        """💬 零打字负担『活人嘴替/接梗反击』：玩家甩出热梗弹幕，触发评委即兴接梗回怼与FOMO波动！"""
        session = self.sessions[game_id]
        if session.phase != GamePhase.AUCTION_LIVE:
            raise ValueError("当前不在实时拍卖阶段")
        if session.banter_left <= 0:
            raise ValueError("本幅拍品的嘴替反击次数已用完")

        lot = self._current_lot(session)
        rng = self._rng(game_id)
        session.banter_left -= 1

        options = get_banter_options(lot.highest_bid, lot.artwork_title or lot.prompt_title, lot.ghost_busted)
        picked_opt = next((o for o in options if o["meme_id"] == meme_id), None)
        raw_player = (custom_line or "").strip() or (picked_opt["line"] if picked_opt else options[0]["line"])
        washed_player = wash_to_living_human(raw_player)

        meme_hit = match_meme(washed_player.mouth_output, seed_idx=len(session.history))
        if not meme_hit and meme_id:
            entry_by_id = get_entry_by_sticker(meme_id)
            if entry_by_id:
                meme_hit = match_meme(entry_by_id.canonical, seed_idx=len(session.history))

        entry = get_entry_by_sticker(meme_hit.sticker_id) if meme_hit else None
        if meme_hit:
            session.metrics.meme_hits_total += 1

        player_beat = AuctionBeat(
            beat_id=self._uid("b"),
            actor_id="player",
            actor_name=session.artist_name,
            avatar_color="#fde047",
            beat_type="player_banter",
            anim_state="talking",
            speech=washed_player.mouth_output[:32],
            sticker_id=meme_hit.sticker_id if meme_hit else None,
            delay_ms=260,
            living_human_score=washed_player.living_human_score,
        )

        # Pick best judge to clap back: non-leader with decent interest, or random seated judge
        used_foil = bool(lot.telemetry and lot.telemetry.used_gold_foil)
        threshold = self._effective_lot_threshold(session, lot.buffs_used, used_foil)
        step = min_bid_increment(lot.highest_bid, lot.reserve_price)
        non_leaders = [c for c in session.collectors if c.collector_id != lot.highest_bidder_id]
        last_banter_cid = next(
            (
                xr.actor_id
                for xr in reversed(session.xray_traces)
                if xr.lot_num == lot.global_lot_index and xr.stage == "player_banter_meme"
            ),
            "",
        )
        fresh_pool = [c for c in non_leaders if c.collector_id != last_banter_cid] if len(non_leaders) >= 2 else non_leaders
        responder_pool = fresh_pool or non_leaders
        responder = (
            max(responder_pool, key=lambda c: c.interest_score + c.fomo)
            if responder_pool
            else rng.choice(session.collectors)
        )

        if entry:
            responder.fomo = clamp(responder.fomo + entry.fomo_boost)
            responder.skepticism = clamp(responder.skepticism + entry.skepticism_delta)

        can_counter_bid = (
            responder.collector_id != lot.highest_bidder_id
            and not (lot.telemetry and lot.telemetry.is_blank and responder.collector_id != "laolin")
            and responder.interest_score >= threshold - 8
            and responder.budget >= (lot.highest_bid + step if lot.highest_bid > 0 else int(lot.reserve_price * 0.7))
        )

        did_bid = False
        was_refused = responder.refused_lot
        bid_val = 0
        delta = 0
        surge = False
        blocked = False
        checks: list[str] = []
        if can_counter_bid and rng.random() < 0.48:
            prev_high = lot.highest_bid
            proposed = (prev_high + step) if prev_high > 0 else round_to_step(int(lot.reserve_price * 0.75), 50)
            bid_val, blocked, checks = validate_and_clamp_bid(responder, proposed, prev_high, lot.reserve_price)
            if blocked:
                session.metrics.rule_blocks_total += 1
            if bid_val > prev_high:
                did_bid = True
                delta = bid_val - prev_high
                surge = is_bid_surge(prev_high, bid_val, lot.reserve_price)
                responder.refused_lot = False
                if was_refused:
                    responder.interest_score = max(responder.interest_score, threshold)
                responder.current_lot_bid = bid_val
                lot.highest_bid = bid_val
                lot.highest_bidder_id = responder.collector_id
                lot.highest_bidder_name = responder.name

        retort_raw = build_judge_meme_retort(
            responder.collector_id,
            responder.name,
            entry,
            did_bid=did_bid,
            new_bid=bid_val,
            seed_idx=len(session.history),
        )
        washed_retort = wash_to_living_human(retort_raw)
        if washed_retort.was_washed:
            session.metrics.cliches_washed_total += 1

        xr_id = self._uid("xr")
        banter_checks = checks or (
            [f"嘴替{'真香反水' if was_refused else '激将'}加价 ¥{bid_val:,}"]
            if did_bid
            else [f"嘴替接梗互动（兴趣 {responder.interest_score} vs 门槛 {threshold}）"]
        )
        session.xray_traces.append(
            XRayRecord(
                step_id=xr_id,
                stage_num=session.stage_num,
                lot_num=lot.global_lot_index,
                stage="player_banter_meme",
                actor_id=responder.collector_id,
                actor_name=responder.name,
                engine_mode="dsh_pet_meme_matcher",
                inner_thought=f"玩家甩梗「{washed_player.mouth_output}」➔ 命中 {meme_hit.canonical if meme_hit else '自由嘴替'}，FOMO={responder.fomo}",
                interest_score=responder.interest_score,
                strictness_threshold=threshold,
                proposed_bid=bid_val,
                approved_bid=bid_val,
                rule_blocked=blocked,
                brain_draft=retort_raw,
                mouth_output=washed_retort.mouth_output,
                cliches_detected=washed_retort.cliches_found,
                living_human_score=washed_retort.living_human_score,
                rule_checks=banter_checks,
                meme_hit=meme_hit,
            )
        )

        judge_beat = AuctionBeat(
            beat_id=self._uid("b"),
            actor_id=responder.collector_id,
            actor_name=responder.name,
            avatar_color=responder.avatar_color,
            beat_type="rivalry" if did_bid else "banter",
            anim_state="hyped" if surge else ("bidding" if did_bid else "talking"),
            speech=washed_retort.mouth_output,
            bid_amount=bid_val,
            bid_delta=delta,
            is_surge=surge,
            sticker_id=meme_hit.sticker_id if meme_hit else None,
            delay_ms=1150,
            voice_pitch=responder.voice_pitch,
            voice_rate=responder.voice_rate,
            living_human_score=washed_retort.living_human_score,
            xray_step_id=xr_id,
            taste_reason=("🔥 嘴替撬动真香反水" if was_refused else "接梗激将触发加价") if did_bid else "",
        )

        new_beats = [player_beat, judge_beat]
        if did_bid:
            lot.best_quote = f"{responder.name}：「{judge_beat.speech}」"
        lot.beats.extend(new_beats)
        for nb in new_beats:
            self._record_history(session, lot, nb)

        return {"new_beats": [b.model_dump() for b in new_beats], "state": self.serialize_view(game_id, xray=xray)}

    # ------------------------------------------------------------------
    # 4. 倒计时归零落槌结算（含提前达标过关 / 第3轮未达标失败！）
    # ------------------------------------------------------------------
    def settle_lot(self, game_id: str) -> AuctionSession:
        session = self.sessions[game_id]
        if session.phase != GamePhase.AUCTION_LIVE:
            raise ValueError("当前不在实时拍卖阶段")

        lot = self._current_lot(session)
        lot.settled = True

        if lot.highest_bid > 0 and lot.highest_bidder_id:
            winner = next((c for c in session.collectors if c.collector_id == lot.highest_bidder_id), None)
            if winner:
                price = min(lot.highest_bid, winner.budget)
                lot.highest_bid = price
                winner.budget -= price
                winner.won_lots += 1
                winner.mood = clamp(winner.mood + 12)
                lot.sold = True
                session.stage_revenue += price
                session.wallet_cash += price
                session.lifetime_revenue += price

                # Rivalry grudge for other bidders!
                for c in session.collectors:
                    if c.collector_id != winner.collector_id and c.current_lot_bid > 0:
                        c.rivalry_map[winner.collector_id] = clamp(c.rivalry_map.get(winner.collector_id, 28) + 26)
                session.memory_log.append(f"S{session.stage_num}-L{lot.lot_in_stage} {lot.artwork_title} ¥{price} -> {winner.name}")

        # Check Stage Clear vs Stage Fail using cumulative wallet_cash!
        if session.wallet_cash >= session.stage_quota:
            if not session.stage_cleared:
                session.stage_cleared = True
                session.stages_cleared_total += 1
            session.phase = GamePhase.LOT_RESULT
        elif session.lot_in_stage >= session.max_lots_per_stage:
            # 3 lots done and wallet cash STILL below target -> GAME OVER (Bankrupt!)
            shortfall = max(0, session.stage_quota - session.wallet_cash)
            session.game_over_reason = (
                f"第 {session.stage_num} 关 3 轮拍完手头现金仅 ¥{session.wallet_cash:,}，"
                f"距离目标 ¥{session.stage_quota:,} 还差 ¥{shortfall:,}，画室遗憾破产！"
            )
            self._finalize_certificate(session)
            session.phase = GamePhase.GAME_OVER
        else:
            session.phase = GamePhase.LOT_RESULT

        return session

    def continue_stage_lot(self, game_id: str) -> AuctionSession:
        """继续本关下一轮作画（若未达标必须继续，若已达标也可贪一幅赚外快！）。"""
        session = self.sessions[game_id]
        if session.phase != GamePhase.LOT_RESULT:
            raise ValueError("当前不在拍品结算阶段")
        if session.lot_in_stage >= session.max_lots_per_stage:
            return self.enter_shop(game_id)
        session.lot_in_stage += 1
        self._start_new_lot(session, self._rng(game_id))
        return session

    # ------------------------------------------------------------------
    # 5. 关间画材与黑科技商店 + 晋级下一关（花现金买道具直接拉远与下关目标距离！）
    # ------------------------------------------------------------------
    def enter_shop(self, game_id: str) -> AuctionSession:
        session = self.sessions[game_id]
        if session.phase not in (GamePhase.LOT_RESULT, GamePhase.SHOP):
            raise ValueError("当前不在拍品结算阶段，无法进入商店！")
        if not session.stage_cleared:
            raise ValueError("手头现金尚未达标，无法进入画材商店！")
        session.phase = GamePhase.SHOP
        return session

    def buy_shop_item(self, game_id: str, item_id: str) -> AuctionSession:
        session = self.sessions[game_id]
        if session.phase != GamePhase.SHOP:
            raise ValueError("当前不在商店阶段")
        spec = SHOP_BY_ID.get(item_id)
        if not spec:
            raise ValueError("商品不存在")
        if spec.category == "tool" and item_id in session.unlocked_tools:
            raise ValueError("该画材已永久解锁")
        if session.wallet_cash < spec.price:
            raise ValueError(f"手头现金不足（需要 ¥{spec.price:,}，当前 ¥{session.wallet_cash:,}）")

        session.wallet_cash -= spec.price
        session.metrics.shop_spent_total += spec.price

        if spec.category == "tool":
            session.unlocked_tools.append(item_id)
        else:
            session.inventory[item_id] = session.inventory.get(item_id, 0) + 1
        return session

    def advance_next_stage(self, game_id: str) -> AuctionSession:
        session = self.sessions[game_id]
        if session.phase not in (GamePhase.SHOP, GamePhase.LOT_RESULT):
            raise ValueError("当前无法进入下一关")
        if not session.stage_cleared:
            raise ValueError("本关尚未达标")

        rng = self._rng(game_id)
        session.stage_num += 1
        st_cfg = get_stage_config(session.stage_num)
        active_mod = session.next_stage_modifier or self._to_modifier_view(roll_stage_modifier(rng, session.stage_num))
        session.stage_modifier = active_mod
        next_exclude = active_mod.modifier_id if active_mod else None
        session.next_stage_modifier = self._to_modifier_view(roll_stage_modifier(rng, session.stage_num + 1, exclude_id=next_exclude))

        session.stage_name = str(st_cfg["name"])
        session.stage_quota = int(st_cfg["cash_target"])
        session.stage_revenue = 0
        session.stage_strictness = int(st_cfg["strictness"]) + (active_mod.strictness_delta if active_mod else 0)
        session.lot_in_stage = 1
        session.stage_cleared = False
        # Deal a fresh random quartet of 4 judges from the 8-character pool!
        session.collectors = self._spawn_collectors(session, rng)
        self._start_new_lot(session, rng)
        return session

    def cash_out_and_finish(self, game_id: str) -> AuctionSession:
        """通关后也可随时选择『见好就收 · 荣耀退休』签发终局真迹手账证！"""
        session = self.sessions[game_id]
        if session.phase == GamePhase.GAME_OVER and session.certificate is not None:
            return session
        session.game_over_reason = f"成功闯过 {session.stages_cleared_total} 关，携 ¥{session.wallet_cash:,} 现金荣耀退休！"
        self._finalize_certificate(session)
        session.phase = GamePhase.GAME_OVER
        return session

    def _finalize_certificate(self, session: AuctionSession) -> None:
        rev = session.lifetime_revenue
        cleared = session.stages_cleared_total
        if cleared >= 3 or rev >= 20000:
            rank = "苏富比连夜抢人 · 当代抽象画神"
        elif cleared >= 2 or rev >= 8000:
            rank = "玩转画材经济的 · 灵魂策展大师"
        elif cleared >= 1:
            rank = "破圈出道的 · 798 野生灵魂画手"
        else:
            rank = "交不起房租的 · 地下室火柴人"

        settled_lots = [l for l in session.lots if l.settled]
        sold_lots = [l for l in settled_lots if l.sold and l.highest_bid > 0 and l.highest_bidder_id]
        best_lot = max(settled_lots, key=lambda l: l.highest_bid) if settled_lots else session.lots[0]

        spent_by_judge: dict[str, int] = {}
        name_by_judge: dict[str, str] = {}
        for l in sold_lots:
            jid = l.highest_bidder_id or ""
            if jid:
                spent_by_judge[jid] = spent_by_judge.get(jid, 0) + l.highest_bid
                name_by_judge[jid] = l.highest_bidder_name or jid

        if spent_by_judge:
            top_patron_id = max(spent_by_judge, key=lambda k: spent_by_judge[k])
            top_patron_name = name_by_judge.get(top_patron_id, "神秘金主")
            top_patron_spent = spent_by_judge[top_patron_id]
        else:
            top_patron_id = ""
            top_patron_name = "暂无金主"
            top_patron_spent = 0

        refusals_by_judge: dict[str, int] = {}
        surge_count = 0
        banter_count = 0
        for l in session.lots:
            for b in l.beats:
                if b.beat_type in ("reject", "refusal") and b.actor_id:
                    refusals_by_judge[b.actor_id] = refusals_by_judge.get(b.actor_id, 0) + 1
                    name_by_judge.setdefault(b.actor_id, b.actor_name)
                if b.is_surge:
                    surge_count += 1
                if b.actor_id == "player":
                    banter_count += 1

        if refusals_by_judge:
            strictest_judge_id = max(refusals_by_judge, key=lambda k: refusals_by_judge[k])
            strictest_judge_name = name_by_judge.get(strictest_judge_id, strictest_judge_id)
            strictest_judge_refusals = refusals_by_judge[strictest_judge_id]
        else:
            strictest_judge_id = ""
            strictest_judge_name = "全员真香"
            strictest_judge_refusals = 0

        today = dt.date.today().strftime("%Y.%m.%d")
        diary = (
            f"笑死，今天全程围观{session.artist_name}一路闯了 {cleared} 关，累计拍出 ¥{rev:,}（还顺手在画材店剁手 ¥{session.metrics.shop_spent_total:,}）。"
            f"全场最离谱那幅是 {best_lot.artwork_title or best_lot.prompt_title}，居然被{best_lot.highest_bidder_name or '空气'}拍到 ¥{best_lot.highest_bid:,}！"
            f"中间评委们因为不对胃口直接拒拍了 {session.metrics.strict_refusals_total} 次，互甩热梗 {session.metrics.meme_hits_total} 次，活人味直接拉满。"
            f"行吧行吧，冲着这份真迹战绩，手账收藏证我阿鲸盖章认了，下回挑好颜料再来杀穿全场！"
        )

        session.certificate = AuctionCertificate(
            title="灵魂画手拍卖行 · 真迹收藏手账证",
            date_label=today,
            artist_name=session.artist_name,
            artist_rank=rank,
            stages_cleared=cleared,
            total_lifetime_revenue=rev,
            ending_wallet_cash=session.wallet_cash,
            most_expensive_lot=f"{best_lot.artwork_title or best_lot.prompt_title}(¥{best_lot.highest_bid:,})",
            top_patron_id=top_patron_id,
            top_patron_name=top_patron_name,
            top_patron_spent=top_patron_spent,
            strictest_judge_id=strictest_judge_id,
            strictest_judge_name=strictest_judge_name,
            strictest_judge_refusals=strictest_judge_refusals,
            best_lot_buyer_id=(best_lot.highest_bidder_id or "") if best_lot.sold else "",
            roast_diary=diary,
            highlights=[
                f"闯关战绩：连克 {cleared} 关 ｜ 历史总成交额 ¥{rev:,} ｜ 结余现金 ¥{session.wallet_cash:,}",
                f"全场标王：{best_lot.artwork_title or best_lot.prompt_title} — ¥{best_lot.highest_bid:,}",
                f"严格品味拒拍 {session.metrics.strict_refusals_total} 次 · 规则硬拦截 {session.metrics.rule_blocks_total} 次 · 热梗 {session.metrics.meme_hits_total} 次",
            ],
            stats_summary={
                "stages_cleared": cleared,
                "lifetime_revenue": rev,
                "wallet_cash": session.wallet_cash,
                "shop_spent": session.metrics.shop_spent_total,
                "strict_refusals": session.metrics.strict_refusals_total,
                "meme_hits": session.metrics.meme_hits_total,
                "memory_callbacks": session.metrics.memory_callbacks_total,
                "cliches_washed": session.metrics.cliches_washed_total,
                "rule_blocks": session.metrics.rule_blocks_total,
                "surges": surge_count,
                "banters": banter_count,
            },
        )

    # ------------------------------------------------------------------
    # 6. 前端完整视图序列化
    # ------------------------------------------------------------------
    def _build_shop_views(self, session: AuctionSession) -> list[dict[str, Any]]:
        views: list[dict[str, Any]] = []
        for spec in SHOP_CATALOG:
            owned = spec.category == "tool" and spec.item_id in session.unlocked_tools
            qty = session.inventory.get(spec.item_id, 0) if spec.category == "consumable" else (1 if owned else 0)
            views.append(
                ShopItemView(
                    item_id=spec.item_id,
                    name=spec.name,
                    icon=spec.icon,
                    category=spec.category,
                    price=spec.price,
                    desc=spec.desc,
                    stat_badges=list(spec.stat_badges),
                    owned=owned,
                    quantity=qty,
                    affordable=(not owned and session.wallet_cash >= spec.price),
                ).model_dump()
            )
        return views

    def serialize_view(self, game_id: str, xray: bool = False) -> dict[str, Any]:
        session = self.sessions[game_id]
        cur_lot = self._current_lot(session)
        next_stage_cfg = get_stage_config(session.stage_num + 1)

        # Showcase top 3 settled paintings for certificate modal
        gallery_lots = sorted([l for l in session.lots if l.image_data_url], key=lambda l: l.highest_bid, reverse=True)[:3]

        return {
            "game_id": session.game_id,
            "artist_name": session.artist_name,
            "phase": session.phase.value,
            "stage_num": session.stage_num,
            "stage_name": session.stage_name,
            "stage_quota": session.stage_quota,
            "stage_revenue": session.stage_revenue,
            "stage_strictness": session.stage_strictness,
            "lot_in_stage": session.lot_in_stage,
            "max_lots_per_stage": session.max_lots_per_stage,
            "stage_cleared": session.stage_cleared,
            "stages_cleared_total": session.stages_cleared_total,
            "stage_modifier": session.stage_modifier.model_dump() if session.stage_modifier else None,
            "next_stage_modifier": session.next_stage_modifier.model_dump() if session.next_stage_modifier else None,
            "wallet_cash": session.wallet_cash,
            "lifetime_revenue": session.lifetime_revenue,
            "next_stage_preview_quota": int(next_stage_cfg["cash_target"]),
            "next_stage_name": str(next_stage_cfg["name"]),
            "unlocked_tools": session.unlocked_tools,
            "inventory": session.inventory,
            "spotlight_left": session.spotlight_left,
            "urge_left": session.urge_left,
            "banter_left": session.banter_left,
            "reroll_left": session.reroll_left,
            "banter_options": get_banter_options(
                cur_lot.highest_bid, cur_lot.artwork_title or cur_lot.prompt_title, cur_lot.ghost_busted
            ),
            "vlm_provider_label": session.vlm_provider_label,
            "curator_tags": list(CURATOR_TAGS),
            "current_lot": cur_lot.model_dump(),
            "lots": [
                {
                    "global_lot_index": l.global_lot_index,
                    "stage_num": l.stage_num,
                    "prompt_title": l.artwork_title or l.prompt_title,
                    "highest_bid": l.highest_bid,
                    "highest_bidder_id": l.highest_bidder_id,
                    "highest_bidder_name": l.highest_bidder_name,
                    "sold": l.sold,
                    "image_data_url": l.image_data_url,
                    "abstract_vibe": l.appraisal.abstract_vibe if l.appraisal else "",
                }
                for l in gallery_lots
            ],
            "collectors": [c.model_dump() for c in session.collectors],
            "history": [h.model_dump() for h in session.history],
            "shop_items": self._build_shop_views(session),
            "xray_traces": [x.model_dump() for x in session.xray_traces] if xray else [],
            "xray_count": len(session.xray_traces),
            "certificate": session.certificate.model_dump() if session.certificate else None,
            "game_over_reason": session.game_over_reason,
            "metrics": session.metrics.model_dump(),
            "stickers": STICKER_CATALOG,
        }
