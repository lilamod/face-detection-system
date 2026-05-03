"""
Pydantic v2 schemas – the public API contracts.
"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, ConfigDict


# ── Session ───────────────────────────────────────────────────────────────────

class SessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime
    ended_at: Optional[datetime]
    client_ip: Optional[str]
    total_frames: int
    frames_with_face: int
    is_active: bool


# ── ROI event ─────────────────────────────────────────────────────────────────

class BoundingBox(BaseModel):
    x: int = Field(..., ge=0, description="Left edge, pixels")
    y: int = Field(..., ge=0, description="Top edge, pixels")
    w: int = Field(..., gt=0, description="Width, pixels")
    h: int = Field(..., gt=0, description="Height, pixels")


class RoiEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    session_id: uuid.UUID
    frame_index: int
    captured_at: datetime
    bbox: BoundingBox
    confidence: float = Field(..., ge=0.0, le=1.0)
    landmarks_json: Optional[str]

    @classmethod
    def from_orm_model(cls, row) -> "RoiEventOut":
        return cls(
            id=row.id,
            session_id=row.session_id,
            frame_index=row.frame_index,
            captured_at=row.captured_at,
            bbox=BoundingBox(x=row.bbox_x, y=row.bbox_y, w=row.bbox_w, h=row.bbox_h),
            confidence=row.confidence,
            landmarks_json=row.landmarks_json,
        )


class RoiListResponse(BaseModel):
    session_id: uuid.UUID
    total: int
    items: list[RoiEventOut]


# ── WebSocket frame metadata (sent over the data channel) ─────────────────────

class FrameMeta(BaseModel):
    """JSON payload pushed alongside each annotated video frame."""
    frame_index: int
    face_found: bool
    bbox: Optional[BoundingBox]
    confidence: Optional[float]
    session_id: str
