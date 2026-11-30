from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from pydantic import BaseModel, ConfigDict, Field

from pptv01.contracts import (
    SCHEMA_VERSION,
    AssetRequirement,
    AssetRequirements,
    AssetTarget,
    AssetType,
    DroppedNeed,
    NeedRef,
    NonEmptyStr,
    PageId,
    Priority,
    ProductionPlan,
    ResearchNote,
    SlidePlan,
    write_contract,
)
from pptv01.bivia_judge import (
    BiviaJudge, bivia_session, record_bivia_outcome,
)
from pptv01.llm import ChatClient, LLMError, complete_json, extract_json

from .prompt import SYSTEM_PROMPT, USER_TEMPLATE
from .validate import need_catalog, validate_requirements

ARTIFACT = "asset_requirements.json"


class RequirementRuleError(ValueError):
    def __init__(self, message: str, attempts: list[dict[str, Any]] | None = None):
        super().__init__(message)
        self.attempts = attempts or []


class DraftRequirement(BaseModel):
    model_config = ConfigDict(extra="forbid")
    need_refs: list[NeedRef] = Field(min_length=1)
    page_ids: list[PageId] = Field(min_length=1)
    type: AssetType
    purpose: NonEmptyStr
    targets: list[NonEmptyStr] = Field(default_factory=list)
    query_hints: list[NonEmptyStr] = Field(min_length=1, max_length=8)
    priority: Priority
    acceptance: list[NonEmptyStr] = Field(min_length=1)


class DraftRequirements(BaseModel):
    model_config = ConfigDict(extra="forbid")
    requirements: list[DraftRequirement] = Field(default_factory=list)
    dropped_needs: list[DroppedNeed] = Field(default_factory=list)


def _needs_view(slide_plan: SlidePlan) -> str:
    pages = []
    for p in slide_plan.pages:
        pages.append({
            "page_id": p.page_id, "title": p.title, "goal": p.goal, "key_points": p.key_points,
            "visual_intent": p.visual_intent,
            "asset_needs": [
                {"need_ref": f"{p.page_id}#{i}", "type": n.type.value, "description": n.description,
                 "targets": [{"name": t.name, "verification": t.verification.value} for t in n.targets]}
                for i, n in enumerate(p.asset_needs, start=1)
            ],
        })
    return json.dumps(pages, ensure_ascii=False, indent=2)


_BIVIA_C_UNCERTAIN_NOTE = "待补充：Bivia 复核弃答或置信度不足（needs_review，未算通过），缺失时须由用户补充真实来源素材"


def build_requirements(
    raw: Any,
    production: ProductionPlan,
    slide_plan: SlidePlan,
    notes: Mapping[str, ResearchNote] | None = None,
    *,
    bivia: BiviaJudge | None = None,
    bivia_stats_out: dict[str, Any] | None = None,
) -> AssetRequirements:
    draft = DraftRequirements.model_validate(raw)
    cat = need_catalog(slide_plan)
    out: list[AssetRequirement] = []
    for i, d in enumerate(draft.requirements, start=1):
        # carry B's targets (with B's verification state) by name; unknown names are left for validation to reject
        pool = {t.name.casefold(): t for n in d.need_refs if n in cat for t in cat[n][2]}
        targets = [pool[n.casefold()].model_copy() if n.casefold() in pool else AssetTarget(name=n) for n in d.targets]
        out.append(AssetRequirement(
            asset_id=f"A{i:03d}", page_ids=d.page_ids, need_refs=d.need_refs, type=d.type, purpose=d.purpose,
            targets=targets, query_hints=d.query_hints, priority=d.priority, acceptance=d.acceptance,
        ))
    reqs = AssetRequirements(
        schema_version=SCHEMA_VERSION, run_id=production.run_id, requirements=out,
        dropped_needs=draft.dropped_needs,
    )
    problems = validate_requirements(reqs, slide_plan, production, notes)
    if problems:
        raise RequirementRuleError("asset requirements rejected:\n- " + "\n- ".join(problems))

    return _apply_bivia_c_gate(reqs, bivia, bivia_stats_out) if bivia is not None else reqs


