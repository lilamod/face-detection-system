
# FaceTrack — Real-time Face Detection Video Streaming System

A fully containerised, production-grade pipeline that:

1. **Receives** raw video frames via WebSocket or HTTP POST
2. **Detects** faces with MediaPipe (no OpenCV anywhere in the codebase)
3. **Draws** an axis-aligned minimal bounding box (ROI) with Pillow
4. **Persists** ROI metadata in PostgreSQL
5. **Streams** annotated frames back to a React frontend via MJPEG or WebSocket

---

## Architecture

```
┌────────────────── Docker network: facetrack-net ──────────────────┐
│                                                                     │
│  ┌──────────────────┐          ┌──────────────────────────────┐   │
│  │  Frontend (React) │  :80    │   Backend (FastAPI/Uvicorn)   │   │
│  │  Nginx reverse   │◄───────► │   :8000                      │   │
│  │  proxy           │          │                               │   │
│  └──────────────────┘          │  POST /api/v1/ingest/{id}    │   │
│         ▲                      │  GET  /api/v1/stream/{id}    │   │
│         │ browser              │  GET  /api/v1/roi/{id}       │   │
│         │                      │  WS   /api/v1/ws/{id}        │   │
│                                └──────────────┬───────────────┘   │
│                                               │ asyncpg            │
│                                ┌──────────────▼───────────────┐   │
│                                │   PostgreSQL 16               │   │
│                                │   table: roi_records          │   │
│                                └──────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────── ┘
```

### Frame Processing Pipeline

```
Browser camera → JPEG bytes → WS/POST /ingest
       │
       ▼
MediaPipe FaceDetection (model_selection=0, short-range, fast)
       │
       ├─ face found ──► convert normalised bbox → pixel coords
       │                  draw ROI with Pillow ImageDraw (no OpenCV)
       │                  INSERT roi_records row (asyncpg → Postgres)
       │
       └─ no face ──────► pass-through (still encoded as JPEG)
       │
       ▼
push annotated JPEG → in-memory ring buffer (deque maxlen=30)
       │
       ├─ WebSocket reply (annotated JPEG bytes)
       └─ MJPEG stream (multipart/x-mixed-replace)
```

---

## Quick Start (5 minutes)

### Prerequisites

- Docker ≥ 24 and Docker Compose v2
- A webcam (for live detection)

### 1 – Clone & configure

```bash
git clone <repo-url> facetrack
cd facetrack
cp .env.example .env          # edit SECRET_KEY for production
```

### 2 – Build & launch

```bash
docker compose up --build
```

That's it. Docker Compose will:

- Start PostgreSQL and wait for it to be healthy
- Build and start the FastAPI backend (waits for healthy DB)
- Build and start the React/Nginx frontend (waits for healthy backend)

### 3 – Open the app

Navigate to **http://localhost** in your browser.

Click **▶ Start Detection** to grant camera access and begin streaming.

---

## API Reference

### POST `/api/v1/ingest/{session_id}`

Upload a single raw frame for processing.

| Param            | Type  | Description                                   |
| ---------------- | ----- | --------------------------------------------- |
| `session_id`   | path  | Alphanumeric stream identifier (max 64 chars) |
| `frame_number` | query | Zero-based frame index                        |

**Body:** raw JPEG or PNG bytes
**Content-Type:** `image/jpeg` | `image/png` | `application/octet-stream`

**Response 202:**

```json
{
  "session_id": "sess-001",
  "roi": {
    "id": "uuid",
    "session_id": "sess-001",
    "frame_number": 42,
    "captured_at": "2024-01-01T12:00:00+00:00",
    "roi": { "x": 120, "y": 80, "width": 200, "height": 220 },
    "frame_size": { "width": 640, "height": 480 },
    "confidence": 0.96
  }
}
```

`roi` is `{}` when no face is detected.

---

### GET `/api/v1/stream/{session_id}`

**MJPEG stream** (`multipart/x-mixed-replace`) of annotated frames.

Consumable directly by `<img src="…">` or any MJPEG-capable client.

---

### GET `/api/v1/roi/{session_id}`

Paginated ROI records ordered by frame number.

| Query      | Default | Description           |
| ---------- | ------- | --------------------- |
| `limit`  | 100     | Max records (1–1000) |
| `offset` | 0       | Skip N records        |

### GET `/api/v1/roi/{session_id}/latest`

Most recent ROI for a session. Returns 404 if none found.

### WS `/api/v1/ws/{session_id}`

