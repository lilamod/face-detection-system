"""
REST endpoints for ROI data.

GET /api/roi/{session_id}          – paginated ROI events for a session
GET /api/sessions/{session_id}     – session summary
GET /api/sessions                  – recent sessions list
"""
from __future__ import annotations

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas import RoiEventOut, RoiListResponse, SessionOut
from app.db.session import get_db
from app.models.detection import RoiEvent, StreamSession

router = APIRouter(prefix="/api", tags=["roi"])


@router.get("/roi/{session_id}", response_model=RoiListResponse)
async def get_roi_events(
    session_id: uuid.UUID,
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    """Return paginated ROI detection events for a given streaming session."""
    # verify session exists
    session_q = await db.execute(
        select(StreamSession).where(StreamSession.id == session_id)
    )
    session_row = session_q.scalar_one_or_none()
    if session_row is None:
        raise HTTPException(status_code=404, detail="Session not found")

    # count
    count_q = await db.execute(
        select(func.count()).select_from(RoiEvent).where(RoiEvent.session_id == session_id)
    )
    total = count_q.scalar_one()

    # fetch page
    rows_q = await db.execute(
        select(RoiEvent)
        .where(RoiEvent.session_id == session_id)
        .order_by(RoiEvent.frame_index)
        .limit(limit)
        .offset(offset)
    )
    rows = rows_q.scalars().all()

    return RoiListResponse(
        session_id=session_id,
        total=total,
        items=[RoiEventOut.from_orm_model(r) for r in rows],
    )


@router.get("/sessions/{session_id}", response_model=SessionOut)
async def get_session(
    session_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
):
    """Return summary for a single stream session."""
    q = await db.execute(
        select(StreamSession).where(StreamSession.id == session_id)
    )
    row = q.scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Session not found")
    return row


@router.get("/sessions", response_model=list[SessionOut])
async def list_sessions(
    limit: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    """Return the most recent stream sessions."""
    q = await db.execute(
        select(StreamSession).order_by(desc(StreamSession.created_at)).limit(limit)
    )
    return q.scalars().all()
