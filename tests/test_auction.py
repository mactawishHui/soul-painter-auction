"""《灵魂画手拍卖行 v2.0》自动化单元与全链路 Roguelike 集成测试套件。"""

from __future__ import annotations

import asyncio
from pathlib import Path
import re
from fastapi.testclient import TestClient

from app import app
from engine.auction_rules import (
    CURATOR_TAGS,
    compute_strict_judge_interest,
    find_patron_callback,
    is_bid_surge,
    validate_and_clamp_bid,
)
from engine.collectors import COLLECTOR_POOL
from engine.meme_engine import match_meme
from engine.models import CanvasTelemetry, CollectorState, VisionAppraisal
from engine.mouth_filter import compose_living_banter, detect_cliches, format_visual_detail, wash_to_living_human
from engine.prompts_bank import PROMPT_BANK, generate_mashup_prompt
from engine.qa_agent import run_qa_suite
from engine.shop import MODIFIER_BY_ID, SHOP_CATALOG


def test_meme_fuzzy_pinyin_matching() -> None:
    hit1 = match_meme("我要验牌，你这画得太假了")
    assert hit1 is not None and hit1.meme_id == "verify_card"

    hit2 = match_meme("鸭梨麻死内")
    assert hit2 is not None and hit2.meme_id == "grass"


def test_mouth_filter_washes_ai_cliches() -> None:
    draft = "好的，我记下了。虽然这幅画略显潦草，但是核心特征：充满艺术张力，你觉得呢？"
    cliches = detect_cliches(draft)
    assert len(cliches) >= 2
    res = wash_to_living_human(draft)
    assert res.was_washed
    assert not res.mouth_output.endswith("。")
    assert "你觉得呢" not in res.mouth_output
    assert res.living_human_score >= 70


def test_deterministic_budget_cap_blocks_overspend() -> None:
    col = CollectorState(
        collector_id="ajing",
        name="阿鲸",
        title="B站整活藏家",
        visual_archetype="ajing",
        avatar_emoji="🐋",
        avatar_color="#38bdf8",
        taste_short="狂野抽象/热梗",
        dislike_short="呆板工整",
        taste_detail="专收狂野抽象涂鸦",
        budget=500,
        initial_budget=18000,
    )
    approved, blocked, checks = validate_and_clamp_bid(
        col, proposed_bid=9999, current_highest=400, reserve_price=300
    )
    assert blocked is True
    assert approved <= col.budget
    assert any("预算红线拦截" in c for c in checks)


def test_strict_refusal_blank_canvas() -> None:
    """空白画布必须触发严格品味门控（大量 ¥0 拒拍）！"""
    client = TestClient(app)
    game = client.post("/api/games", json={"artist_name": "白嫖测试", "seed": 77}).json()
    gid = game["game_id"]

    painted = client.post(
        f"/api/games/{gid}/paint",
        json={
            "image_data_url": "data:image/jpeg;base64,/9j/blank",
            "telemetry": {
                "stroke_count": 0,
                "ink_coverage_pct": 0.0,
                "draw_seconds": 0.5,
                "color_count": 0,
                "dominant_colors": [],
                "chaos_index": 0.0,
                "is_blank": True,
            },
            "curator_tag": "整活抽象",
            "xray": True,
        },
    ).json()
    assert painted["phase"] == "auction_live"
    refused = [c for c in painted["collectors"] if c["refused_lot"]]
    assert len(refused) >= 3
    assert painted["metrics"]["strict_refusals_total"] >= 3


