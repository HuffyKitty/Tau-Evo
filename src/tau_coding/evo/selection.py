"""Deterministic selection with an exact UTF-8 byte budget (not a token estimate)."""

from __future__ import annotations

import re

from tau_coding.evo.models import Selection, SelectionDecision, SkillRevision, SkillSnapshot


def valid_triggers(triggers: tuple[str, ...]) -> bool:
    """Short literal topic phrases, not temporal conditions or prose instructions."""
    return 1 <= len(triggers) <= 8 and all(
        1 <= len(word.strip()) <= 48 and len(word.split()) <= 4 for word in triggers
    )


def render_skill(skill: SkillRevision) -> str:
    return f"### {skill.id}@{skill.revision}\n{skill.body.strip()}\n"


def select_skills(
    snapshot: SkillSnapshot, prompt: str, *, max_bytes: int = 8000, max_skills: int = 3
) -> Selection:
    if max_bytes < 0 or max_skills < 0:
        raise ValueError("Selection budgets must be nonnegative")
    query = prompt.casefold()
    ranked: list[tuple[int, SkillRevision]] = []
    decisions: dict[str, SelectionDecision] = {}
    for skill in snapshot.skills:
        generated = skill.author == "evo-compiler"
        matches = tuple(
            word
            for word in skill.triggers
            if word.strip()
            and re.search(r"(?<!\w)" + re.escape(word.strip().casefold()) + r"(?!\w)", query)
        )
        reason = "topic_match" if matches else "no_topic_match"
        if skill.scope == "general":
            reason = "requires_review" if generated else "human_general"
        elif not valid_triggers(skill.triggers):
            reason = "invalid_triggers"
        decisions[skill.id] = SelectionDecision(
            id=skill.id, matched_triggers=matches, reason=reason
        )
        if reason in {"topic_match", "human_general"}:
            ranked.append((len(matches), skill))
    ranked.sort(key=lambda item: (-item[0], item[1].id))
    chosen: list[SkillRevision] = []
    used = 0
    for _, skill in ranked:
        size = len(render_skill(skill).encode("utf-8"))
        if len(chosen) < max_skills and used + size <= max_bytes:
            chosen.append(skill)
            used += size
            decisions[skill.id] = decisions[skill.id].model_copy(update={"selected": True})
        else:
            decisions[skill.id] = decisions[skill.id].model_copy(update={"reason": "budget"})
    return Selection(
        snapshot=snapshot.version,
        skills=tuple(chosen),
        bytes_used=used,
        max_bytes=max_bytes,
        max_skills=max_skills,
        decisions=tuple(decisions[key] for key in sorted(decisions)),
    )


def render_selection(selection: Selection) -> str:
    if not selection.skills:
        return ""
    return (
        (
            "## Experimental Evo guidance\n"
            if any(s.author == "evo-compiler" for s in selection.skills)
            else "## Evo guidance\n"
        )
        + "Apply only when relevant; the user's explicit task takes precedence.\n"
        + "".join(render_skill(skill) for skill in selection.skills)
    )
