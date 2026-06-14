import React, { forwardRef } from 'react';
import './VideoPreview.css';

const VideoPreview = forwardRef(({ videoSrc, onReset }, ref) => {
  return (
    <div className="video-preview">
      <video
        ref={ref}
        src={videoSrc}
        controls
        className="video-player"
        autoPlay={false}
      />
      <button className="reset-btn" onClick={onReset} title="更换视频">
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
          <line x1="18" y1="6" x2="6" y2="18"/>
          <line x1="6" y1="6" x2="18" y2="18"/>
        </svg>
      </button>
    </div>
  );
});

VideoPreview.displayName = 'VideoPreview';
export default VideoPreview;