def test_full_v2_roguelike_stage_shop_and_tradeoff_flow() -> None:
    client = TestClient(app)
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["version"] == "2.0.0"

    game = client.post("/api/games", json={"artist_name": "闯关测试王", "seed": 42}).json()
    gid = game["game_id"]
    assert game["phase"] == "drawing"
    assert game["stage_num"] == 1
    assert game["unlocked_tools"] == ["pencil", "eraser"]
    assert len(game["collectors"]) == 4
    assert all(isinstance(c.get("preferred_tags"), list) and len(c["preferred_tags"]) >= 1 for c in game["collectors"])

    # Stage 1 previews Stage 2's Balatro-style modifier ahead of time!
    assert game["stage_modifier"] is None
    assert game["next_stage_modifier"] is not None
    preview_mod = game["next_stage_modifier"]
    assert len(preview_mod.get("stat_badges", [])) >= 2

    # Play Stage 1 lots until stage_cleared (early clear allowed!)
    cleared_state = None
    for _ in range(3):
        painted = client.post(
            f"/api/games/{gid}/paint",
            json={
                "image_data_url": "data:image/jpeg;base64,/9j/test",
                "telemetry": {
                    "stroke_count": 18,
                    "ink_coverage_pct": 14.5,
                    "draw_seconds": 14.0,
                    "color_count": 2,
                    "dominant_colors": ["黑", "灰"],
                    "chaos_index": 0.68,
                    "symmetry_score": 0.72,
                    "composition_quadrant": "居中饱满构图",
                    "is_blank": False,
                },
                "artwork_title": "《灵魂黑猫》",
                "curator_tag": "整活抽象",
                "xray": True,
            },
        ).json()
        assert painted["phase"] == "auction_live"
        assert len(painted["current_lot"]["beats"]) >= 2
        assert len(painted["xray_traces"]) > 0

        # Live spotlight & urge interactions
        target_id = painted["collectors"][0]["collector_id"]
        spot_res = client.post(f"/api/games/{gid}/spotlight", json={"collector_id": target_id}).json()
        assert spot_res["state"]["spotlight_left"] == 0
        assert len(spot_res["new_beats"]) >= 1

        urge_res = client.post(f"/api/games/{gid}/urge").json()
        assert urge_res["state"]["urge_left"] == 0
        assert len(urge_res["new_beats"]) >= 1

        settled = client.post(f"/api/games/{gid}/settle?xray=true").json()
        if settled["stage_cleared"]:
            cleared_state = settled
            break
        if settled["phase"] == "lot_result":
            cont = client.post(f"/api/games/{gid}/continue-lot").json()
            assert cont["phase"] == "drawing"

    assert cleared_state is not None and cleared_state["stage_cleared"] is True

    # Enter Shop & verify cumulative wallet cash tradeoff (wallet drops, stage 2 target stays fixed!)
    shop = client.post(f"/api/games/{gid}/shop").json()
    assert shop["phase"] == "shop"
    assert "pending_quota_overhead" not in shop
    cash_before = shop["wallet_cash"]
    preview_before = shop["next_stage_preview_quota"]
    assert preview_before == 5000
    assert cash_before >= 1400

    bought = client.post(f"/api/games/{gid}/shop/buy", json={"item_id": "acrylic_colors"}).json()
    assert bought["wallet_cash"] == cash_before - 600
    assert bought["next_stage_preview_quota"] == preview_before
    assert "acrylic_colors" in bought["unlocked_tools"]
    assert all("quota_bump" not in item for item in bought["shop_items"])
    assert all(len(item.get("stat_badges", [])) >= 2 for item in bought["shop_items"])

    # Advance to Stage 2 -> verify wallet cash carries over, target stays 5000, and spending increased shortfall!
    st2 = client.post(f"/api/games/{gid}/next-stage").json()
    assert st2["phase"] == "drawing"
    assert st2["stage_num"] == 2
    assert st2["stage_quota"] == 5000
    assert st2["wallet_cash"] == cash_before - 600
    assert st2["stage_quota"] - st2["wallet_cash"] == 5000 - (cash_before - 600)
    assert st2["stage_modifier"] is not None
    assert st2["stage_modifier"]["modifier_id"] == preview_mod["modifier_id"]
    assert st2["next_stage_modifier"] is not None
    assert st2["next_stage_modifier"]["modifier_id"] != preview_mod["modifier_id"]
    assert st2["stage_strictness"] >= game["stage_strictness"]
    assert len(st2["collectors"]) == 4

    # Cash out & verify certificate generation (including judge awards & AI tech summary)
    retired = client.post(f"/api/games/{gid}/retire").json()
    assert retired["phase"] == "game_over"
    cert = retired["certificate"]
    assert cert is not None
    assert cert["stages_cleared"] == 1
    assert cert["total_lifetime_revenue"] > 0
    assert cert["top_patron_id"] != ""
    assert cert["top_patron_spent"] > 0
    assert cert["strictest_judge_name"] != ""
    for key in ("memory_callbacks", "cliches_washed", "rule_blocks", "surges", "banters"):
        assert key in cert["stats_summary"]
    assert all("highest_bidder_id" in lot for lot in retired["lots"])


