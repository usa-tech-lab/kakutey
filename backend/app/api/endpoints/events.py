from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.core.broadcaster import broadcaster

router = APIRouter(prefix="/api/events", tags=["events"])


@router.get("")
async def sse_stream():
    async def generate():
        async for msg in broadcaster.subscribe():
            yield f"data: {msg}\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
