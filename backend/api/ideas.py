"""Idea-chat routes + Channel DNA finalize handoff.

``POST /projects/{id}/idea/message`` persists the user's message, then streams
the assistant reply token-by-token as Server-Sent Events while accumulating the
full text to persist as an assistant :class:`IdeaMessage` once the stream ends.
``GET /projects/{id}/idea/messages`` returns the full transcript.

The assistant acts as a master **Idea Director**: it leads the conversation to
choose and sharpen one direction. When the user is happy,
``POST /projects/{id}/idea/finalize`` distils the transcript into a structured
Channel DNA, persists it, and advances the project to the research stage.

The LLM is reached lazily through ``backend.llm.router`` so this module imports
without network access or API keys; any router/network error is surfaced to the
client (SSE ``error`` event for streaming, or an offline fallback for finalize).
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Any, Dict, Iterator, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlmodel import Session

from backend.db import ProjectStatus, get_project, get_session

from ._sse import sse_event
from .dna import dna_to_out
from .schemas import IdeaFinalizeResult, IdeaMessageIn, IdeaMessageOut, ProjectOut

router = APIRouter(prefix="/projects", tags=["ideas"])

IDEA_SYSTEM_PROMPT = (
    "You are the Idea Director - a master YouTube strategist and creative "
    "partner. Your job in this chat is to help the user choose and sharpen ONE "
    "video direction. Lead the conversation: ask sharp, specific questions, "
    "surface 2-3 concrete angles with real hooks, and pressure-test the promise "
    "and the audience. Every line you suggest must have weight - no slop, no "
    "filler, no generic advice. When the user signals they are happy with a "
    "direction, tell them they can lock it in to auto-fill the Channel DNA for "
    "the next stage."
)

IDEA_FINALIZE_PROMPT = (
    "You are the Idea Director finalizing a chosen video direction into a "
    "structured Channel DNA. Read the full conversation and distil ONLY what was "
    "actually decided - do not invent facts. Return ONLY a JSON object (no prose, "
    "no code fences) with keys: niche (string), angle (string), audience "
    "(string), tone (string), summary (string), hooks_that_work (string[]), "
    "gaps_to_exploit (string[]), audience_promises (string[]), recurring_beats "
    "(string[]), pacing (string[]), competitor_handles (string[]). Use empty "
    "strings/arrays for anything genuinely undecided."
)


@router.get("/{project_id}/idea/messages", response_model=List[IdeaMessageOut])
def list_transcript(
    project_id: int, session: Session = Depends(get_session)
) -> List[IdeaMessageOut]:
    """Return the project's idea-chat transcript in chronological order."""
    if get_project(session, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    from backend.db import list_idea_messages

    return list_idea_messages(session, project_id)


@router.post("/{project_id}/idea/message")
def post_message(
    project_id: int,
    body: IdeaMessageIn,
    session: Session = Depends(get_session),
) -> StreamingResponse:
    """Persist a user message and stream the assistant reply as SSE."""
    if get_project(session, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return StreamingResponse(
        _idea_event_stream(project_id, body.content),
        media_type="text/event-stream",
    )


def _augment_system_prompt(session: Session, project_id: int) -> str:
    """Append any known Channel DNA to the Idea Director system prompt."""
    base = IDEA_SYSTEM_PROMPT
    try:
        from backend.db import get_channel_dna, loads_json

        dna = get_channel_dna(session, project_id)
    except Exception:
        dna = None
    if dna is None:
        return base
    ctx: List[str] = []
    if dna.niche:
        ctx.append(f"Niche: {dna.niche}")
    if dna.angle:
        ctx.append(f"Angle: {dna.angle}")
    if dna.audience:
        ctx.append(f"Audience: {dna.audience}")
    if dna.tone:
        ctx.append(f"Tone: {dna.tone}")
    try:
        hooks = loads_json(dna.hooks_that_work_json) or []
        gaps = loads_json(dna.gaps_to_exploit_json) or []
        titles = loads_json(dna.competitor_titles_json) or []
    except Exception:
        hooks, gaps, titles = [], [], []
    if hooks:
        ctx.append("Hooks that work: " + "; ".join(hooks[:6]))
    if gaps:
        ctx.append("Gaps to exploit: " + "; ".join(gaps[:6]))
    if titles:
        ctx.append("Recent competitor titles: " + "; ".join(titles[:8]))
    if not ctx:
        return base
    return base + "\n\nKNOWN CHANNEL DNA (build on and refine this):\n- " + "\n- ".join(ctx)


def _idea_event_stream(project_id: int, user_text: str) -> Iterator[str]:
    """Yield SSE events for one assistant turn."""
    from sqlmodel import Session as _Session

    from backend.db import add_idea_message, get_engine, list_idea_messages

    with _Session(get_engine()) as session:
        add_idea_message(
            session, project_id=project_id, role="user", content=user_text
        )
        history = list_idea_messages(session, project_id)
        messages: List[Dict[str, str]] = [
            {"role": "system", "content": _augment_system_prompt(session, project_id)}
        ]
        for message in history:
            role = (
                message.role.value
                if hasattr(message.role, "value")
                else str(message.role)
            )
            messages.append({"role": role, "content": message.content})

        collected: List[str] = []
        try:
            from backend.llm.router import for_role

            llm = for_role("idea")
            for delta in llm.stream(messages):
                collected.append(delta)
                yield sse_event({"delta": delta})
        except Exception as exc:  # offline / no key / provider error
            yield sse_event({"error": str(exc)}, event="error")

        assistant_text = "".join(collected)
        if assistant_text:
            saved = add_idea_message(
                session,
                project_id=project_id,
                role="assistant",
                content=assistant_text,
            )
            yield sse_event({"done": True, "message_id": saved.id}, event="done")
        else:
            yield sse_event({"done": True}, event="done")


def _strip_code_fence(text: str) -> str:
    """Remove a leading/trailing Markdown code fence if present."""
    stripped = (text or "").strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```[a-zA-Z0-9]*\n?", "", stripped)
        if stripped.endswith("```"):
            stripped = stripped[:-3]
    return stripped.strip()


def _parse_json_object(text: str) -> Optional[Dict[str, Any]]:
    """Best-effort parse of a single JSON object from model output."""
    cleaned = _strip_code_fence(text)
    if not cleaned:
        return None
    try:
        value = json.loads(cleaned)
        return value if isinstance(value, dict) else None
    except Exception:
        pass
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        try:
            value = json.loads(cleaned[start : end + 1])
            return value if isinstance(value, dict) else None
        except Exception:
            return None
    return None


_DNA_SCALARS = ("niche", "angle", "audience", "tone", "summary")
_DNA_LISTS = (
    "hooks_that_work",
    "gaps_to_exploit",
    "audience_promises",
    "recurring_beats",
    "pacing",
    "competitor_handles",
    "competitor_titles",
)


def _clean_proposal(proposal: Dict[str, Any]) -> Dict[str, Any]:
    """Keep only known keys with the right shapes from an LLM proposal."""
    out: Dict[str, Any] = {}
    for key in _DNA_SCALARS:
        value = proposal.get(key)
        if isinstance(value, str) and value.strip():
            out[key] = value.strip()
    for key in _DNA_LISTS:
        value = proposal.get(key)
        if isinstance(value, list):
            cleaned = [str(item).strip() for item in value if str(item).strip()]
            if cleaned:
                out[key] = cleaned
    return out


def _fallback_summary(history: List[Any]) -> str:
    """Build a minimal summary from the last few user messages (offline mode)."""
    user_lines = [
        m.content
        for m in history
        if (m.role.value if hasattr(m.role, "value") else str(m.role)) == "user"
    ]
    tail = user_lines[-3:]
    return " ".join(line.strip() for line in tail).strip()


@router.post("/{project_id}/idea/finalize", response_model=IdeaFinalizeResult)
def finalize_idea(
    project_id: int, session: Session = Depends(get_session)
) -> IdeaFinalizeResult:
    """Distil the idea chat into Channel DNA and advance the project.

    Runs the Idea Director once over the full transcript to produce structured
    DNA JSON, persists it, sets the project niche, and moves the project to the
    research stage. Falls back to a transcript-derived summary if the LLM is
    unavailable, so the handoff always succeeds.
    """
    project = get_project(session, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    from backend.db import list_idea_messages, upsert_channel_dna

    history = list_idea_messages(session, project_id)
    if not history:
        raise HTTPException(
            status_code=400,
            detail="Discuss the idea first - there is nothing to finalize yet.",
        )

    transcript_lines = []
    for message in history:
        role = (
            message.role.value
            if hasattr(message.role, "value")
            else str(message.role)
        )
        transcript_lines.append(f"{role}: {message.content}")
    transcript = "\n".join(transcript_lines)

    proposal: Optional[Dict[str, Any]] = None
    llm_used = False
    note: Optional[str] = None
    try:
        from backend.llm.router import for_role

        llm = for_role("idea")
        raw = llm.chat(
            [
                {"role": "system", "content": IDEA_FINALIZE_PROMPT},
                {
                    "role": "user",
                    "content": (
                        "Conversation transcript:\n\n"
                        + transcript
                        + "\n\nProduce the Channel DNA JSON now."
                    ),
                },
            ]
        )
        proposal = _parse_json_object(raw)
        llm_used = proposal is not None
        if proposal is None:
            note = "Model reply was not valid JSON; filled from transcript instead."
    except Exception as exc:
        note = f"LLM unavailable ({exc}); filled from transcript instead."

    if not proposal:
        proposal = {
            "niche": project.niche or project.title,
            "summary": _fallback_summary(history),
        }

    fields = _clean_proposal(proposal)
    dna = upsert_channel_dna(session, project_id=project_id, **fields)

    if fields.get("niche"):
        project.niche = fields["niche"]
    project.status = ProjectStatus.researching
    project.updated_at = datetime.utcnow()
    session.add(project)
    session.commit()
    session.refresh(project)

    return IdeaFinalizeResult(
        dna=dna_to_out(dna),
        project=ProjectOut.model_validate(project),
        llm_used=llm_used,
        note=note,
    )
