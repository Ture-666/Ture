import React, { useCallback, useState } from 'react';
import './VideoDropZone.css';

export default function VideoDropZone({ onVideoSelected }) {
  const [isDragOver, setIsDragOver] = useState(false);

  const handleDrop = useCallback((e) => {
    e.preventDefault();
    setIsDragOver(false);
    const file = e.dataTransfer.files[0];
    if (file && file.type.startsWith('video/')) {
      onVideoSelected(null, file, false);
    }
  }, [onVideoSelected]);

  const handleDragOver = useCallback((e) => {
    e.preventDefault();
    setIsDragOver(true);
  }, []);

  const handleDragLeave = useCallback(() => {
    setIsDragOver(false);
  }, []);

  const handleClick = useCallback(async () => {
    if (window.electronAPI) {
      const path = await window.electronAPI.selectVideo();
      if (path) {
        onVideoSelected(path, null, true);
      }
    } else {
      document.getElementById('hidden-input').click();
    }
  }, [onVideoSelected]);

  const handleFileChange = useCallback((e) => {
    const file = e.target.files[0];
    if (file) {
      onVideoSelected(null, file, false);
    }
  }, [onVideoSelected]);

  return (
    <div
      className={`drop-zone ${isDragOver ? 'drag-over' : ''}`}
      onDrop={handleDrop}
      onDragOver={handleDragOver}
      onDragLeave={handleDragLeave}
      onClick={handleClick}
    >
      <div className="drop-icon">
        <svg width="64" height="64" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
          <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>
          <polyline points="17 8 12 3 7 8"/>
          <line x1="12" y1="3" x2="12" y2="15"/>
        </svg>
      </div>
      <p className="drop-title">拖拽视频文件到此处</p>
      <p className="drop-hint">或点击选择视频文件 (MP4 / MOV / AVI)</p>
      <input
        id="hidden-input"
        type="file"
        accept="video/*"
        style={{ display: 'none' }}
        onChange={handleFileChange}
      />
    </div>
  );
}