def test_stage_modifier_monochrome_edict_math() -> None:
    col = CollectorState(
        collector_id="ajing",
        name="阿鲸",
        title="B站鬼畜梗王",
        visual_archetype="ajing",
        avatar_emoji="🐋",
        avatar_color="#38bdf8",
        taste_short="狂野抽象/热梗",
        dislike_short="呆板工整",
        taste_detail="专收狂野抽象涂鸦",
        budget=14000,
        initial_budget=14000,
    )
    appraisal = VisionAppraisal(
        visual_description="测试画作",
        resemblance_score=60,
        abstract_vibe="测试氛围",
        base_intrinsic_value=500,
    )
    prompt = PROMPT_BANK[0]
    mod = MODIFIER_BY_ID["monochrome_edict"]

    tel_mono = CanvasTelemetry(stroke_count=12, ink_coverage_pct=8.0, color_count=2, dominant_colors=["黑", "灰"], chaos_index=0.6)
    s_mono, m_mono, r_mono = compute_strict_judge_interest(col, tel_mono, appraisal, prompt, "整活抽象", [], mod)

    tel_color = CanvasTelemetry(stroke_count=12, ink_coverage_pct=8.0, color_count=4, dominant_colors=["红", "蓝", "黄", "绿"], chaos_index=0.6)
    s_color, m_color, r_color = compute_strict_judge_interest(col, tel_color, appraisal, prompt, "整活抽象", [], mod)

    assert s_mono > s_color
    assert m_mono > m_color
    assert any("极简禁色令" in x for x in r_mono)
    assert any("触犯禁令" in x for x in r_color)


def test_surge_threshold_restraint() -> None:
    # Opening bid from 0 is never a surge
    assert is_bid_surge(0, 600, 400) is False
    # Routine follow-up raises (500->600, 600->800, 5000->5500 1x step) must NOT trigger surge!
    assert is_bid_surge(500, 600, 400) is False
    assert is_bid_surge(600, 800, 400) is False
    assert is_bid_surge(1000, 1150, 400) is False
    assert is_bid_surge(5000, 5500, 1200) is False
    # Genuine big jumps (>=3x step, >=500 & >=2x step, or >=45% & >=250) DO trigger surge!
    assert is_bid_surge(500, 800, 400) is True
    assert is_bid_surge(1000, 1500, 400) is True
    assert is_bid_surge(2000, 2600, 800) is True
    assert is_bid_surge(5000, 6000, 1200) is True


def test_dynamic_mashup_reroll_and_player_banter_flow() -> None:
    import random

    mashup = generate_mashup_prompt(2, random.Random(99))
    assert mashup.prompt_id.startswith("mashup_t2_")
    assert len(mashup.visual_keywords) >= 2

    tel = CanvasTelemetry(stroke_count=3, ink_coverage_pct=4.5, color_count=1, dominant_colors=["黑"])
    v_detail = format_visual_detail(tel)
    assert "3笔" in v_detail

    line = compose_living_banter(
        mode="banter",
        collector_id="ajing",
        artwork_title="《加班的猫》",
        visual_detail=v_detail,
        rival_name="豆瓣老林",
        rival_bid=900,
        rng=random.Random(7),
    )
    assert line is not None and len(line) <= 30

    client = TestClient(app)
    game = client.post("/api/games", json={"artist_name": "嘴替测试", "seed": 123}).json()
    gid = game["game_id"]
    assert game["reroll_left"] == 2
    assert game["banter_left"] == 2

    rerolled = client.post(f"/api/games/{gid}/reroll-prompt").json()
    assert rerolled["reroll_left"] == 1
    assert rerolled["current_lot"]["is_dynamic_prompt"] is True
    assert len(rerolled["current_lot"]["prompt_keywords"]) >= 2

    painted = client.post(
        f"/api/games/{gid}/paint",
        json={
            "image_data_url": "data:image/jpeg;base64,/9j/test",
            "telemetry": {
                "stroke_count": 16,
                "ink_coverage_pct": 12.0,
                "draw_seconds": 10.0,
                "color_count": 2,
                "dominant_colors": ["黑", "灰"],
                "chaos_index": 0.6,
                "symmetry_score": 0.7,
                "is_blank": False,
            },
            "artwork_title": "《测试神作》",
            "curator_tag": "整活抽象",
        },
    ).json()
    assert painted["phase"] == "auction_live"
    assert len(painted["banter_options"]) == 3

    meme_id = painted["banter_options"][0]["meme_id"]
    banter_res = client.post(f"/api/games/{gid}/banter?xray=true", json={"meme_id": meme_id}).json()
    assert banter_res["state"]["banter_left"] == 1
    assert len(banter_res["new_beats"]) == 2
    assert banter_res["new_beats"][0]["actor_id"] == "player"
    assert banter_res["new_beats"][1]["actor_id"] != "player"
    banter_traces = [t for t in banter_res["state"]["xray_traces"] if t["stage"] == "player_banter_meme"]
    assert banter_traces and len(banter_traces[-1]["rule_checks"]) >= 1
    assert all(c["budget"] >= 0 for c in banter_res["state"]["collectors"])

    # Spotlight & Urge must also emit live X-Ray traces!
    target_id = painted["collectors"][0]["collector_id"]
    spot_res = client.post(f"/api/games/{gid}/spotlight?xray=true", json={"collector_id": target_id}).json()
    assert any(t["stage"] == "spotlight_nudge" for t in spot_res["state"]["xray_traces"])

    urge_res = client.post(f"/api/games/{gid}/urge?xray=true").json()
    assert any(t["stage"] == "urge_clutch" for t in urge_res["state"]["xray_traces"])


