"""
SQLAlchemy model for Region-of-Interest (ROI) records.

Each row captures the bounding-box returned by face detection for a
single video frame together with timing and confidence metadata.
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, Float, Integer, String, DateTime, Index
from sqlalchemy.dialects.postgresql import UUID

from app.db.database import Base


class ROIRecord(Base):
    """Axis-aligned minimal bounding box detected in a video frame."""

    __tablename__ = "roi_records"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    # Source stream identifier – allows multi-session tracking
    session_id = Column(String(64), nullable=False, index=True)

    # Zero-based sequential frame number within the session
    frame_number = Column(Integer, nullable=False)

    # Wall-clock timestamp (UTC) when the frame was processed
    captured_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    # Bounding-box coordinates (pixels, origin = top-left of frame)
    x = Column(Integer, nullable=False)   # left edge
    y = Column(Integer, nullable=False)   # top edge
    width = Column(Integer, nullable=False)
    height = Column(Integer, nullable=False)

    # Original frame dimensions (useful for normalising coordinates)
    frame_width = Column(Integer, nullable=False)
    frame_height = Column(Integer, nullable=False)

    # Detector confidence score [0.0, 1.0]
    confidence = Column(Float, nullable=False)

    # Composite index to speed up per-session chronological queries
    __table_args__ = (
        Index("ix_roi_session_frame", "session_id", "frame_number"),
    )

    def to_dict(self) -> dict:
        return {
            "id": str(self.id),
            "session_id": self.session_id,
            "frame_number": self.frame_number,
            "captured_at": self.captured_at.isoformat(),
            "roi": {
                "x": self.x,
                "y": self.y,
                "width": self.width,
                "height": self.height,
            },
            "frame_size": {
                "width": self.frame_width,
                "height": self.frame_height,
            },
            "confidence": self.confidence,
        }
