"""
WebSocket endpoint: /ws/stream/{session_id}

The client (browser) sends raw JPEG frames as binary WebSocket messages.
For each frame the server:
  1. Runs face detection (MTCNN + Pillow, no OpenCV).
  2. Stores ROI metadata in PostgreSQL.
  3. Sends back the annotated JPEG + a JSON metadata message.
"""
from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas import BoundingBox, FrameMeta
from app.core.config import get_settings
from app.db.session import get_db
from app.models.detection import RoiEvent, StreamSession
from app.services.detector import detect_and_annotate

logger = logging.getLogger(__name__)
router = APIRouter()
settings = get_settings()


@router.websocket("/ws/stream/{session_id}")
async def websocket_stream(
    websocket: WebSocket,
    session_id: str,
    db: AsyncSession = Depends(get_db),
):
    """
    Bi-directional WebSocket:
    - Receives: binary JPEG frames from the browser webcam.
    - Sends:    annotated JPEG frame (binary) then JSON metadata (text).
    """
    await websocket.accept()
    client_ip: str | None = None
    if websocket.client:
        client_ip = websocket.client.host

    # Validate / create session UUID
    try:
        session_uuid = uuid.UUID(session_id)
    except ValueError:
        await websocket.close(code=1008, reason="Invalid session_id")
        return

    # Upsert stream session
    session_row = StreamSession(
        id=session_uuid,
        client_ip=client_ip,
        is_active=True,
    )
    db.add(session_row)
    await db.flush()

    frame_index = 0
    logger.info("WebSocket session started: %s  ip=%s", session_id, client_ip)

    try:
        while True:
            # Receive raw JPEG bytes from browser
            data = await websocket.receive_bytes()

            frame_index += 1
            annotated_bytes, detection = detect_and_annotate(
                data,
                confidence_threshold=settings.detection_confidence_threshold,
                max_dimension=settings.max_frame_dimension,
                jpeg_quality=settings.jpeg_quality,
            )

            # Persist ROI when face detected
            if detection.face_found:
                roi = RoiEvent(
                    session_id=session_uuid,
                    frame_index=frame_index,
                    bbox_x=detection.bbox_x,
                    bbox_y=detection.bbox_y,
                    bbox_w=detection.bbox_w,
                    bbox_h=detection.bbox_h,
                    confidence=detection.confidence,
                    landmarks_json=detection.landmarks_json,
                )
                db.add(roi)
                session_row.frames_with_face += 1

            session_row.total_frames = frame_index
            await db.flush()   # batch commits happen at request boundary

            # 1) Send annotated frame back as binary
            await websocket.send_bytes(annotated_bytes)

            # 2) Send metadata as JSON text message
            bbox = None
            if detection.face_found:
                bbox = BoundingBox(
                    x=detection.bbox_x, y=detection.bbox_y,
                    w=detection.bbox_w, h=detection.bbox_h,
                )
            meta = FrameMeta(
                frame_index=frame_index,
                face_found=detection.face_found,
                bbox=bbox,
                confidence=detection.confidence if detection.face_found else None,
                session_id=session_id,
            )
            await websocket.send_text(meta.model_dump_json())

    except WebSocketDisconnect:
        logger.info("WebSocket disconnected: %s  frames=%d", session_id, frame_index)
    except Exception as exc:
        logger.exception("WebSocket error in session %s: %s", session_id, exc)
        await websocket.close(code=1011, reason="Internal server error")
    finally:
        session_row.is_active = False
        session_row.ended_at = datetime.now(timezone.utc)
        await db.commit()