def test_blackbox_qa_agent_zero_defects() -> None:
    report = asyncio.run(run_qa_suite(num_runs=25, base_seed=100))
    assert report["deadlocks"] == 0
    assert report["budget_overruns"] == 0
    assert report["wallet_negatives"] == 0
    assert report["strict_judge_refusals"] > 0


def test_frontend_backend_contracts_and_no_rogue_state_ref() -> None:
    root = Path(__file__).resolve().parent.parent
    app_js = (root / "static" / "app.js").read_text(encoding="utf-8")
    index_html = (root / "static" / "index.html").read_text(encoding="utf-8")

    # 1. Every curator tag must have an explicit icon mapping in app.js
    for tag in CURATOR_TAGS:
        assert f'"{tag}":' in app_js, f"CURATOR_TAG_ICONS missing {tag}"

    # 2. Every shop consumable must have an explicit BUFF_LABELS entry in app.js
    for item in SHOP_CATALOG:
        if item.category == "consumable":
            assert f"{item.item_id}:" in app_js, f"BUFF_LABELS missing {item.item_id}"

    # 3. Every judge portrait PNG must exist on disk
    for col in COLLECTOR_POOL:
        portrait = root / "static" / "assets" / "judges" / f"{col.collector_id}.png"
        assert portrait.exists() and portrait.stat().st_size > 1024, f"Missing portrait {portrait}"

    # 4. Regression guard: renderBuffToggles(inventory) must never reference undefined `state.`
    m = re.search(r"function renderBuffToggles\(inventory\)\s*\{(.*?)\n\}", app_js, re.S)
    assert m is not None
    assert "state." not in m.group(1), "renderBuffToggles must not reference out-of-scope `state`"

    # 5. Version tags in index.html & app.js must resolve cleanly and match v2.24.0
    assert "/static/styles.css?v=2.24.0" in index_html
    assert "/static/app.js?v=2.24.0" in index_html
    assert "/static/stage_engine.js?v=2.24.0" in app_js
    assert "/static/canvas_studio.js?v=2.24.0" in app_js
    assert "/static/certificate_card.js?v=2.24.0" in app_js
    assert 'rel="icon"' in index_html

    # 6. Drawing-phase reaction prediction must be driven by collector preferred/disliked tags,
    #    allow emperor_new_art blank-canvas Easter egg, recompute stroke flags on undo, and guard async races
    canvas_js = (root / "static" / "canvas_studio.js").read_text(encoding="utf-8")
    stage_js = (root / "static" / "stage_engine.js").read_text(encoding="utf-8")
    assert "c.preferred_tags" in app_js and "c.disliked_tags" in app_js
    assert 'prompt_id === "emperor_new_art"' in app_js
    assert 'promptId === "emperor_new_art" && selectedCuratorTag === "极简留白"' in app_js
    assert "studio.clear(false)" in app_js
    assert 'studio.setTool("pen")' in app_js
    assert "_recomputeStrokeFlags" in canvas_js
    assert "Object.keys(colorCounts).length" in canvas_js
    assert 'this.tool !== "eraser" && this.isShimmer' in canvas_js
    assert "withTransitionLock" in app_js
    assert "sessionEpoch" in app_js
    assert "lastClearFanfareStage" in app_js
    assert 'e.key === "Escape"' in app_js
    assert "startCountdownTicker(auctionRunId)" in app_js
    assert "lowerOtherPaddles" in stage_js and "lowerOtherPaddles" in app_js
    assert "!this.paddleWrap.visible" in stage_js
    assert "liveDisplayLeaderId" in app_js
    assert "reroll-prompt?xray=" in app_js
    assert "drawGhostPainterMasterpiece(stageModifierId = null)" in canvas_js
    assert 'stageModifierId === "monochrome_edict"' in canvas_js
    assert "settledLot.highest_bidder_id" in app_js
    assert "打工人" in app_js and "路由器" in app_js and "水杯" in app_js
    assert "+13 · ×1.30" in app_js and "+65% · ⚠️22%" in app_js
    stop_block = re.search(r"function stopLiveAuctionLoops\(keepSettling = false\)\s*\{(.*?)\n\}", app_js, re.S)
    assert stop_block is not None and "if (!keepSettling) isSettling = false;" in stop_block.group(1)
    assert "stopLiveAuctionLoops(true);" in app_js
    assert "keepLeaderBid" in app_js
    assert 'title="${escHtml(h)}"' in app_js
    assert "stage.setCollectors(gameState.collectors)" in app_js
    assert ".slice(0, 10)" in canvas_js


