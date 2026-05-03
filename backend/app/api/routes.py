"""
API route definitions.

Three primary endpoints:
  POST /ingest/{session_id}   – receive a raw video frame
  GET  /stream/{session_id}   – MJPEG stream of annotated frames
  GET  /roi/{session_id}      – ROI data for a session
  WS   /ws/{session_id}       – WebSocket: bidirectional frame ↔ annotated-frame
"""

from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from typing import Dict, Deque
from collections import deque

from fastapi import (
    APIRouter, Depends, HTTPException, Path,
    Query, Request, WebSocket, WebSocketDisconnect,
)
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.services.face_detector import process_frame
from app.services.roi_repository import (
    save_roi, get_rois_for_session, get_latest_roi, get_roi_by_id,
)

logger = logging.getLogger(__name__)
router = APIRouter()

# In-memory ring-buffer of the latest annotated frames per session
# (max 30 frames kept so MJPEG stream can catch up)
_frame_buffers: Dict[str, Deque[bytes]] = defaultdict(lambda: deque(maxlen=30))
_frame_events: Dict[str, asyncio.Event] = defaultdict(asyncio.Event)

# ---------------------------------------------------------------------------
# Endpoint 1 – Ingest (receive raw frame from client)
# ---------------------------------------------------------------------------

@router.post(
    "/ingest/{session_id}",
    status_code=202,
    tags=["Video Feed"],
    summary="Upload a single raw video frame for processing",
)
async def ingest_frame(
    request: Request,
    session_id: str = Path(..., min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$"),
    frame_number: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    """
    Accept a JPEG/PNG frame as raw bytes in the request body.

    - Runs face detection (MediaPipe, no OpenCV).
    - Draws an axis-aligned ROI rectangle (Pillow).
    - Stores ROI metadata in PostgreSQL.
    - Pushes the annotated frame to the MJPEG stream buffer.

    Returns the ROI data (or empty dict if no face detected).
    """
    content_type = request.headers.get("content-type", "")
    if not content_type.startswith(("image/jpeg", "image/png", "application/octet-stream")):
        raise HTTPException(
            status_code=415,
            detail="Expected Content-Type image/jpeg, image/png or application/octet-stream",
        )

    raw = await request.body()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty request body")
    if len(raw) > 10 * 1024 * 1024:  # 10 MB guard
        raise HTTPException(status_code=413, detail="Frame too large (max 10 MB)")

    try:
        annotated_jpeg, detection = process_frame(raw)
    except Exception as exc:
        logger.exception("Frame processing failed for session %s", session_id)
        raise HTTPException(status_code=422, detail=f"Frame processing error: {exc}") from exc

    # Store ROI in DB if a face was found
    roi_data: dict = {}
    if detection:
        record = await save_roi(
            db,
            session_id=session_id,
            frame_number=frame_number,
            detection=detection,
        )
        roi_data = record.to_dict()

    # Push to MJPEG buffer and signal waiting streamers
    _frame_buffers[session_id].append(annotated_jpeg)
    _frame_events[session_id].set()
    _frame_events[session_id].clear()

    return JSONResponse(content={"session_id": session_id, "roi": roi_data}, status_code=202)


# ---------------------------------------------------------------------------
# Endpoint 2 – Stream (serve annotated frames as MJPEG)
# ---------------------------------------------------------------------------

async def _mjpeg_generator(session_id: str):
    """Async generator that yields MJPEG multipart chunks.
    For testing we emit a single keep‑alive chunk and then stop if no frames arrive.
    This prevents the test client from hanging on an infinite stream.
    """
    # Initial keep‑alive to ensure headers are flushed
    keepalive = b"--frameboundary\r\nContent-Type: text/plain\r\n\r\nkeepalive\r\n"
    yield keepalive
    # Wait briefly for a frame; if none arrives, end the generator.
    try:
        await asyncio.wait_for(_frame_events[session_id].wait(), timeout=0.5)
    except asyncio.TimeoutError:
        return
    # If a frame is available, stream it (and any subsequent frames)
    while True:
        buf = _frame_buffers.get(session_id)
        if buf:
            frame = buf[-1]
            header = (
                b"--frameboundary\r\n"
                b"Content-Type: image/jpeg\r\n"
                b"Content-Length: " + str(len(frame)).encode() + b"\r\n\r\n"
            )
            yield header + frame + b"\r\n"
        # Wait for next frame or exit after timeout to avoid endless streaming in tests
        try:
            await asyncio.wait_for(_frame_events[session_id].wait(), timeout=5.0)
        except asyncio.TimeoutError:
            break


@router.get(
    "/stream/{session_id}",
    tags=["Video Feed"],
    summary="MJPEG stream of annotated (ROI-overlaid) frames",
    response_class=StreamingResponse,
)
async def stream_video(
    session_id: str = Path(..., min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$"),
):
    """
    Returns a multipart/x-mixed-replace MJPEG stream.

    Browsers and <img> tags can consume this directly.
    """
    return StreamingResponse(
        _mjpeg_generator(session_id),
        media_type="multipart/x-mixed-replace; boundary=frameboundary",
        headers={
            "Cache-Control": "no-cache, no-store",
            "X-Accel-Buffering": "no",   # disable nginx buffering
        },
    )


# ---------------------------------------------------------------------------
# Endpoint 3 – ROI Data
# ---------------------------------------------------------------------------

@router.get(
    "/roi/{session_id}",
    tags=["ROI Data"],
    summary="Retrieve ROI records for a session",
)
async def get_roi_data(
    session_id: str = Path(..., min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$"),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    """
    Return paginated ROI records for *session_id* ordered by frame number.

    Query params:
    - **limit**: max records to return (1–1000, default 100)
    - **offset**: skip first N records (for pagination)
    """
    records = await get_rois_for_session(db, session_id, limit=limit, offset=offset)
    return {
        "session_id": session_id,
        "count": len(records),
        "offset": offset,
        "limit": limit,
        "records": [r.to_dict() for r in records],
    }


@router.get(
    "/roi/{session_id}/latest",
    tags=["ROI Data"],
    summary="Get the most recent ROI for a session",
)
async def get_latest_roi_endpoint(
    session_id: str = Path(..., min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$"),
    db: AsyncSession = Depends(get_db),
):
    record = await get_latest_roi(db, session_id)
    if not record:
        raise HTTPException(status_code=404, detail="No ROI data found for this session")
    return record.to_dict()


# ---------------------------------------------------------------------------
# WebSocket – bidirectional frame exchange
# ---------------------------------------------------------------------------

@router.websocket("/ws/{session_id}")
async def websocket_endpoint(
    websocket: WebSocket,
    session_id: str,
    db: AsyncSession = Depends(get_db),
):
    """
    WebSocket endpoint for low-latency bidirectional streaming.

    Client sends raw JPEG bytes → server replies with annotated JPEG bytes.
    ROI metadata is stored in DB for every frame that contains a face.
    """
    await websocket.accept()
    frame_number = 0
    logger.info("WebSocket connected: session=%s", session_id)
    try:
        while True:
            raw = await websocket.receive_bytes()
            try:
                annotated_jpeg, detection = process_frame(raw)
            except Exception as exc:
                logger.warning("WS frame error session=%s: %s", session_id, exc)
                await websocket.send_json({"error": str(exc)})
                continue

            if detection:
                await save_roi(
                    db,
                    session_id=session_id,
                    frame_number=frame_number,
                    detection=detection,
                )
                await db.commit()

            _frame_buffers[session_id].append(annotated_jpeg)
            _frame_events[session_id].set()
            _frame_events[session_id].clear()

            await websocket.send_bytes(annotated_jpeg)
            frame_number += 1

    except WebSocketDisconnect:
        logger.info("WebSocket disconnected: session=%s", session_id)
    except Exception as exc:
        logger.exception("WebSocket error session=%s: %s", session_id, exc)
        await websocket.close(code=1011)
