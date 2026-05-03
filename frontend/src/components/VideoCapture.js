import React, { useRef, useEffect, useCallback, useState } from 'react';
import './VideoCapture.css';

const API_BASE = process.env.REACT_APP_API_URL || '';
const WS_BASE = API_BASE.replace(/^http/, 'ws');

export default function VideoCapture({
  sessionId, streaming, onSetStreaming, onStats, onRoi, onConnectionChange,
}) {
  const videoRef = useRef(null);
  const canvasRef = useRef(null);
  const wsRef = useRef(null);
  const animRef = useRef(null);
  const statsRef = useRef({ fps: 0, framesProcessed: 0, facesDetected: 0 });
  const lastTimeRef = useRef(performance.now());
  const frameCountRef = useRef(0);
  const [error, setError] = useState(null);
  const [mode, setMode] = useState('ws'); // 'ws' or 'http'

  const startStream = useCallback(async () => {
    setError(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { width: { ideal: 640 }, height: { ideal: 480 }, facingMode: 'user' },
      });
      videoRef.current.srcObject = stream;
      await videoRef.current.play();
      onSetStreaming(true);
      onConnectionChange('connecting');
      connectWS();
    } catch (err) {
      setError(`Camera error: ${err.message}`);
    }
  }, [sessionId, mode]);

  const stopStream = useCallback(() => {
    cancelAnimationFrame(animRef.current);
    if (wsRef.current) { wsRef.current.close(); wsRef.current = null; }
    const stream = videoRef.current?.srcObject;
    stream?.getTracks().forEach(t => t.stop());
    if (videoRef.current) videoRef.current.srcObject = null;
    onSetStreaming(false);
    onConnectionChange('idle');
  }, []);

  const connectWS = useCallback(() => {
    const url = `${WS_BASE}/api/v1/ws/${sessionId}`;
    const ws = new WebSocket(url);
    ws.binaryType = 'arraybuffer';
    wsRef.current = ws;

    ws.onopen = () => { onConnectionChange('connected'); startCapture(); };
    ws.onclose = () => { onConnectionChange('disconnected'); };
    ws.onerror = () => { onConnectionChange('error'); setError('WebSocket connection failed'); };

    ws.onmessage = (evt) => {
      const blob = new Blob([evt.data], { type: 'image/jpeg' });
      const url = URL.createObjectURL(blob);
      const img = new Image();
      img.onload = () => {
        const canvas = canvasRef.current;
        if (!canvas) return;
        canvas.width = img.naturalWidth;
        canvas.height = img.naturalHeight;
        canvas.getContext('2d').drawImage(img, 0, 0);
        URL.revokeObjectURL(url);
      };
      img.src = url;
      updateFps();
    };
  }, [sessionId]);

  const startCapture = useCallback(() => {
    const canvas = document.createElement('canvas');
    const sendFrame = () => {
      const video = videoRef.current;
      const ws = wsRef.current;
      if (!video || !ws || ws.readyState !== WebSocket.OPEN) return;

      canvas.width = video.videoWidth;
      canvas.height = video.videoHeight;
      canvas.getContext('2d').drawImage(video, 0, 0);

      canvas.toBlob((blob) => {
        if (blob && ws.readyState === WebSocket.OPEN) {
          blob.arrayBuffer().then(buf => ws.send(buf));
          statsRef.current.framesProcessed++;
          frameCountRef.current++;
        }
      }, 'image/jpeg', 0.8);

      animRef.current = requestAnimationFrame(sendFrame);
    };
    animRef.current = requestAnimationFrame(sendFrame);
  }, []);

  const updateFps = useCallback(() => {
    const now = performance.now();
    const elapsed = now - lastTimeRef.current;
    if (elapsed >= 1000) {
      const fps = Math.round((frameCountRef.current * 1000) / elapsed);
      statsRef.current.fps = fps;
      onStats({ ...statsRef.current });
      frameCountRef.current = 0;
      lastTimeRef.current = now;
    }
  }, [onStats]);

  useEffect(() => () => stopStream(), []);

  return (
    <div className="video-capture">
      <div className="video-wrapper">
        <video ref={videoRef} className="source-video" muted playsInline />
        <canvas ref={canvasRef} className="annotated-canvas" />
        {!streaming && (
          <div className="video-placeholder">
            <div className="placeholder-icon">⬡</div>
            <p>Camera feed inactive</p>
          </div>
        )}
        {streaming && (
          <div className="stream-badge">
            <span className="stream-dot" />
            LIVE
          </div>
        )}
      </div>

      {error && <div className="error-banner">{error}</div>}

      <div className="controls">
        {!streaming ? (
          <button className="btn btn-start" onClick={startStream}>
            ▶ Start Detection
          </button>
        ) : (
          <button className="btn btn-stop" onClick={stopStream}>
            ■ Stop
          </button>
        )}
        <div className="mode-toggle">
          <span className="mode-label">Transport</span>
          <button
            className={`mode-btn ${mode === 'ws' ? 'active' : ''}`}
            onClick={() => setMode('ws')}
          >WS</button>
          <button
            className={`mode-btn ${mode === 'http' ? 'active' : ''}`}
            onClick={() => setMode('http')}
          >HTTP</button>
        </div>
      </div>
    </div>
  );
}