def test_shop_all_items_and_buff_consumption_flow() -> None:
    from engine.auction_manager import AuctionManager
    from engine.models import GamePhase

    mgr = AuctionManager()
    session = mgr.create_show(artist_name="商店全道具契约", seed=88)
    gid = session.game_id
    # Simulate cleared stage 1 result with ample cash for testing every shop item & guard
    session.wallet_cash = 6000
    session.stage_cleared = True
    session.phase = GamePhase.LOT_RESULT
    mgr.enter_shop(gid)

    # Buy all 3 permanent tools + reject duplicate permanent purchase
    for tool_id in ("acrylic_colors", "spray_marker", "gold_foil"):
        before = session.wallet_cash
        res = mgr.buy_shop_item(gid, tool_id)
        assert tool_id in res.unlocked_tools
        assert res.wallet_cash < before
    try:
        mgr.buy_shop_item(gid, "acrylic_colors")
        raise AssertionError("Duplicate permanent tool purchase should fail")
    except ValueError:
        pass

    # Buy consumables (stackable) + verify insufficient cash guard
    for item_id in ("gold_frame", "champagne", "ghost_painter"):
        res = mgr.buy_shop_item(gid, item_id)
        assert res.inventory[item_id] == 1
    session.wallet_cash = 100
    try:
        mgr.buy_shop_item(gid, "gold_frame")
        raise AssertionError("Purchasing without enough cash should fail")
    except ValueError:
        pass

    # Enter stage 2 and submit painting using gold_frame + champagne -> inventory decrements & champagne boosts FOMO
    st2 = mgr.advance_next_stage(gid)
    assert st2.stage_num == 2
    fomo_before = [c.fomo for c in st2.collectors]
    painted = asyncio.run(
        mgr.submit_painting(
            gid,
            image_data_url="data:image/jpeg;base64,/9j/test",
            telemetry=CanvasTelemetry(
                stroke_count=18,
                ink_coverage_pct=15.0,
                draw_seconds=12.0,
                color_count=3,
                dominant_colors=["金", "红", "紫"],
                chaos_index=0.55,
                symmetry_score=0.70,
                used_gold_foil=True,
                used_spray=True,
                is_blank=False,
            ),
            artwork_title="《金框香槟之夜》",
            curator_tag="富贵波普",
            use_buffs=["gold_frame", "gold_frame", "champagne"],
        )
    )
    lot = painted.lots[-1]
    assert lot.buffs_used == ["gold_frame", "champagne"]
    assert painted.inventory["gold_frame"] == 0
    assert painted.inventory["champagne"] == 0
    assert painted.inventory["ghost_painter"] == 1
    assert any(after > before for before, after in zip(fomo_before, [c.fomo for c in painted.collectors]))

    # Also verify luxury_vault deterministic rule bonus
    col = session.collectors[0]
    appraisal = VisionAppraisal(visual_description="test", resemblance_score=65, abstract_vibe="豪华", base_intrinsic_value=500)
    tel_lux = CanvasTelemetry(stroke_count=15, ink_coverage_pct=14.0, color_count=3, dominant_colors=["金"], used_gold_foil=True)
    s_lux, m_lux, r_lux = compute_strict_judge_interest(
        col, tel_lux, appraisal, PROMPT_BANK[0], "富贵波普", ["gold_frame"], MODIFIER_BY_ID["luxury_vault"]
    )
    tel_bare = CanvasTelemetry(stroke_count=15, ink_coverage_pct=14.0, color_count=2, dominant_colors=["黑"])
    s_bare, m_bare, _ = compute_strict_judge_interest(
        col, tel_bare, appraisal, PROMPT_BANK[0], "富贵波普", [], MODIFIER_BY_ID["luxury_vault"]
    )
    assert s_lux > s_bare and m_lux > m_bare
    assert any("奢华鉴宝夜" in r for r in r_lux)

    # Verify unified _effective_lot_threshold accounts for luxury_vault bare-canvas penalty
    session.stage_modifier = mgr._to_modifier_view(MODIFIER_BY_ID["luxury_vault"])
    t_bare = mgr._effective_lot_threshold(session, [], False)
    t_framed = mgr._effective_lot_threshold(session, ["gold_frame"], False)
    assert t_bare == session.stage_strictness + 4
    assert t_framed == session.stage_strictness

    # Verify clutch spotlight bid refreshes lot.best_quote so settlement card doesn't show stale quote
    lot.best_quote = "旧台词"
    non_leader = next(c for c in session.collectors if c.collector_id != lot.highest_bidder_id)
    non_leader.interest_score = 95
    non_leader.budget = 10000
    spot_out = mgr.spotlight_judge(gid, non_leader.collector_id, xray=True)
    if any(b["bid_amount"] > 0 for b in spot_out["new_beats"]):
        assert lot.best_quote != "旧台词"
        assert non_leader.name in lot.best_quote


