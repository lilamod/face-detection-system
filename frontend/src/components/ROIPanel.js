import React, { useEffect, useState, useRef } from 'react';
import './ROIPanel.css';

const API_BASE = process.env.REACT_APP_API_URL || '';

export default function ROIPanel({ roi, sessionId }) {
  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(false);
  const pollRef = useRef(null);

  useEffect(() => {
    const fetchHistory = async () => {
      try {
        const r = await fetch(`${API_BASE}/api/v1/roi/${sessionId}?limit=20`);
        if (r.ok) {
          const data = await r.json();
          setHistory(data.records.reverse());
        }
      } catch (e) { /* silent */ }
    };

    pollRef.current = setInterval(fetchHistory, 3000);
    return () => clearInterval(pollRef.current);
  }, [sessionId]);

  const r = roi?.roi;

  return (
    <div className="roi-panel">
      <div className="panel-header">
        <span className="section-title">LATEST ROI</span>
      </div>

      {r ? (
        <div className="roi-current">
          <div className="roi-visual">
            <svg viewBox="0 0 100 75" className="roi-svg">
              <rect x="5" y="5" width="90" height="65" fill="none" stroke="#2a2a3a" strokeWidth="1" rx="2" />
              <rect
                x={5 + (r.x / (roi.frame_size?.width || 640)) * 90}
                y={5 + (r.y / (roi.frame_size?.height || 480)) * 65}
                width={(r.width / (roi.frame_size?.width || 640)) * 90}
                height={(r.height / (roi.frame_size?.height || 480)) * 65}
                fill="rgba(0,230,118,0.1)"
                stroke="#00e676"
                strokeWidth="1.5"
              />
              <text x="50" y="72" textAnchor="middle" fontSize="5" fill="#8080a0">FRAME</text>
            </svg>
          </div>

          <div className="roi-fields">
            {[
              ['X', r.x, 'px'],
              ['Y', r.y, 'px'],
              ['W', r.width, 'px'],
              ['H', r.height, 'px'],
              ['CONF', `${(roi.confidence * 100).toFixed(0)}`, '%'],
              ['FRAME', roi.frame_number, ''],
            ].map(([label, val, unit]) => (
              <div key={label} className="roi-field">
                <span className="roi-field-label">{label}</span>
                <span className="roi-field-value">{val}<span className="roi-unit">{unit}</span></span>
              </div>
            ))}
          </div>
        </div>
      ) : (
        <div className="roi-empty">
          <span className="roi-empty-icon">◻</span>
          <p>No face detected</p>
        </div>
      )}

      <div className="panel-header" style={{ marginTop: 8 }}>
        <span className="section-title">HISTORY ({history.length})</span>
      </div>

      <div className="roi-history">
        {history.length === 0 ? (
          <p className="history-empty">No records yet</p>
        ) : (
          history.map((rec) => (
            <div key={rec.id} className="history-row">
              <span className="history-frame">#{rec.frame_number}</span>
              <span className="history-box">
                {rec.roi.x},{rec.roi.y} {rec.roi.width}×{rec.roi.height}
              </span>
              <span className="history-conf">{(rec.confidence * 100).toFixed(0)}%</span>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
