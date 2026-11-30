"""《灵魂画手拍卖行 v2.0》FastAPI 服务端（Roguelike 闯关 × PixiJS 动态舞台 × 实时拍卖倒计时）。"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from engine.auction_manager import AuctionManager
from engine.models import CanvasTelemetry


BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(
    title="灵魂画手拍卖行 v2.0 · Soul Painter Auction Roguelike",
    description="魔搭 AI+∞ 第三期「AI造游戏」参赛作品：PixiJS 2D 动态评委舞台 × Qwen-VL 多模态鉴画 × 画材商店经济博弈",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

manager = AuctionManager()


class CreateGameReq(BaseModel):
    artist_name: str = Field(default="灵魂画手", max_length=20)
    seed: Optional[int] = None
    vlm_override: Optional[dict[str, str]] = None


class SubmitPaintingReq(BaseModel):
    image_data_url: str = Field(default="", max_length=1_500_000)
    telemetry: CanvasTelemetry
    artwork_title: str = Field(default="", max_length=20)
    curator_tag: str = Field(default="整活抽象", max_length=16)
    use_buffs: list[str] = Field(default_factory=list)
    xray: bool = False


class SpotlightReq(BaseModel):
    collector_id: str


class BanterReq(BaseModel):
    meme_id: str = Field(default="", max_length=32)
    custom_line: str = Field(default="", max_length=40)


class BuyItemReq(BaseModel):
    item_id: str


class UpdateConfigReq(BaseModel):
    api_key: str = ""
    base_url: str = ""
    vlm_model: str = ""
    text_model: str = ""


@app.get("/api/health")
def health() -> dict[str, object]:
    has_env_key = bool(
        os.environ.get("MODELSCOPE_API_KEY")
        or os.environ.get("DASHSCOPE_API_KEY")
        or os.environ.get("OPENAI_API_KEY")
    )
    return {
        "status": "ok",
        "version": "2.0.0",
        "env_vlm_configured": has_env_key,
    }


@app.post("/api/games")
def create_game(req: CreateGameReq) -> dict:
    session = manager.create_show(
        artist_name=req.artist_name,
        seed=req.seed,
        vlm_override=req.vlm_override,
    )
    return manager.serialize_view(session.game_id, xray=False)


@app.get("/api/games/{game_id}")
def get_game(game_id: str, xray: bool = False) -> dict:
    if game_id not in manager.sessions:
        raise HTTPException(status_code=404, detail="对局不存在或已重置")
    return manager.serialize_view(game_id, xray=xray)


@app.post("/api/games/{game_id}/config")
def update_game_config(game_id: str, req: UpdateConfigReq, xray: bool = False) -> dict:
    if game_id not in manager.sessions:
        raise HTTPException(status_code=404, detail="对局不存在")
    override = {k: v for k, v in req.model_dump().items() if v}
    manager.update_vlm_config(game_id, override)
    return manager.serialize_view(game_id, xray=xray)


@app.post("/api/games/{game_id}/reroll-prompt")
async def reroll_prompt(game_id: str, xray: bool = False) -> dict:
    if game_id not in manager.sessions:
        raise HTTPException(status_code=404, detail="对局不存在")
    try:
        await manager.reroll_prompt(game_id)
        return manager.serialize_view(game_id, xray=xray)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/games/{game_id}/paint")
async def submit_painting(game_id: str, req: SubmitPaintingReq) -> dict:
    if game_id not in manager.sessions:
        raise HTTPException(status_code=404, detail="对局不存在")
    try:
        await manager.submit_painting(
            game_id,
            image_data_url=req.image_data_url,
            telemetry=req.telemetry,
            artwork_title=req.artwork_title,
            curator_tag=req.curator_tag,
            use_buffs=req.use_buffs,
        )
        return manager.serialize_view(game_id, xray=req.xray)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/games/{game_id}/spotlight")
def spotlight_judge(game_id: str, req: SpotlightReq, xray: bool = False) -> dict:
    if game_id not in manager.sessions:
        raise HTTPException(status_code=404, detail="对局不存在")
    try:
        return manager.spotlight_judge(game_id, req.collector_id, xray=xray)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/games/{game_id}/urge")
def urge_auction(game_id: str, xray: bool = False) -> dict:
    if game_id not in manager.sessions:
        raise HTTPException(status_code=404, detail="对局不存在")
    try:
        return manager.urge_auction(game_id, xray=xray)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/games/{game_id}/banter")
def player_banter(game_id: str, req: BanterReq, xray: bool = False) -> dict:
    if game_id not in manager.sessions:
        raise HTTPException(status_code=404, detail="对局不存在")
    try:
        return manager.player_banter(
            game_id, meme_id=req.meme_id, custom_line=req.custom_line, xray=xray
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/games/{game_id}/settle")
def settle_lot(game_id: str, xray: bool = False) -> dict:
    if game_id not in manager.sessions:
        raise HTTPException(status_code=404, detail="对局不存在")
    try:
        manager.settle_lot(game_id)
        return manager.serialize_view(game_id, xray=xray)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/games/{game_id}/continue-lot")
def continue_lot(game_id: str, xray: bool = False) -> dict:
    if game_id not in manager.sessions:
        raise HTTPException(status_code=404, detail="对局不存在")
    try:
        manager.continue_stage_lot(game_id)
        return manager.serialize_view(game_id, xray=xray)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/games/{game_id}/shop")
def enter_shop(game_id: str, xray: bool = False) -> dict:
    if game_id not in manager.sessions:
        raise HTTPException(status_code=404, detail="对局不存在")
    try:
        manager.enter_shop(game_id)
        return manager.serialize_view(game_id, xray=xray)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/games/{game_id}/shop/buy")
def buy_item(game_id: str, req: BuyItemReq, xray: bool = False) -> dict:
    if game_id not in manager.sessions:
        raise HTTPException(status_code=404, detail="对局不存在")
    try:
        manager.buy_shop_item(game_id, req.item_id)
        return manager.serialize_view(game_id, xray=xray)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/games/{game_id}/next-stage")
def next_stage(game_id: str, xray: bool = False) -> dict:
    if game_id not in manager.sessions:
        raise HTTPException(status_code=404, detail="对局不存在")
    try:
        manager.advance_next_stage(game_id)
        return manager.serialize_view(game_id, xray=xray)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/games/{game_id}/retire")
def retire_show(game_id: str, xray: bool = False) -> dict:
    if game_id not in manager.sessions:
        raise HTTPException(status_code=404, detail="对局不存在")
    manager.cash_out_and_finish(game_id)
    return manager.serialize_view(game_id, xray=xray)


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
def serve_index() -> FileResponse:
    return FileResponse(
        STATIC_DIR / "index.html",
        headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
    )


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "7860"))
    uvicorn.run("app:app", host="0.0.0.0", port=port, reload=False)