def test_winning_best_quote_repeat_patron_memory_and_session_cap() -> None:
    from engine.auction_manager import AuctionManager
    from engine.shop import get_stage_config

    # 1. Endless strictness (Stage 5+) must never drop below Stage 4
    assert get_stage_config(5)["strictness"] >= get_stage_config(4)["strictness"]

    # 2. FIFO session cap evicts oldest inactive games cleanly
    mgr = AuctionManager(max_sessions=8)
    ids = [mgr.create_show(seed=1000 + i).game_id for i in range(12)]
    assert len(mgr.sessions) == 8
    assert ids[0] not in mgr.sessions
    assert ids[-1] in mgr.sessions

    # 3. Sold lot best_quote must belong to the winning bidder, and repeat patron triggers memory callback
    gid = ids[-1]
    session = mgr.sessions[gid]
    painted = asyncio.run(
        mgr.submit_painting(
            gid,
            image_data_url="data:image/jpeg;base64,/9j/test",
            telemetry=CanvasTelemetry(
                stroke_count=18,
                ink_coverage_pct=14.5,
                draw_seconds=12.0,
                color_count=2,
                dominant_colors=["黑", "灰"],
                chaos_index=0.65,
                symmetry_score=0.70,
                is_blank=False,
            ),
            artwork_title="《记忆测试猫》",
            curator_tag="整活抽象",
        )
    )
    lot1 = painted.lots[-1]
    if lot1.highest_bid > 0 and lot1.highest_bidder_name:
        assert lot1.best_quote.startswith(lot1.highest_bidder_name)
    mgr.settle_lot(gid)
    if lot1.sold and lot1.highest_bidder_id:
        winner_col = next(c for c in session.collectors if c.collector_id == lot1.highest_bidder_id)
        mgr.continue_stage_lot(gid)
        cb = find_patron_callback(session, winner_col)
        assert cb is not None and cb.reason == "repeat_patron"
        assert "熟客回头" in cb.note

    # 4. enter_shop must reject DRAWING phase even if stage_cleared is True, and cash_out_and_finish is idempotent
    session.stage_cleared = True
    try:
        mgr.enter_shop(gid)
        raise AssertionError("enter_shop must fail during DRAWING phase")
    except ValueError:
        pass
    retired1 = mgr.cash_out_and_finish(gid)
    orig_reason = retired1.game_over_reason
    session.wallet_cash += 999
    retired2 = mgr.cash_out_and_finish(gid)
    assert retired2.game_over_reason == orig_reason


