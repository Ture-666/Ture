import React, { useState, useCallback, useRef, useEffect } from 'react';
import VideoDropZone from './components/VideoDropZone';
import VideoPreview from './components/VideoPreview';
import EditInstruction from './components/EditInstruction';
import ProcessingPanel from './components/ProcessingPanel';
import './App.css';

const API_BASE = 'http://localhost:8765';
const API_BASE_LOCAL = 'http://127.0.0.1:8765';

export default function App() {
  const [videoPath, setVideoPath] = useState(null);
  const [videoFile, setVideoFile] = useState(null);
  const [videoSrc, setVideoSrc] = useState(null);
  const [isElectronPath, setIsElectronPath] = useState(false);
  const [instruction, setInstruction] = useState('');
  const [isProcessing, setIsProcessing] = useState(false);
  const [progress, setProgress] = useState({ stage: '', percent: 0, detail: '' });
  const [outputVideo, setOutputVideo] = useState(null);
  const [subtitles, setSubtitles] = useState('');
  const videoRef = useRef(null);
  const prevVideoSrc = useRef(null);

  const handleVideoSelected = useCallback((path, file, isElectron) => {
    if (prevVideoSrc.current) {
      URL.revokeObjectURL(prevVideoSrc.current);
      prevVideoSrc.current = null;
    }
    setVideoPath(path);
    setVideoFile(file);
    setIsElectronPath(!!isElectron);
    let src;
    if (isElectron) {
      src = `file://${path}`;
    } else if (file) {
      src = URL.createObjectURL(file);
      prevVideoSrc.current = src;
    } else {
      src = path;
    }
    setVideoSrc(src);
    setOutputVideo(null);
    setSubtitles('');
  }, []);

  useEffect(() => {
    return () => {
      if (prevVideoSrc.current) {
        URL.revokeObjectURL(prevVideoSrc.current);
      }
    };
  }, []);

  const handleInstructionChange = useCallback((text) => {
    setInstruction(text);
  }, []);

  const handleProcess = useCallback(async () => {
    if (!videoPath && !videoFile) return;

    setIsProcessing(true);
    setOutputVideo(null);
    setSubtitles('');

    try {
      setProgress({ stage: 'uploading', percent: 5, detail: '正在处理视频...' });

      let data;

      if (isElectronPath && window.electronAPI) {
        data = await window.electronAPI.processLocalVideo(videoPath, instruction);
      } else if (videoFile) {
        const formData = new FormData();
        formData.append('video', videoFile);
        formData.append('instruction', instruction);
        const result = await fetch(`${API_BASE}/api/edit`, { method: 'POST', body: formData });
        data = await result.json();
      } else {
        setProgress({ stage: 'error', percent: 0, detail: '未选择视频文件' });
        setIsProcessing(false);
        return;
      }

      if (data.success) {
        setOutputVideo(`${API_BASE}${data.output_path}`);
        if (data.subtitles) {
          setSubtitles(data.subtitles);
        }
        setProgress({ stage: 'done', percent: 100, detail: '剪辑完成！' });
      } else {
        setProgress({ stage: 'error', percent: 0, detail: data.error || '处理失败' });
      }
    } catch (err) {
      setProgress({ stage: 'error', percent: 0, detail: `连接后端失败: ${err.message}` });
    } finally {
      setIsProcessing(false);
    }
  }, [videoPath, videoFile, isElectronPath, instruction]);

  const handleSubtitleOnly = useCallback(async () => {
    if (!videoPath && !videoFile) return;

    setIsProcessing(true);
    setOutputVideo(null);
    setSubtitles('');

    try {
      setProgress({ stage: 'subtitles', percent: 10, detail: '正在识别语音生成字幕...' });

      let data;

      if (isElectronPath && window.electronAPI) {
        data = await window.electronAPI.processLocalSubtitles(videoPath);
      } else if (videoFile) {
        const formData = new FormData();
        formData.append('video', videoFile);
        const result = await fetch(`${API_BASE}/api/subtitles`, { method: 'POST', body: formData });
        data = await result.json();
      } else {
        setProgress({ stage: 'error', percent: 0, detail: '未选择视频文件' });
        setIsProcessing(false);
        return;
      }

      if (data.success) {
        setOutputVideo(`${API_BASE}${data.output_path}`);
        setSubtitles(data.subtitles_text || '');
        setProgress({ stage: 'done', percent: 100, detail: '字幕生成完成！' });
      } else {
        setProgress({ stage: 'error', percent: 0, detail: data.error || '处理失败' });
      }
    } catch (err) {
      setProgress({ stage: 'error', percent: 0, detail: `连接后端失败: ${err.message}` });
    } finally {
      setIsProcessing(false);
    }
  }, [videoPath, videoFile, isElectronPath]);

  return (
    <div className="app">
      <header className="app-header">
        <div className="logo">
          <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="var(--accent)" strokeWidth="2">
            <polygon points="23 7 16 12 23 17 23 7"/>
            <rect x="1" y="5" width="15" height="14" rx="2" ry="2"/>
          </svg>
          <span>AI 视频剪辑</span>
        </div>
        <div className="header-hint">自然语言描述剪辑需求，AI 自动完成</div>
      </header>

      <main className="app-main">
        <div className="left-panel">
          {!videoSrc ? (
            <VideoDropZone onVideoSelected={handleVideoSelected} />
          ) : (
            <VideoPreview
              videoSrc={videoSrc}
              onReset={() => { setVideoPath(null); setVideoFile(null); setVideoSrc(null); setIsElectronPath(false); setOutputVideo(null); }}
              ref={videoRef}
            />
          )}
        </div>

        <div className="right-panel">
          <EditInstruction
            instruction={instruction}
            onChange={handleInstructionChange}
            disabled={!videoSrc || isProcessing}
          />

          <div className="action-buttons">
            <button
              className="btn btn-primary"
              disabled={!videoSrc || isProcessing}
              onClick={handleProcess}
            >
              开始处理
            </button>
            <button
              className="btn btn-secondary"
              disabled={!videoSrc || isProcessing}
              onClick={handleSubtitleOnly}
            >
              仅生成字幕
            </button>
          </div>

          <ProcessingPanel
            isProcessing={isProcessing}
            progress={progress}
            outputVideo={outputVideo}
            subtitles={subtitles}
          />
        </div>
      </main>
    </div>
  );
}
