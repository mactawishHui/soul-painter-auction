"""多模态视觉鉴画与大模型推理客户端（ModelScope API-Inference / 本地 Ollama / 零Key遥测兜底）。

默认降级链：
1. 魔搭 API-Inference 视觉旗舰：Qwen/Qwen3-VL-235B-A22B-Instruct -> Qwen/Qwen2.5-VL-72B-Instruct -> Qwen/Qwen3-VL-8B-Instruct
2. 本地部署 Ollama/vLLM 视觉模型（如 http://localhost:11434/v1，满足华硕 AI NPC 本地 LLM 能力要求）
3. 零 Key 确定性画布笔触遥测鉴画引擎（永不报错、毫秒响应，确保无 Key 评委秒玩！）
"""

from __future__ import annotations

import json
import os
import random
import re
import time
from dataclasses import dataclass
from typing import Any, Optional

import httpx

from .models import CanvasTelemetry, VisionAppraisal
from .prompts_bank import CommissionPrompt


DEFAULT_BASE_URL = "https://api-inference.modelscope.cn/v1"
DEFAULT_VLM_CHAIN = (
    "Qwen/Qwen2.5-VL-72B-Instruct",
    "Qwen/Qwen3-VL-235B-A22B-Instruct",
    "Qwen/Qwen3-VL-8B-Instruct",
)
DEFAULT_TEXT_MODEL = "Qwen/Qwen2.5-72B-Instruct"


@dataclass
class VLMConfig:
    api_key: str = ""
    base_url: str = DEFAULT_BASE_URL
    vlm_model: str = DEFAULT_VLM_CHAIN[0]
    text_model: str = DEFAULT_TEXT_MODEL
    timeout_sec: float = 18.0
    provider_label: str = "画布笔触遥测引擎（免Key秒玩 · 可接魔搭Qwen-VL）"

    @property
    def is_live_enabled(self) -> bool:
        if self.base_url.startswith(("http://localhost", "http://127.0.0.1")):
            return bool(self.vlm_model.strip())
        return bool(self.api_key.strip() and self.vlm_model.strip())


def resolve_vlm_config(overrides: Optional[dict[str, str]] = None) -> VLMConfig:
    overrides = overrides or {}
    api_key = (
        overrides.get("api_key")
        or os.environ.get("MODELSCOPE_API_KEY")
        or os.environ.get("DASHSCOPE_API_KEY")
        or os.environ.get("OPENAI_API_KEY")
        or ""
    ).strip()

    base_url = (
        overrides.get("base_url")
        or os.environ.get("LLM_BASE_URL")
        or DEFAULT_BASE_URL
    ).strip().rstrip("/")

    vlm_model = (
        overrides.get("vlm_model")
        or os.environ.get("VLM_MODEL")
        or DEFAULT_VLM_CHAIN[0]
    ).strip()

    text_model = (
        overrides.get("text_model")
        or os.environ.get("LLM_MODEL")
        or DEFAULT_TEXT_MODEL
    ).strip()

    if base_url.startswith(("http://localhost", "http://127.0.0.1")) and not api_key:
        api_key = "ollama"
        label = f"本地多模态模型 ({vlm_model})"
    elif api_key:
        if "modelscope" in base_url:
            label = f"魔搭 API-Inference ({vlm_model})"
        elif "dashscope" in base_url:
            label = f"阿里云百炼 ({vlm_model})"
        else:
            label = f"在线多模态 ({vlm_model})"
    else:
        label = "画布笔触遥测引擎（免Key秒玩 · 可接魔搭Qwen-VL）"

    return VLMConfig(
        api_key=api_key,
        base_url=base_url,
        vlm_model=vlm_model,
        text_model=text_model,
        provider_label=label,
    )