def test_living_banter_never_truncates_prices_and_retorts_stay_clean() -> None:
    import random
    from engine.meme_engine import MEME_KB, build_judge_meme_retort

    # 1. Contextual banter with long title + sucker_note + large bids must NEVER chop ¥ prices!
    for i in range(200):
        rng = random.Random(i)
        bid = rng.choice([1200, 3600, 12500, 18400])
        line = compose_living_banter(
            mode=rng.choice(["raise", "banter", "bid"]),
            collector_id=rng.choice(["ajing", "laolin", "wangzong", "shuangshuang", "juzuo"]),
            artwork_title="《熬了三个通宵后的蒙娜丽莎》",
            visual_detail="红金满屏撞色",
            bid_val=bid,
            rival_name="豆瓣老林",
            rival_bid=bid,
            prev_speaker_id="laolin",
            prev_speaker_name="豆瓣老林",
            prev_beat_type="reject",
            sucker_note="上幅《赛博修仙》花¥4,500还不够",
            rng=rng,
        )
        assert line is not None and len(line) <= 38
        if "¥" in line:
            assert f"¥{bid:,}" in line, f"Price truncated in banter: {line} (expected ¥{bid:,})"

    # 2. Time strings like 08:30 must not be mangled by colon washing
    ts_res = wash_to_living_human("今天 08:30 准时开拍，真的绝")
    assert "08:30" in ts_res.mouth_output

    # 3. Judge meme retorts should never cut mid-word before appending ¥bid
    real_or_fake = next(e for e in MEME_KB if e.meme_id == "real_or_fake")
    retort = build_judge_meme_retort("ajing", "阿鲸", real_or_fake, did_bid=True, new_bid=2400, seed_idx=0)
    assert "这画好，" not in retort
    assert "¥2,400" in retort


def test_dynamic_mashup_keywords_align_judge_tastes() -> None:
    from engine.prompts_bank import CommissionPrompt
    from engine.models import CollectorState

    def make_col(cid: str) -> CollectorState:
        spec = next(c for c in COLLECTOR_POOL if c.collector_id == cid)
        return CollectorState(
            collector_id=spec.collector_id,
            name=spec.name,
            title=spec.title,
            visual_archetype=spec.visual_archetype,
            avatar_emoji=spec.avatar_emoji,
            avatar_color=spec.avatar_color,
            taste_short=spec.taste_short,
            dislike_short=spec.dislike_short,
            taste_detail=spec.taste_detail,
            preferred_tags=list(spec.preferred_tags),
            disliked_tags=list(spec.disliked_tags),
            budget=5000,
            initial_budget=5000,
            fomo=60,
            skepticism=40,
            mood=80,
        )

    mashup_work = CommissionPrompt(
        prompt_id="mashup_work",
        tier=2,
        tier_label="混搭尖货",
        title="发薪日前一晚端着冰美式的打工人强行假装在做年度汇报",
        hint="提示：咖啡、黑眼圈",
        reserve_price=1200,
        quick_pitches=(),
        visual_keywords=("咖啡", "黑眼圈"),
    )
    tel = CanvasTelemetry(stroke_count=10, ink_coverage_pct=8.5, color_count=2, dominant_colors=["黑", "灰"], chaos_index=0.55)
    ap = VisionAppraisal(visual_description="打工人", resemblance_score=65, abstract_vibe="社畜写实", base_intrinsic_value=1200)

    s_chen, _, r_chen = compute_strict_judge_interest(make_col("xiaochen"), tel, ap, mashup_work, "学院写实", [])
    assert any("打工人班味痛点" in r for r in r_chen), f"xiaochen missed mashup workplace keywords: {r_chen}"
    assert s_chen >= 70

    mashup_cyber = CommissionPrompt(
        prompt_id="mashup_cyber",
        tier=2,
        tier_label="混搭尖货",
        title="代码刚上线崩了时冒烟的祖传路由器在原地螺旋升天",
        hint="提示：路由器、闪电",
        reserve_price=1200,
        quick_pitches=(),
        visual_keywords=("路由器", "闪电"),
    )
    _, _, r_jing = compute_strict_judge_interest(make_col("ajing"), tel, ap, mashup_cyber, "整活抽象", [])
    assert any("B站热梗基因" in r for r in r_jing), f"ajing missed mashup cyber keywords: {r_jing}"

    mashup_cat = CommissionPrompt(
        prompt_id="mashup_cat",
        tier=1,
        tier_label="混搭热身",
        title="深夜卧室悬在桌边的水杯边流泪边比耶",
        hint="提示：水杯",
        reserve_price=400,
        quick_pitches=(),
        visual_keywords=("水杯",),
    )
    _, _, r_ju = compute_strict_judge_interest(make_col("juzuo"), tel, ap, mashup_cat, "极简留白", [])
    assert any("胖橘本命" in r for r in r_ju)


