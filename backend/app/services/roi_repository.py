"""Data-access layer for ROIRecord persistence and retrieval."""

from __future__ import annotations

from typing import List, Optional
from uuid import UUID

from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.roi import ROIRecord
from app.services.face_detector import DetectionResult


async def save_roi(
    db: AsyncSession,
    *,
    session_id: str,
    frame_number: int,
    detection: DetectionResult,
) -> ROIRecord:
    """Persist a single ROI record and return it."""
    record = ROIRecord(
        session_id=session_id,
        frame_number=frame_number,
        x=detection.x,
        y=detection.y,
        width=detection.width,
        height=detection.height,
        frame_width=detection.frame_width,
        frame_height=detection.frame_height,
        confidence=detection.confidence,
    )
    db.add(record)
    await db.flush()   # obtain id without committing
    return record


async def get_rois_for_session(
    db: AsyncSession,
    session_id: str,
    limit: int = 100,
    offset: int = 0,
) -> List[ROIRecord]:
    """Return ROI records for a session ordered by frame number (asc)."""
    result = await db.execute(
        select(ROIRecord)
        .where(ROIRecord.session_id == session_id)
        .order_by(ROIRecord.frame_number)
        .limit(limit)
        .offset(offset)
    )
    return list(result.scalars().all())


async def get_latest_roi(
    db: AsyncSession,
    session_id: str,
) -> Optional[ROIRecord]:
    """Return the most recent ROI for a session (useful for polling clients)."""
    result = await db.execute(
        select(ROIRecord)
        .where(ROIRecord.session_id == session_id)
        .order_by(desc(ROIRecord.frame_number))
        .limit(1)
    )
    return result.scalars().first()


async def get_roi_by_id(
    db: AsyncSession,
    roi_id: UUID,
) -> Optional[ROIRecord]:
    return await db.get(ROIRecord, roi_id)
