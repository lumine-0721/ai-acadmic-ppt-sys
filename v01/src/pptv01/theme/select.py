# Ported/adapted from zarazhangrui/frontend-slides (MIT): bold-template-pack/selection-index.json.
"""Model-driven single-step theme selection over `theme/library/selection-index.json` (J2)."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Mapping

from pptv01.contracts import ProductionPlan, SlidePlan
from pptv01.llm import AgentClient, ChatClient, complete_json
from pptv01.theme.tokens import DEFAULT_THEME_ID, THEMES, load_selection_index

NO_CLIENT_FALLBACK_RATIONALE = "无模型兜底：固定 academic-default，未做关键词匹配。"


@dataclass(frozen=True)
class ThemeSelection:
    theme_id: str
    rationale: str
    method: str  # "agent" | "llm" | "keyword_fallback" | "explicit"
    runner_up: str | None = None
    runner_up_missing: bool = False


_TH_SYSTEM_PROMPT = """\
你是演示文稿视觉设计总监（阶段 TH：主题选择）。
根据制作计划中的主题（topic）、目的（purpose）、受众（audience）和风格（style），从给定 8 套主题索引中挑选最契合的一套，同时给出次优备选（runner_up）和简洁理由。

要求：
1. theme_id 必须是给定 themes 字典里的合法键名之一，且不得违背该主题的 avoid_for 领域约束；
2. runner_up 必须是给定 themes 字典里的另一个合法键名，且 runner_up != theme_id；
3. rationale 必须是一到两句清晰的中文（或与题目语言一致）的理由，说明为何匹配受众、风格与主题语境，不能为空；
4. 只输出一个 JSON 对象，格式为 {"theme_id": "...", "rationale": "...", "runner_up": "..."}，不要 Markdown 或额外解释。
"""

# Broad domain-category guardrails strictly for rejecting avoid_for anti-picks (never used for selection)
_AVOID_CATEGORY_PATTERNS: dict[str, re.Pattern[str]] = {
    "clinical healthcare & medicine": re.compile(r"医学|临床|医院|门诊|糖尿病|病理|公共卫生|clinical|medical|hospital|patient|medicine", re.I),
    "quantitative finance & economics": re.compile(r"财报|财政|宏观经济|金融|基金|证券|finance|financial|macroeconomic|fiscal|quarterly", re.I),
    "computing & engineering disciplines": re.compile(r"软件工程|算法|神经网络|大模型|量子计算|区块链|semiconductor|software|algorithm|computing", re.I),
    "earth & ecological sciences": re.compile(r"生态学|气候科学|湿地|生物多样性|ecology|climate science|wetland|conservation", re.I),
    "field ecology surveys": re.compile(r"野外生态|生态调查|湿地保护|field ecology|botanical fieldwork", re.I),
    "culinary & beverage craft": re.compile(r"咖啡|烘焙|餐饮|饮品|茶饮|coffee|espresso|roastery|culinary|cafe", re.I),
    "fine-arts exhibitions": re.compile(r"美术馆|艺术史|文艺复兴|油画|雕塑|museum exhibition|fine arts|painting|sculpture", re.I),
    "built-environment & structural history": re.compile(r"建筑史|古迹|遗产建筑|architecture|monument|heritage building", re.I),
    "cultural heritage studies": re.compile(r"文化遗产|古迹保护|heritage", re.I),
    "semiconductor hardware": re.compile(r"半导体|芯片|光刻|semiconductor|wafer|chip", re.I),
    "hospitality & retail": re.compile(r"酒店|餐饮门店|零售门店|hospitality|retail store", re.I),
    "informal classroom talks": re.compile(r"班会|趣味科普|casual talk|informal", re.I),
}


def _flatten_text(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, (list, tuple)):
        return " ".join(_flatten_text(v) for v in value)
    return str(value or "")


def _check_anti_pick(
    theme_id: str,
    production: ProductionPlan | None,
    presets: Mapping[str, Any],
) -> str | None:
    if production is None:
        return None
    meta = presets.get(theme_id) or {}
    avoid_list = [str(a).strip().casefold() for a in meta.get("avoid_for", []) if str(a).strip()]
    if not avoid_list:
        return None
    context = " ".join(
        [
            _flatten_text(production.topic),
            _flatten_text(production.purpose),
            _flatten_text(production.audience),
            _flatten_text(production.style),
        ]
    )
    for cat in avoid_list:
        pat = _AVOID_CATEGORY_PATTERNS.get(cat)
        if pat is not None and pat.search(context):
            return cat
    return None


def _parse_theme_choice(
    raw: Any,
    *,
    production: ProductionPlan | None = None,
    presets: Mapping[str, Any] | None = None,
) -> tuple[str, str, str | None, bool]:
    if not isinstance(raw, dict):
        raise ValueError("theme selection output must be a JSON object")
    cand = str(raw.get("theme_id") or "").strip()
    rat = str(raw.get("rationale") or "").strip()
    if cand not in THEMES:
        raise ValueError(f"unknown theme_id {cand!r}; must be one of {sorted(THEMES)}")
    if not rat:
        raise ValueError("rationale must be a non-empty 1-2 sentence explanation")

    anti_hit = _check_anti_pick(cand, production, presets or {})
    if anti_hit is not None:
        raise ValueError(
            f"anti-pick violation: theme {cand!r} lists {anti_hit!r} in avoid_for; choose a domain-appropriate theme"
        )

    # Baote 2026-11-30 patch (Option A enhanced):
    # - When runner_up is provided, strictly validate it is in THEMES and != theme_id (retry on violation).
    # - When runner_up is absent (e.g. legacy frozen smoke TH_response_1.json), allow through and record
    #   runner_up_missing=True without fabricating a runner_up in rationale.
    if "runner_up" in raw and raw.get("runner_up") is not None:
        ru_raw = raw.get("runner_up")
        if not isinstance(ru_raw, str) or not ru_raw.strip():
            raise ValueError("runner_up, when present, must be a non-empty theme_id string")
        ru = ru_raw.strip()
        if ru not in THEMES:
            raise ValueError(f"unknown runner_up {ru!r}; must be one of {sorted(THEMES)}")
        if ru == cand:
            raise ValueError(f"runner_up {ru!r} must differ from selected theme_id {cand!r}")
        ru_hit = _check_anti_pick(ru, production, presets or {})
        if ru_hit is not None:
            raise ValueError(
                f"anti-pick violation: runner_up {ru!r} lists {ru_hit!r} in avoid_for; "
                "choose a domain-appropriate runner_up"
            )
        return cand, rat, ru, False

    return cand, rat, None, True


def select_theme(
    production: ProductionPlan,
    slide_plan: SlidePlan | None = None,
    *,
    client: ChatClient | Any | None = None,
) -> ThemeSelection:
    """Select an appropriate theme from the 8-theme library via Stage TH (agent/LLM) or fixed no-client fallback.

    - When ``client is None``: returns fixed ``academic-default`` with ``method='keyword_fallback'`` (preserving
      existing PageDesign contract) and honest rationale stating no keyword matching was performed.
    - When ``client`` is supplied: runs single-step Stage TH requesting ``{theme_id, rationale, runner_up}``,
      rejecting unknown IDs, ``avoid_for`` anti-picks, and invalid ``runner_up`` values without silent fallback.
    """
    del slide_plan
    if client is None:
        return ThemeSelection(
            theme_id=DEFAULT_THEME_ID,
            rationale=NO_CLIENT_FALLBACK_RATIONALE,
            method="keyword_fallback",
            runner_up=None,
            runner_up_missing=False,
        )

    index = load_selection_index()
    presets = index.get("presets") or {}
    catalog = {
        tid: {
            "mood": (presets.get(tid) or {}).get("mood", []),
            "tone": (presets.get(tid) or {}).get("tone", ""),
            "formality": (presets.get(tid) or {}).get("formality", ""),
            "density": (presets.get(tid) or {}).get("density", ""),
            "scheme": (presets.get(tid) or {}).get("scheme", ""),
            "best_for": (presets.get(tid) or {}).get("best_for", []),
            "avoid_for": (presets.get(tid) or {}).get("avoid_for", []),
        }
        for tid in sorted(THEMES)
    }
    user_payload = {
        "topic": production.topic,
        "purpose": production.purpose,
        "audience": production.audience,
        "style": production.style,
        "themes": catalog,
    }
    messages = [
        {"role": "system", "content": _TH_SYSTEM_PROMPT},
        {
            "role": "user",
            "content": json.dumps(user_payload, ensure_ascii=False, indent=2),
        },
    ]
    if hasattr(client, "set_stage"):
        client.set_stage("TH")

    res = complete_json(
        client,
        messages,
        lambda raw: _parse_theme_choice(raw, production=production, presets=presets),
    )
    cand, rat, runner_up, runner_up_missing = res.value
    desc = client.describe() if hasattr(client, "describe") else {}
    method = "agent" if (isinstance(client, AgentClient) or desc.get("backend") == "agent") else "llm"
    return ThemeSelection(
        theme_id=cand,
        rationale=rat,
        method=method,
        runner_up=runner_up,
        runner_up_missing=runner_up_missing,
    )