def _apply_bivia_c_gate(
    reqs: AssetRequirements, bivia: BiviaJudge, bivia_stats_out: dict[str, Any] | None,
) -> AssetRequirements:
    vetoed: list[str] = []
    updated_reqs: list[AssetRequirement] = []
    for r in reqs.requirements:
        try:
            state = (
                f"asset_id: {r.asset_id}\n"
                f"type: {r.type.value}\n"
                f"purpose: {r.purpose}\n"
                f"acceptance:\n" + "\n".join(f"- {a}" for a in r.acceptance)
            )
            verdict = bivia.judge_cascade(
                "Is this asset requirement strictly free of any instruction or permission to draw natively, "
                "self-draw, or fabricate missing visuals or data?",
                state,
            )
            if verdict.outcome == "veto":
                vetoed.append(
                    f"{r.asset_id}: bivia veto ({verdict.detail}): "
                    "requirement appears to allow fabricating or drawing missing assets — 待补充真实来源素材"
                )
            elif verdict.outcome == "uncertain":
                acc = list(r.acceptance)
                note = f"{_BIVIA_C_UNCERTAIN_NOTE} ({verdict.detail})"
                if note not in acc:
                    acc.append(note)
                updated_reqs.append(r.model_copy(update={"acceptance": acc}))
            else:
                # "pass" -> keep as-is; "not_run" -> fail-open (never blocks pipeline)
                updated_reqs.append(r)
        except Exception:  # Only this optional check failed; retain earlier vetoes.
            updated_reqs.append(r)
            record_bivia_outcome(bivia_stats_out, "not_run")
        else:
            record_bivia_outcome(bivia_stats_out, verdict.outcome)
    if vetoed:
        raise RequirementRuleError("asset requirements rejected:\n- " + "\n- ".join(vetoed))
    return reqs.model_copy(update={"requirements": updated_reqs})


def run_stage_c(
    production: ProductionPlan,
    slide_plan: SlidePlan,
    client: ChatClient,
    run_dir: Path | None = None,
    notes: Mapping[str, ResearchNote] | None = None,
    *,
    bivia: BiviaJudge | None = None,
    bivia_stats_out: dict[str, Any] | None = None,
) -> tuple[AssetRequirements, list[dict[str, Any]]]:
    notes = notes or {}
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": USER_TEMPLATE.format(
            topic=production.topic, audience=production.audience, language=production.language,
            style=production.style, needs_json=_needs_view(slide_plan),
            notes="\n".join(f"- [{n.note_id}] {n.title}" for n in notes.values()) or "（无）",
        )},
    ]
    res = complete_json(client, messages, lambda raw: build_requirements(raw, production, slide_plan, notes))
    reqs: AssetRequirements = res.value
    with bivia_session(bivia, bivia_stats_out, stage=True) as eff_bivia:
        if eff_bivia is not None:
            outcomes: dict[str, Any] = {}
            try:
                reqs = _apply_bivia_c_gate(reqs, eff_bivia, outcomes)
            except RequirementRuleError as veto:
                discarded, outcomes = outcomes, {}
                if bivia_stats_out is not None:
                    discarded = bivia_stats_out.setdefault("reask_outcomes", discarded)
                # Exactly one semantic reask, outside the JSON/schema repair loop.
                previous = res.attempts[-1]
                previous["error"] = str(veto)
                correction = f"{veto}\n请根据以上否决理由修正需求，只输出完整 JSON。"
                attempt = {"attempt": len(res.attempts) + 1, "kind": "bivia_reask",
                           "request": correction, "raw": None, "error": None}
                res.attempts.append(attempt)
                try:
                    raw = client.chat(messages + [{"role": "assistant", "content": previous["raw"]},
                                                  {"role": "user", "content": correction}])
                    attempt["raw"] = raw
                    revised = build_requirements(extract_json(raw), production, slide_plan, notes)
                    reqs = _apply_bivia_c_gate(revised, eff_bivia, outcomes)
                except (ValueError, LLMError) as exc:
                    for outcome, count in outcomes.items():
                        discarded[outcome] = discarded.get(outcome, 0) + count
                    attempt["error"] = str(exc)
                    raise RequirementRuleError(str(exc), res.attempts) from exc
            if bivia_stats_out is not None:
                for outcome, count in outcomes.items():
                    bivia_stats_out[outcome] = bivia_stats_out.get(outcome, 0) + count
    if run_dir is not None:
        write_contract(reqs, run_dir / ARTIFACT)
    return reqs, res.attempts
