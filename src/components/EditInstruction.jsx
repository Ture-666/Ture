import React, { useState } from 'react';
import './EditInstruction.css';

const PRESETS = [
  { label: '剪掉静音', text: '删除视频中所有没有说话或声音的空白片段，只保留有内容的部分，让视频节奏紧凑' },
  { label: '精彩集锦', text: '保留视频中最精彩、最有趣的片段，剪成一段1分钟以内的快节奏高光集锦，加上酷炫转场效果' },
  { label: 'Vlog 氛围感', text: '调成电影感色调，加柔光滤镜，放慢部分画面做慢动作，配上轻快BGM节奏卡点' },
  { label: '加字幕导出', text: '自动识别语音生成中文字幕，确保字幕时间和说话同步' },
];

export default function EditInstruction({ instruction, onChange, disabled }) {
  const [showPresets, setShowPresets] = useState(false);

  return (
    <div className={`edit-instruction ${disabled ? 'disabled' : ''}`}>
      <div className="section-header">
        <h3>剪辑指令</h3>
        <button
          className="preset-toggle"
          onClick={() => setShowPresets(!showPresets)}
          disabled={disabled}
        >
          {showPresets ? '收起' : '指令模板'}
        </button>
      </div>

      {showPresets && (
        <div className="presets">
          {PRESETS.map((p, i) => (
            <button
              key={i}
              className="preset-item"
              onClick={() => {
                onChange(p.text);
                setShowPresets(false);
              }}
              disabled={disabled}
            >
              {p.label}
            </button>
          ))}
        </div>
      )}

      <textarea
        className="instruction-input"
        placeholder={'用自然语言描述你的剪辑需求，例如：\n"把开头5秒的空白去掉，中间那段失败的重复动作删掉，最后调成暖色调，加上字幕"'}
        value={instruction}
        onChange={(e) => onChange(e.target.value)}
        disabled={disabled}
        rows={5}
      />
    </div>
  );
}
