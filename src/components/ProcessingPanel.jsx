import React from 'react';
import './ProcessingPanel.css';

const STAGE_LABELS = {
  uploading: '上传视频',
  analyzing: '分析视频内容',
  editing: '执行剪辑操作',
  subtitles: '生成字幕',
  export: '导出视频',
  done: '完成',
  error: '出错'
};

export default function ProcessingPanel({ isProcessing, progress, outputVideo, subtitles }) {
  return (
    <div className="processing-panel">
      {isProcessing && (
        <div className="progress-section">
          <div className="progress-bar-track">
            <div
              className="progress-bar-fill"
              style={{ width: `${progress.percent}%` }}
            />
          </div>
          <div className="progress-info">
            <span className="progress-stage">{STAGE_LABELS[progress.stage] || progress.stage}</span>
            <span className="progress-percent">{progress.percent}%</span>
          </div>
          {progress.detail && (
            <p className="progress-detail">{progress.detail}</p>
          )}
        </div>
      )}

      {outputVideo && !isProcessing && (
        <div className="output-section">
          <h3>处理结果</h3>
          <video
            src={outputVideo}
            controls
            className="output-preview"
          />
          <a
            href={outputVideo}
            download
            className="download-btn"
          >
            下载视频
          </a>
        </div>
      )}

      {subtitles && !isProcessing && (
        <div className="subtitles-section">
          <h3>生成的字幕</h3>
          <pre className="subtitles-content">{subtitles}</pre>
        </div>
      )}
    </div>
  );
}
