"""Idea-chat routes.

``POST /projects/{id}/idea/message`` persists the user's message, then streams
the assistant reply token-by-token as Server-Sent Events while accumulating the
full text to persist as an assistant :class:`IdeaMessage` once the stream ends.
``GET /projects/{id}/idea/messages`` returns the full transcript.

The LLM is reached lazily through ``backend.llm.router.for_role('idea')`` so this
module imports without network access or API keys; any router/network error is
surfaced to the client as an SSE ``error`` event rather than raising.
"""

from __future__ import annotations

from typing import Dict, Iterator, List

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlmodel import Session

from backend.db import get_project, get_session

from ._sse import sse_event
from .schemas import IdeaMessageIn, IdeaMessageOut

router = APIRouter(prefix="/projects", tags=["ideas"])

IDEA_SYSTEM_PROMPT = (
    "You are an incisive YouTube idea partner. Push for angles with weight \u2014 "
    "no slop, no filler. Help the user sharpen one video idea into something a "
    "viewer will genuinely enjoy. Ask sharp questions and propose concrete hooks."
)


@router.get("/{project_id}/idea/messages", response_model=List[IdeaMessageOut])
def list_transcript(
    project_id: int, session: Session = Depends(get_session)
) -> List[IdeaMessageOut]:
    """Return the project's idea-chat transcript in chronological order.

    Path is ``/idea/messages`` to mirror the streaming sibling
    ``/idea/message`` and the frontend's data loader.
    """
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


def _idea_event_stream(project_id: int, user_text: str) -> Iterator[str]:
    """Yield SSE events for one assistant turn.

    Opens its own DB session (the request-scoped dependency session would be
    closed before the generator finishes streaming). Persists the user message,
    streams assistant deltas, then persists the assembled assistant message.
    """
    from sqlmodel import Session as _Session

    from backend.db import add_idea_message, get_engine, list_idea_messages

    with _Session(get_engine()) as session:
        add_idea_message(
            session, project_id=project_id, role="user", content=user_text
        )
        history = list_idea_messages(session, project_id)
        messages: List[Dict[str, str]] = [
            {"role": "system", "content": IDEA_SYSTEM_PROMPT}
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
            yield sse_event(
                {"done": True, "message_id": saved.id}, event="done"
            )
        else:
            yield sse_event({"done": True}, event="done")