Bidirectional WebSocket. Send raw JPEG bytes → receive annotated JPEG bytes.

---

## Database Schema

```sql
CREATE TABLE roi_records (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id   VARCHAR(64) NOT NULL,
    frame_number INTEGER NOT NULL,
    captured_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    x            INTEGER NOT NULL,     -- left edge (pixels)
    y            INTEGER NOT NULL,     -- top edge (pixels)
    width        INTEGER NOT NULL,
    height       INTEGER NOT NULL,
    frame_width  INTEGER NOT NULL,
    frame_height INTEGER NOT NULL,
    confidence   FLOAT NOT NULL        -- [0.0, 1.0]
);

CREATE INDEX ix_roi_session_frame ON roi_records (session_id, frame_number);
```

---

## Running Tests

```bash
# In a local Python env (no Docker required)
cd backend
pip install -r requirements.txt
pytest -v

# Or inside the backend container
docker compose exec backend pytest -v
```

Tests use an in-memory SQLite database – no PostgreSQL dependency in CI.

---

## Design Decisions

| Decision                                 | Rationale                                                  |
| ---------------------------------------- | ---------------------------------------------------------- |
| **MediaPipe** for face detection   | Fast, accurate, runs on CPU; no OpenCV dependency          |
| **Pillow** for ROI drawing         | Lightweight; replaces the OpenCV drawing functions         |
| **WebSocket** as primary transport | Lower latency than repeated HTTP POSTs                     |
| **MJPEG** for outbound stream      | Zero client-side decoding logic; works in `<img>`        |
| **asyncpg + SQLAlchemy async**     | Non-blocking DB calls keep the event loop free             |
| **In-memory ring buffer**          | Decouples ingest rate from stream consumer rate            |
| **PostgreSQL**                     | Relational + JSONB capable; solid for time-series ROI data |
| **Single-worker Uvicorn**          | MediaPipe is not thread-safe; one process = no races       |

---

## Security Notes

- Non-root container user (`appuser`) in the backend image
- Multi-stage Docker build (no build tools in production image)
- Session IDs are validated against `^[a-zA-Z0-9_-]+$`
- Frame bodies are limited to 10 MB
- `SECRET_KEY` must be overridden from `.env.example` for production
- CORS origins are explicit (no wildcard in production config)

---

## AI Collaboration Statement

This codebase was designed and implemented with assistance from Claude (Anthropic).
Specific contributions:

- Architecture design and technology selection
- All Python backend code (FastAPI, SQLAlchemy, MediaPipe integration)
- React frontend components and CSS
- Docker/Compose configuration
- Test suite scaffolding

### Phase 1 — Configure

bash

```bash
cp .env.example .env
# Done — defaults work for local dev, no edits needed
```

### Phase 2 — Build & Start (one command)

bash

```bash
docker compose build        # 3–8 min first time (downloads Python, Node, MediaPipe)
docker compose up -d        # starts all 4 containers in correct order
docker compose logs -f      # watch startup — press Ctrl+C when you see "Application startup complete"
```

### Phase 3 — Verify

bash

```bash
docker compose ps# all 4 containers should show "running"
curl http://localhost/health               # returns {"status":"healthy",...}
curl http://localhost/api/v1/roi           # returns {"total":0,"items":[]}
```

### Phase 4 — Use It

```
Open browser → http://localhost
Allow camera permission
Click ▶ Start Stream
→ Live video appears with BLUE BOUNDING BOX around your face
→ ROI Records table fills with detections
→ Confidence chart updates in real-time
```

### Phase 5 — Test

bash

```bash
dockerexec facedet-backend pip install aiosqlite
dockerexec facedet-backend pytest tests/ -v    # all should PASS
```

### Phase 6 — Stop

bash

```bash
docker compose down       # stops containers, keeps DB data
docker compose down -v    # stops + deletes all data
```

---

**Every URL you need:**

| URL                             | Purpose                      |
| ------------------------------- | ---------------------------- |
| `http://localhost`            | React Dashboard              |
| `http://localhost/docs`       | Swagger API Explorer         |
| `http://localhost/health`     | Health JSON                  |
| `http://localhost/api/v1/roi` | ROI Records                  |
| `localhost:5432`              | PostgreSQL (pgAdmin/DBeaver) |

# Use of AI tool for face detection

https://mediapipe.readthedocs.io/en/latest/solutions/face_detection.html#mediapipe-face-detection
Main reason to use this is **Google MediaPipe FaceDetection** model to locate the face. Converts the bounding box into an axis-aligned minimal bounding rectangle.
