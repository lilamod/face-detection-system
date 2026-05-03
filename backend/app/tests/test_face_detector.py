"""Unit tests for the face-detection / image-processing service."""

import io
import pytest
from PIL import Image

from app.services.face_detector import process_frame, _decode_frame, _encode_frame


def _make_jpeg(w=320, h=240) -> bytes:
    img = Image.new("RGB", (w, h), (80, 120, 200))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


def test_decode_frame_returns_rgb_image():
    jpeg = _make_jpeg()
    img = _decode_frame(jpeg)
    assert img.mode == "RGB"
    assert img.size == (320, 240)


def test_encode_frame_produces_valid_jpeg():
    img = Image.new("RGB", (100, 100))
    data = _encode_frame(img)
    # JPEG magic bytes
    assert data[:2] == b"\xff\xd8"


def test_process_frame_returns_bytes_and_optional_detection():
    """Synthetic frame has no face; detection should be None."""
    jpeg = _make_jpeg()
    annotated, detection = process_frame(jpeg)
    assert isinstance(annotated, bytes)
    assert len(annotated) > 0
    # No face in a solid-colour rectangle
    assert detection is None


def test_process_frame_large_input_is_downscaled():
    """Frames larger than MAX_FRAME_DIMENSION should be resized."""
    jpeg = _make_jpeg(w=2000, h=2000)
    annotated, _ = process_frame(jpeg)
    result_img = _decode_frame(annotated)
    assert max(result_img.size) <= 1280
