"""
Face detection service.

Uses MTCNN from facenet-pytorch – NO OpenCV dependency.
Drawing is done with Pillow's ImageDraw.

The service is a singleton loaded once at startup to avoid repeated model
initialisation costs.
"""
from __future__ import annotations

import json
import logging
import threading
from dataclasses import dataclass
from io import BytesIO

import numpy as np
from PIL import Image, ImageDraw

logger = logging.getLogger(__name__)

# Lazy import of torch/facenet so unit tests that mock this module stay fast
_mtcnn = None
_lock = threading.Lock()


def _get_detector():
    """Return the shared MTCNN detector, initialising it on first call."""
    global _mtcnn
    if _mtcnn is None:
        with _lock:
            if _mtcnn is None:
                try:
                    from facenet_pytorch import MTCNN  # noqa: PLC0415
                    import torch  # noqa: PLC0415

                    device = "cuda" if torch.cuda.is_available() else "cpu"
                    logger.info("Initialising MTCNN on device=%s", device)
                    _mtcnn = MTCNN(
                        keep_all=False,       # only the most prominent face
                        min_face_size=20,
                        thresholds=[0.6, 0.7, 0.7],
                        device=device,
                        post_process=False,
                    )
                except Exception as exc:
                    logger.error("Failed to load MTCNN: %s", exc)
                    raise
    return _mtcnn


@dataclass(slots=True)
class DetectionResult:
    """Structured result returned by the detector."""
    face_found: bool
    bbox_x: int = 0
    bbox_y: int = 0
    bbox_w: int = 0
    bbox_h: int = 0
    confidence: float = 0.0
    landmarks_json: str | None = None


# ── ROI drawing (Pillow, no OpenCV) ──────────────────────────────────────────

_BOX_COLOUR = "#00FF41"   # matrix green
_BOX_WIDTH = 3
_LABEL_FONT_SIZE = 14
_CORNER_LEN = 20          # length of each corner tick


def _draw_roi(image: Image.Image, result: DetectionResult) -> Image.Image:
    """
    Draw an axis-aligned bounding box (ROI) on *image* using Pillow only.

    Draws:
    - full rectangle outline
    - corner accent ticks for a "HUD" look
    - confidence label in the top-left corner of the box
    """
    draw = ImageDraw.Draw(image)

    x, y, w, h = result.bbox_x, result.bbox_y, result.bbox_w, result.bbox_h
    x2, y2 = x + w, y + h

    # --- full bounding box ---
    draw.rectangle([(x, y), (x2, y2)], outline=_BOX_COLOUR, width=_BOX_WIDTH)

    # --- corner accents ---
    cl = _CORNER_LEN
    corners = [
        # top-left
        [(x, y + cl), (x, y), (x + cl, y)],
        # top-right
        [(x2 - cl, y), (x2, y), (x2, y + cl)],
        # bottom-left
        [(x, y2 - cl), (x, y2), (x + cl, y2)],
        # bottom-right
        [(x2 - cl, y2), (x2, y2), (x2, y2 - cl)],
    ]
    for pts in corners:
        draw.line(pts, fill="#FFFFFF", width=_BOX_WIDTH + 1)

    # --- confidence label ---
    label = f"{result.confidence * 100:.1f}%"
    tx, ty = x + 4, max(0, y - _LABEL_FONT_SIZE - 4)
    # dark background pill for legibility
    tw = len(label) * 8 + 8
    draw.rectangle([(tx - 2, ty - 2), (tx + tw, ty + _LABEL_FONT_SIZE + 2)],
                   fill="#000000AA")
    draw.text((tx, ty), label, fill=_BOX_COLOUR)

    return image


# ── Public API ────────────────────────────────────────────────────────────────

def detect_and_annotate(
    raw_bytes: bytes,
    confidence_threshold: float = 0.90,
    max_dimension: int = 1280,
    jpeg_quality: int = 80,
) -> tuple[bytes, DetectionResult]:
    """
    Accept raw image bytes (JPEG/PNG/WebP).
    Returns (annotated_jpeg_bytes, DetectionResult).

    No OpenCV is used anywhere in this function.
    """
    image: Image.Image = Image.open(BytesIO(raw_bytes)).convert("RGB")

    # --- optional downscale for performance ---
    orig_w, orig_h = image.size
    if max(orig_w, orig_h) > max_dimension:
        scale = max_dimension / max(orig_w, orig_h)
        image = image.resize(
            (int(orig_w * scale), int(orig_h * scale)), Image.LANCZOS
        )

    detector = _get_detector()

    try:
        boxes, probs, landmarks = detector.detect(image, landmarks=True)
    except Exception as exc:
        logger.warning("MTCNN detection error: %s", exc)
        boxes, probs, landmarks = None, None, None

    result = DetectionResult(face_found=False)

    if boxes is not None and len(boxes) > 0 and probs[0] >= confidence_threshold:
        box = boxes[0]          # [x1, y1, x2, y2] float32
        conf = float(probs[0])

        x1 = max(0, int(box[0]))
        y1 = max(0, int(box[1]))
        x2 = min(image.width,  int(box[2]))
        y2 = min(image.height, int(box[3]))

        lm_json: str | None = None
        if landmarks is not None and len(landmarks) > 0:
            pts = landmarks[0].tolist()   # [[x,y], ...] × 5
            lm_json = json.dumps(pts)

        result = DetectionResult(
            face_found=True,
            bbox_x=x1,
            bbox_y=y1,
            bbox_w=x2 - x1,
            bbox_h=y2 - y1,
            confidence=conf,
            landmarks_json=lm_json,
        )
        image = _draw_roi(image, result)

    # Encode output as JPEG (no OpenCV)
    buf = BytesIO()
    image.save(buf, format="JPEG", quality=jpeg_quality, optimize=True)
    return buf.getvalue(), result
