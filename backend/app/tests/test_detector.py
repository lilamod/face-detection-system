"""
Unit tests for app.services.detector

Mocks MTCNN so tests run without GPU/model weights.
"""
from __future__ import annotations

import json
from io import BytesIO
from unittest.mock import MagicMock, patch

import numpy as np
import pytest
from PIL import Image

from app.services.detector import DetectionResult, _draw_roi, detect_and_annotate


# ── Helpers ──────────────────────────────────────────────────────────────────

def _make_jpeg(width: int = 320, height: int = 240) -> bytes:
    img = Image.new("RGB", (width, height), color=(120, 80, 60))
    buf = BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


def _mock_mtcnn(boxes=None, probs=None, landmarks=None):
    """Return a mock MTCNN detector."""
    mock = MagicMock()
    mock.detect.return_value = (boxes, probs, landmarks)
    return mock


# ── Tests: no face ────────────────────────────────────────────────────────────

@patch("app.services.detector._get_detector")
def test_no_face_returns_false(mock_get):
    mock_get.return_value = _mock_mtcnn(boxes=None, probs=None, landmarks=None)
    _, result = detect_and_annotate(_make_jpeg())
    assert result.face_found is False
    assert result.confidence == 0.0


@patch("app.services.detector._get_detector")
def test_low_confidence_below_threshold(mock_get):
    boxes = np.array([[10.0, 20.0, 80.0, 90.0]])
    probs = np.array([0.50])   # below default 0.90 threshold
    mock_get.return_value = _mock_mtcnn(boxes=boxes, probs=probs)
    _, result = detect_and_annotate(_make_jpeg(), confidence_threshold=0.90)
    assert result.face_found is False


# ── Tests: face found ─────────────────────────────────────────────────────────

@patch("app.services.detector._get_detector")
def test_face_found_populates_bbox(mock_get):
    boxes = np.array([[10.0, 20.0, 110.0, 120.0]])
    probs = np.array([0.98])
    lm = np.array([[[15, 25], [30, 25], [22, 35], [18, 45], [28, 45]]])
    mock_get.return_value = _mock_mtcnn(boxes=boxes, probs=probs, landmarks=lm)

    _, result = detect_and_annotate(_make_jpeg(320, 240), confidence_threshold=0.90)

    assert result.face_found is True
    assert result.bbox_x == 10
    assert result.bbox_y == 20
    assert result.bbox_w == 100   # 110 - 10
    assert result.bbox_h == 100   # 120 - 20
    assert result.confidence == pytest.approx(0.98)


@patch("app.services.detector._get_detector")
def test_landmarks_serialised_to_json(mock_get):
    boxes = np.array([[5.0, 5.0, 50.0, 50.0]])
    probs = np.array([0.95])
    lm = np.array([[[10, 10], [20, 10], [15, 20], [12, 28], [18, 28]]])
    mock_get.return_value = _mock_mtcnn(boxes=boxes, probs=probs, landmarks=lm)

    _, result = detect_and_annotate(_make_jpeg(), confidence_threshold=0.90)

    assert result.landmarks_json is not None
    parsed = json.loads(result.landmarks_json)
    assert len(parsed) == 5


@patch("app.services.detector._get_detector")
def test_annotated_output_is_valid_jpeg(mock_get):
    boxes = np.array([[10.0, 10.0, 60.0, 60.0]])
    probs = np.array([0.97])
    mock_get.return_value = _mock_mtcnn(boxes=boxes, probs=probs, landmarks=None)

    annotated, _ = detect_and_annotate(_make_jpeg(), confidence_threshold=0.90)

    # Must be parseable as an image
    img = Image.open(BytesIO(annotated))
    assert img.format == "JPEG"


# ── Tests: image scaling ──────────────────────────────────────────────────────

@patch("app.services.detector._get_detector")
def test_large_image_downscaled(mock_get):
    """Images wider than max_dimension should be resized before detection."""
    mock_get.return_value = _mock_mtcnn()
    big_jpeg = _make_jpeg(width=2000, height=1500)
    # Should not raise; dimensions handled internally
    annotated, result = detect_and_annotate(big_jpeg, max_dimension=640)
    img = Image.open(BytesIO(annotated))
    assert max(img.size) <= 640


# ── Tests: draw_roi (Pillow only) ─────────────────────────────────────────────

def test_draw_roi_no_opencv():
    """Verify _draw_roi uses only Pillow – no opencv import allowed."""
    import sys
    import app.services.detector as det_module

    # Remove cv2 from sys.modules temporarily so we can detect if the
    # detector module (or its transitive imports) pulls it in.
    cv2_was_present = "cv2" in sys.modules
    if cv2_was_present:
        # Save and remove; restore after the check
        _saved_cv2 = sys.modules.pop("cv2")

    try:
        # Re-import the module to see if it pulls cv2
        import importlib
        importlib.reload(det_module)
        cv2_imported_by_detector = "cv2" in sys.modules
    finally:
        if cv2_was_present:
            sys.modules["cv2"] = _saved_cv2

    assert not cv2_imported_by_detector, "cv2 must NOT be imported by the detector module"

    img = Image.new("RGB", (320, 240), color=(50, 50, 50))
    result = DetectionResult(
        face_found=True, bbox_x=50, bbox_y=40, bbox_w=100, bbox_h=120, confidence=0.96
    )
    annotated = _draw_roi(img, result)
    assert isinstance(annotated, Image.Image)


# ── Tests: detection error resilience ────────────────────────────────────────

@patch("app.services.detector._get_detector")
def test_detector_exception_returns_no_face(mock_get):
    """If MTCNN raises, the service should not propagate the exception."""
    mock = MagicMock()
    mock.detect.side_effect = RuntimeError("GPU out of memory")
    mock_get.return_value = mock

    annotated, result = detect_and_annotate(_make_jpeg())
    assert result.face_found is False
    # Output must still be valid JPEG
    Image.open(BytesIO(annotated))
