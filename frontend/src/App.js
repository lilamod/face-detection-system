import React, { useState, useCallback } from 'react';
import VideoCapture from './components/VideoCapture';
import ROIPanel from './components/ROIPanel';
import StatusBar from './components/StatusBar';
import './App.css';

const generateSessionId = () =>
  `sess-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;

export default function App() {
  const [sessionId] = useState(generateSessionId);
  const [streaming, setStreaming] = useState(false);
  const [stats, setStats] = useState({ fps: 0, framesProcessed: 0, facesDetected: 0 });
  const [latestRoi, setLatestRoi] = useState(null);
  const [connectionState, setConnectionState] = useState('idle');

  const handleStats = useCallback((s) => setStats(s), []);
  const handleRoi = useCallback((roi) => setLatestRoi(roi), []);
  const handleConnectionChange = useCallback((s) => setConnectionState(s), []);

  return (
    <div className="app">
      <header className="app-header">
        <div className="logo">
          <span className="logo-icon">◈</span>
          <span className="logo-text">FACETRACK</span>
        </div>
        <div className="header-meta">
          <span className="session-label">SESSION</span>
          <span className="session-id">{sessionId.slice(-12)}</span>
        </div>
      </header>
      <main className="app-main">
        <div className="video-column">
          <VideoCapture
            sessionId={sessionId}
            streaming={streaming}
            onSetStreaming={setStreaming}
            onStats={handleStats}
            onRoi={handleRoi}
            onConnectionChange={handleConnectionChange}
          />
        </div>
        <div className="data-column">
          <StatusBar stats={stats} connectionState={connectionState} streaming={streaming} />
          <ROIPanel roi={latestRoi} sessionId={sessionId} />
        </div>
      </main>
    </div>
  );
}
