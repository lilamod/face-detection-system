"""
Face detection service using MediaPipe (no OpenCV).

MediaPipe's FaceDetection model returns normalised bounding boxes which
we convert to pixel coordinates.  PIL (Pillow) is used for all image
I/O and for drawing the ROI rectangle.
"""

from __future__ import annotations

import io
import logging
from dataclasses import dataclass
from typing import Optional, Tuple

import mediapipe as mp
import numpy as np
from PIL import Image, ImageDraw

from app.core.config import settings

logger = logging.getLogger(__name__)

# Initialise MediaPipe detector once at module load
_mp_face = mp.solutions.face_detection
_detector = _mp_face.FaceDetection(
    model_selection=0,                         # 0 = short-range (<2 m), fast
    min_detection_confidence=settings.DETECTION_CONFIDENCE,
)

# Visual style for the bounding-box overlay
BOX_COLOR = (0, 230, 118)   # vivid green
BOX_WIDTH = 3               # pixels


@dataclass
class DetectionResult:
    """Bounding box in pixel space plus metadata."""
    x: int
    y: int
    width: int
    height: int
    confidence: float
    frame_width: int
    frame_height: int


def _decode_frame(raw_bytes: bytes) -> Image.Image:
    """Decode JPEG / PNG bytes → PIL Image (RGB)."""
    img = Image.open(io.BytesIO(raw_bytes))
    if img.mode != "RGB":
        img = img.convert("RGB")
    # Downscale very large frames to keep latency low
    max_dim = settings.MAX_FRAME_DIMENSION
    if max(img.size) > max_dim:
        img.thumbnail((max_dim, max_dim), Image.LANCZOS)
    return img


def _encode_frame(img: Image.Image) -> bytes:
    """Encode PIL Image → JPEG bytes."""
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=settings.JPEG_QUALITY, optimize=True)
    return buf.getvalue()


def _draw_roi(img: Image.Image, det: DetectionResult) -> Image.Image:
    """
    Draw an axis-aligned minimal bounding box (ROI) on *img*.

    Uses PIL ImageDraw exclusively – OpenCV is not imported anywhere
    in this codebase.
    """
    draw = ImageDraw.Draw(img)
    x0, y0 = det.x, det.y
    x1, y1 = det.x + det.width, det.y + det.height

    # Outer rectangle
    for offset in range(BOX_WIDTH):
        draw.rectangle(
            [x0 - offset, y0 - offset, x1 + offset, y1 + offset],
            outline=BOX_COLOR,
        )

    # Corner accent marks (15 px arms)
    arm = 15
    for cx, cy, dx, dy in [
        (x0, y0,  arm,  arm),
        (x1, y0, -arm,  arm),
        (x0, y1,  arm, -arm),
        (x1, y1, -arm, -arm),
    ]:
        draw.line([(cx, cy), (cx + dx, cy)], fill=BOX_COLOR, width=BOX_WIDTH + 1)
        draw.line([(cx, cy), (cx, cy + dy)], fill=BOX_COLOR, width=BOX_WIDTH + 1)

    # Confidence label
    label = f"{det.confidence:.0%}"
    draw.text((x0 + 4, y0 - 16), label, fill=BOX_COLOR)

    return img


def process_frame(
    raw_bytes: bytes,
) -> Tuple[bytes, Optional[DetectionResult]]:
    """
    Detect a face in *raw_bytes*, draw the ROI, and return annotated JPEG.

    Returns
    -------
    annotated_jpeg : bytes
        The frame with (or without) a bounding box drawn on it.
    detection : DetectionResult | None
        Pixel-space bounding box + metadata, or None when no face found.
    """
    img = _decode_frame(raw_bytes)
    w, h = img.size

    # MediaPipe expects a numpy RGB array
    rgb_array = np.array(img, dtype=np.uint8)
    results = _detector.process(rgb_array)

    detection: Optional[DetectionResult] = None

    if results.detections:
        # Task guarantees at most one face; take the highest-confidence hit
        best = max(results.detections, key=lambda d: d.score[0])
        bbox = best.location_data.relative_bounding_box
        confidence = float(best.score[0])

        # Convert normalised coords → pixel coords (clamp to frame edges)
        px = max(0, int(bbox.xmin * w))
        py = max(0, int(bbox.ymin * h))
        pw = min(int(bbox.width * w), w - px)
        ph = min(int(bbox.height * h), h - py)

        detection = DetectionResult(
            x=px, y=py,
            width=pw, height=ph,
            confidence=confidence,
            frame_width=w,
            frame_height=h,
        )
        img = _draw_roi(img, detection)

    return _encode_frame(img), detection