def test_ghost_busted_emits_xray_trace_and_shop_badges_align() -> None:
    from engine.auction_manager import AuctionManager
    from engine.shop import SHOP_BY_ID

    assert "🖼️ +13兴趣" in SHOP_BY_ID["gold_frame"].stat_badges
    assert "💰 ×1.30" in SHOP_BY_ID["gold_frame"].stat_badges
    assert "💰 ×1.65" in SHOP_BY_ID["ghost_painter"].stat_badges

    # Find a deterministic seed that triggers the 22% ghost_painter bust
    mgr = AuctionManager()
    busted_session = None
    for seed in range(1, 40):
        s = mgr.create_show(artist_name="验牌透视测试", seed=seed)
        s.inventory["ghost_painter"] = 1
        res = asyncio.run(
            mgr.submit_painting(
                s.game_id,
                image_data_url="data:image/jpeg;base64,/9j/test",
                telemetry=CanvasTelemetry(
                    stroke_count=20,
                    ink_coverage_pct=18.0,
                    draw_seconds=18.0,
                    color_count=4,
                    dominant_colors=["金", "红", "紫", "蓝"],
                    chaos_index=0.45,
                    symmetry_score=0.80,
                    used_gold_foil=True,
                    used_spray=True,
                    used_ghost_painter=True,
                    is_blank=False,
                ),
                artwork_title="《代笔测试画》",
                curator_tag="富贵波普",
                use_buffs=["ghost_painter"],
            )
        )
        if res.lots[-1].ghost_busted:
            busted_session = res
            break

    assert busted_session is not None, "Expected at least one ghost_busted lot across seeds 1..39"
    bust_beats = [b for b in busted_session.lots[-1].beats if b.beat_type == "ghost_busted"]
    assert len(bust_beats) == 1 and bust_beats[0].xray_step_id
    bust_traces = [t for t in busted_session.xray_traces if t.stage == "ghost_bust_check"]
    assert len(bust_traces) == 1
    assert bust_traces[0].step_id == bust_beats[0].xray_step_id
    assert bust_traces[0].rule_blocked is True

    # Verify consecutive player_banter calls rotate responders when multiple non-leaders exist
    banter_session = mgr.create_show(artist_name="嘴替轮转测试", seed=202)
    asyncio.run(
        mgr.submit_painting(
            banter_session.game_id,
            image_data_url="data:image/jpeg;base64,/9j/test",
            telemetry=CanvasTelemetry(stroke_count=10, ink_coverage_pct=8.0, color_count=2, dominant_colors=["黑", "灰"], is_blank=False),
            artwork_title="《轮转测试》",
            curator_tag="整活抽象",
        )
    )
    b1 = mgr.player_banter(banter_session.game_id, meme_id="", custom_line="冲一把", xray=True)
    b2 = mgr.player_banter(banter_session.game_id, meme_id="", custom_line="别怂啊", xray=True)
    r1 = b1["new_beats"][1]["actor_id"]
    r2 = b2["new_beats"][1]["actor_id"]
    assert r1 != r2, f"Expected consecutive player_banter responders to rotate, got {r1} twice"

    # Verify spotlighting a previously refused judge flips refused_lot and elevates interest_score >= threshold
    spot_mgr = AuctionManager()
    spot_s = spot_mgr.create_show(artist_name="反水举牌测试", seed=303)
    asyncio.run(
        spot_mgr.submit_painting(
            spot_s.game_id,
            image_data_url="data:image/jpeg;base64,/9j/test",
            telemetry=CanvasTelemetry(stroke_count=10, ink_coverage_pct=8.0, color_count=2, dominant_colors=["黑", "灰"], is_blank=False),
            artwork_title="《反水测试》",
            curator_tag="整活抽象",
        )
    )
    lot = spot_s.lots[-1]
    refused_target = next(c for c in spot_s.collectors if c.collector_id != lot.highest_bidder_id)
    refused_target.refused_lot = True
    refused_target.interest_score = spot_s.stage_strictness - 4
    refused_target.budget = 10000
    spot_res = spot_mgr.spotlight_judge(spot_s.game_id, refused_target.collector_id, xray=True)
    if any(b["bid_amount"] > 0 for b in spot_res["new_beats"]):
        assert refused_target.refused_lot is False
        assert refused_target.interest_score >= spot_s.stage_strictness
        assert any("真香反水" in (b.get("taste_reason") or "") for b in spot_res["new_beats"])