def _extract_json_object(raw: str) -> Optional[dict[str, Any]]:
    text = str(raw or "").strip()
    if not text:
        return None
    text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*```$", "", text).strip()
    s = text.find("{")
    e = text.rfind("}")
    if s >= 0 and e > s:
        cand = text[s : e + 1]
        try:
            obj = json.loads(cand)
            return obj if isinstance(obj, dict) else None
        except json.JSONDecodeError:
            cand = re.sub(r",\s*([}\]])", r"\1", cand)
            try:
                obj = json.loads(cand)
                return obj if isinstance(obj, dict) else None
            except json.JSONDecodeError:
                return None
    return None


async def appraise_painting(
    cfg: VLMConfig,
    prompt: CommissionPrompt,
    image_data_url: str,
    telemetry: CanvasTelemetry,
    rng: random.Random,
) -> VisionAppraisal:
    """单次多模态视觉鉴画：优先调用魔搭 Qwen-VL / 本地视觉模型，不可用时无缝降级至笔触遥测分析。"""
    if cfg.is_live_enabled and image_data_url.startswith("data:image/"):
        # Try configured model first, then ModelScope VLM fallback chain if on modelscope
        models_to_try = [cfg.vlm_model]
        if "modelscope" in cfg.base_url:
            for m in DEFAULT_VLM_CHAIN:
                if m not in models_to_try:
                    models_to_try.append(m)

        sys_prompt = (
            "你是《灵魂画手拍卖行》的首席毒舌多模态鉴画官。"
            "你会同时看到玩家手绘的抽象涂鸦图片和画布笔触遥测数据。"
            "请准确、生动、带点幽默地描述你**真实在图里看到的具象线条、形状、色彩和布局**（绝不编造画里没有的东西！），"
            "如果画得极度抽象潦草就直白指出具体哪块像什么，并给出能用于拍卖互撕的毒舌槽点和当代艺术吹牛切入点。"
            "只输出合法 JSON 对象，不要包含 Markdown 代码块。"
        )
        user_text = (
            f"【本轮命题】{prompt.title}（{prompt.tier_label}，起拍参考 ¥{prompt.reserve_price}）\n"
            f"【画布遥测】笔数={telemetry.stroke_count}，墨水覆盖率={telemetry.ink_coverage_pct:.1f}%，"
            f"耗时={telemetry.draw_seconds:.1f}秒，颜色数={telemetry.color_count}（主色：{','.join(telemetry.dominant_colors) or '单色'}），"
            f"凌乱度={telemetry.chaos_index:.2f}，构图={telemetry.composition_quadrant}，撤销={telemetry.undo_count}次。\n"
            '请严格输出 JSON：{"visual_description":"你真实看到的具体画面细节(25~65字)","resemblance_score":0到100整数,'
            '"abstract_vibe":"4~10字画风标签","base_intrinsic_value":整数估价(参考起拍价的0.3~3.5倍),'
            '"roast_hooks":["具体画面槽点1","具体画面槽点2","具体画面槽点3"],'
            '"art_bs_hooks":["装逼艺术吹捧切入点1","切入点2"]}'
        )

        for model_id in models_to_try:
            t0 = time.perf_counter()
            payload: dict[str, Any] = {
                "model": model_id,
                "messages": [
                    {"role": "system", "content": sys_prompt},
                    {
                        "role": "user",
                        "content": [
                            {"type": "image_url", "image_url": {"url": image_data_url}},
                            {"type": "text", "text": user_text},
                        ],
                    },
                ],
                "temperature": 0.72,
                "max_tokens": 450,
            }
            if "qwen3" in model_id.lower() or "dashscope" in cfg.base_url:
                payload["enable_thinking"] = False

            try:
                async with httpx.AsyncClient(timeout=cfg.timeout_sec) as client:
                    resp = await client.post(
                        f"{cfg.base_url}/chat/completions",
                        headers={"Authorization": f"Bearer {cfg.api_key}", "Content-Type": "application/json"},
                        json=payload,
                    )
                latency = int((time.perf_counter() - t0) * 1000)
                if resp.status_code != 200:
                    continue
                content = resp.json().get("choices", [{}])[0].get("message", {}).get("content", "")
                parsed = _extract_json_object(content)
                if parsed and parsed.get("visual_description"):
                    resemblance = max(0, min(100, int(parsed.get("resemblance_score", 55))))
                    raw_val = int(parsed.get("base_intrinsic_value", prompt.reserve_price))
                    bounded_val = max(50, min(prompt.reserve_price * 5, raw_val))
                    return VisionAppraisal(
                        engine_mode="live_vlm",
                        model_used=model_id,
                        visual_description=str(parsed["visual_description"])[:120],
                        resemblance_score=resemblance,
                        abstract_vibe=str(parsed.get("abstract_vibe") or "灵魂抽象派")[:20],
                        base_intrinsic_value=bounded_val,
                        roast_hooks=[str(x)[:60] for x in (parsed.get("roast_hooks") or [])[:3]],
                        art_bs_hooks=[str(x)[:60] for x in (parsed.get("art_bs_hooks") or [])[:2]],
                        latency_ms=latency,
                        raw_vlm_note=f"Live VLM 成功识别 ({model_id}, {latency}ms)",
                    )
            except Exception:  # noqa: BLE001
                continue

    # Graceful deterministic fallback using real Canvas Telemetry!
    return analyze_canvas_locally(prompt, telemetry, rng)


def analyze_canvas_locally(
    prompt: CommissionPrompt,
    t: CanvasTelemetry,
    rng: random.Random,
) -> VisionAppraisal:
    """零 Key 确定性画布遥测鉴画引擎：基于真实笔数、覆盖率、色盘、构图、凌乱度生成精准点评。"""
    t0 = time.perf_counter()
    colors_str = "配".join(t.dominant_colors[:3]) if t.dominant_colors else "纯黑单色"

    if t.is_blank or t.stroke_count == 0 or t.ink_coverage_pct < 0.12:
        return VisionAppraisal(
            engine_mode="local_telemetry_fallback",
            model_used="canvas-telemetry-v1",
            visual_description="画布纯白得像刚出厂的 A4 纸，连一像素墨水都舍不得给",
            resemblance_score=2,
            abstract_vibe="绝对零度空白派",
            base_intrinsic_value=20,
            roast_hooks=[
                "0 笔 0% 覆盖率，你这是把空气装裱起来上拍吗",
                "画笔都没碰一下，纯纯想空手套白狼啊",
            ],
            art_bs_hooks=["致敬凯奇《4分33秒》的终极虚无主义留白"],
            latency_ms=max(5, int((time.perf_counter() - t0) * 1000)),
            raw_vlm_note="离线遥测：检测到空白画布（已触发防白嫖规则标记）",
        )

    # Classify artistic style from real canvas metrics!
    if t.stroke_count <= 5 and t.ink_coverage_pct < 4.5:
        vibe = "极简火柴人流"
        desc = (
            f"全画仅用 {t.stroke_count} 笔（{colors_str}，覆盖率 {t.ink_coverage_pct:.1f}%），"
            f"在{t.composition_quadrant}甩出几根极其克制的灵魂线条，耗时 {t.draw_seconds:.1f} 秒"
        )
        resemblance = rng.randint(24, 48)
        mult = 0.85 + t.chaos_index * 0.45
        roasts = [
            f"就画了 {t.stroke_count} 笔、覆盖率才 {t.ink_coverage_pct:.1f}%，你是怕多画一笔鼠标磨损吗",
            f"耗时 {t.draw_seconds:.1f} 秒交卷，这手速放考场能气哭美术老师",
            f"{colors_str}配上这满屏留白，跟『{prompt.title}』全靠脑补连接",
        ]
        bs_hooks = [
            f"仅 {t.stroke_count} 笔极简留白，用最少像素承载『{prompt.title}』的精神虚无",
            "少即是多，这是东方禅意线条与当代极简主义的跨次元共振",
        ]
    elif t.chaos_index >= 0.65 or t.ink_coverage_pct >= 18.0:
        vibe = "狂野发疯表现派"
        desc = (
            f"高达 {t.stroke_count} 笔狂放落墨（覆盖率 {t.ink_coverage_pct:.1f}%，{colors_str}），"
            f"画面重心在{t.composition_quadrant}，凌乱度飙到 {int(t.chaos_index * 100)}%，隔着屏幕都能感到手腕在颤抖"
        )
        resemblance = rng.randint(46, 76)
        mult = 1.15 + min(0.8, t.color_count * 0.14)
        roasts = [
            f"凌乱度 {int(t.chaos_index * 100)}%！这笔触看着像跟画板有仇一样狂涂了 {t.stroke_count} 笔",
            f"用了 {t.color_count} 种颜色（{colors_str}），差点给我视网膜直接干烧了",
            f"撤销了 {t.undo_count} 次最后还是画成一团风暴，主打一个情绪失控",
        ]
        bs_hooks = [
            f"极具野兽派与表现主义张力，{t.stroke_count} 笔爆发式线条直击灵魂",
            f"{colors_str}的高冲突碰撞，完美外化了『{prompt.title}』背后的精神风暴",
        ]
    elif t.color_count >= 4 and t.stroke_count >= 12:
        vibe = "诚意满满彩绘流"
        desc = (
            f"精耕细作 {t.stroke_count} 笔，调动了 {t.color_count} 种配色（{colors_str}），"
            f"{t.composition_quadrant}、覆盖率 {t.ink_coverage_pct:.1f}%，耗时 {t.draw_seconds:.1f} 秒诚意十足"
        )
        resemblance = rng.randint(68, 92)
        mult = 1.45 + t.symmetry_score * 0.4
        roasts = [
            f"居然老老实实画了 {t.stroke_count} 笔还换了 {t.color_count} 个颜色，全场唯一认真答题的选手",
            f"虽然细节还是带点灵魂歪斜，但冲这 {t.draw_seconds:.1f} 秒的工时绝不是来糊弄的",
            f"{colors_str}配色意外顺眼，有点小众插画周边那味了",
        ]
        bs_hooks = [
            f"罕见的工整完成度与 {t.color_count} 色层次感，已经具备直接做谷子周边的商业潜质",
            f"在『{prompt.title}』的荒诞命题下保持了克制构图，反差感极强",
        ]
    else:
        vibe = "灵魂抽象涂鸦派"
        desc = (
            f"共 {t.stroke_count} 笔（{colors_str}），墨水覆盖率 {t.ink_coverage_pct:.1f}%，"
            f"{t.composition_quadrant}，介于『好像画了点啥』和『又好像啥也没画』之间的薛定谔态"
        )
        resemblance = rng.randint(42, 72)
        mult = 1.05 + (t.color_count * 0.08) + rng.uniform(-0.1, 0.25)
        roasts = [
            f"{t.stroke_count} 笔带过，远看有点像『{prompt.title}』，近看像我刚起床的发型",
            f"画面集中在{t.composition_quadrant}，旁边空得能停两架波音 747",
            f"这{colors_str}用得非常大胆，大胆到美术史老师连夜辞职",
        ]
        bs_hooks = [
            f"游走于具象与抽象之间的薛定谔笔法，留给每位观者不同的心理投射",
            f"这 {t.stroke_count} 笔看似随意实则暗藏情绪节奏，很对当代年轻人的胃口",
        ]

    base_val = int(round((prompt.reserve_price * mult) / 50.0) * 50)
    return VisionAppraisal(
        engine_mode="local_telemetry_fallback",
        model_used="canvas-telemetry-v1",
        visual_description=desc,
        resemblance_score=resemblance,
        abstract_vibe=vibe,
        base_intrinsic_value=max(100, base_val),
        roast_hooks=roasts,
        art_bs_hooks=bs_hooks,
        latency_ms=max(6, int((time.perf_counter() - t0) * 1000)),
        raw_vlm_note=f"离线遥测鉴画完成（笔数={t.stroke_count}, 覆盖={t.ink_coverage_pct:.1f}%, 色数={t.color_count}, 凌乱={t.chaos_index:.2f}）",
    )


async def call_collector_llm_json(
    cfg: VLMConfig,
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.86,
    max_tokens: int = 240,
) -> tuple[Optional[dict[str, Any]], int]:
    """可选在线文本模型生成更千变万化的活人感藏家锐评与竞价提议（超时或无 Key 自动兜底）。"""
    if not cfg.is_live_enabled:
        return None, 0
    t0 = time.perf_counter()
    model_id = cfg.text_model if cfg.text_model else cfg.vlm_model
    payload: dict[str, Any] = {
        "model": model_id,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if "qwen3" in model_id.lower() or "dashscope" in cfg.base_url:
        payload["enable_thinking"] = False

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                f"{cfg.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {cfg.api_key}", "Content-Type": "application/json"},
                json=payload,
            )
        latency = int((time.perf_counter() - t0) * 1000)
        if resp.status_code != 200:
            return None, latency
        content = resp.json().get("choices", [{}])[0].get("message", {}).get("content", "")
        return _extract_json_object(content), latency
    except Exception:  # noqa: BLE001
        return None, int((time.perf_counter() - t0) * 1000)
