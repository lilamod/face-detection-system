import React from 'react';
import './StatusBar.css';

const STATE_CONFIG = {
  idle:         { label: 'IDLE',         color: '#8080a0' },
  connecting:   { label: 'CONNECTING',   color: '#ffcc00' },
  connected:    { label: 'CONNECTED',    color: '#00e676' },
  disconnected: { label: 'DISCONNECTED', color: '#ff8080' },
  error:        { label: 'ERROR',        color: '#ff4f4f' },
};

export default function StatusBar({ stats, connectionState, streaming }) {
  const cfg = STATE_CONFIG[connectionState] || STATE_CONFIG.idle;

  return (
    <div className="status-bar">
      <div className="status-section">
        <span className="section-title">CONNECTION</span>
        <div className="conn-state" style={{ color: cfg.color }}>
          <span className="conn-dot" style={{ background: cfg.color }} />
          {cfg.label}
        </div>
      </div>

      <div className="divider" />

      <div className="status-section">
        <span className="section-title">PERFORMANCE</span>
        <div className="metrics">
          <Metric label="FPS" value={stats.fps} unit="" highlight={stats.fps > 20} />
          <Metric label="FRAMES" value={stats.framesProcessed} unit="" />
          <Metric label="FACES" value={stats.facesDetected} unit="" highlight={stats.facesDetected > 0} />
        </div>
      </div>
    </div>
  );
}

function Metric({ label, value, unit, highlight }) {
  return (
    <div className={`metric ${highlight ? 'highlight' : ''}`}>
      <span className="metric-value">{value}{unit}</span>
      <span className="metric-label">{label}</span>
    </div>
  );
}
