"""Server-Sent Events endpoint streaming scheduler and redacted run updates."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse

from ..deps import AppState, AuthContext, get_app_state, require_admin

router = APIRouter(prefix="/api/v1/events", tags=["events"])


@router.get("/stream")
async def event_stream(
    request: Request,
    _: Annotated[AuthContext, Depends(require_admin)],
    state: Annotated[AppState, Depends(get_app_state)],
    once: bool = Query(default=False),
) -> StreamingResponse:
    """Stream real-time scheduler state and redacted workflow events over SSE."""

    async def _generator() -> AsyncIterator[str]:
        initial = {
            "type": "scheduler_state",
            "data": state.scheduler.get_status_snapshot(),
        }
        yield f"event: scheduler_state\ndata: {json.dumps(initial, ensure_ascii=False)}\n\n"
        if once:
            return
        async with state.event_bus.subscribe() as queue:
            while True:
                if await request.is_disconnected():
                    break
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15.0)
                except TimeoutError:
                    yield ": ping\n\n"
                    continue
                event_type = str(event.get("type", "message"))
                yield f"event: {event_type}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        _generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )
