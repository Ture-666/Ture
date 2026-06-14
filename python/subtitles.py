"""
自动字幕生成模块 - 基于 Faster-Whisper 语音识别
"""

import tempfile
from pathlib import Path

TEMP_DIR = Path(tempfile.gettempdir()) / "ai_video_editor"
TEMP_DIR.mkdir(exist_ok=True)

_whisper_model = None


def _get_model(model_size="small"):
    global _whisper_model
    if _whisper_model is None:
        from faster_whisper import WhisperModel
        _whisper_model = WhisperModel(model_size, device="cpu", compute_type="int8")
    return _whisper_model


def format_timestamp(seconds):
    """将秒数转换为 SRT 时间格式 HH:MM:SS,mmm"""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    millis = int((seconds % 1) * 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def generate_subtitles(video_path, language="zh", model_size="small"):
    """
    使用 Whisper 识别视频语音并生成 SRT 字幕

    返回：(srt文件路径, srt文本内容)
    """
    audio_path = TEMP_DIR / f"audio_{Path(video_path).stem}.wav"
    _extract_audio(video_path, audio_path)

    try:
        model = _get_model(model_size)
        segments, info = model.transcribe(str(audio_path), language=language, beam_size=5)
    except ImportError:
        audio_path.unlink(missing_ok=True)
        return _fallback_empty()
    except Exception as e:
        print(f"Whisper 识别失败: {e}")
        audio_path.unlink(missing_ok=True)
        return _fallback_empty()

    srt_lines = []
    idx = 1
    for segment in segments:
        start = format_timestamp(segment.start)
        end = format_timestamp(segment.end)
        text = segment.text.strip()
        if text:
            srt_lines.append(f"{idx}")
            srt_lines.append(f"{start} --> {end}")
            srt_lines.append(text)
            srt_lines.append("")
            idx += 1

    srt_text = "\n".join(srt_lines)
    srt_path = TEMP_DIR / f"srt_{Path(video_path).stem}.srt"
    srt_path.write_text(srt_text, encoding="utf-8")

    audio_path.unlink(missing_ok=True)

    return str(srt_path), srt_text


def _extract_audio(video_path, audio_path):
    """从视频中提取音频"""
    import subprocess
    cmd = [
        "ffmpeg", "-y",
        "-i", str(video_path),
        "-vn", "-acodec", "pcm_s16le",
        "-ar", "16000", "-ac", "1",
        str(audio_path)
    ]
    subprocess.run(cmd, capture_output=True, check=True)


def _fallback_empty():
    """Whisper 不可用时的回退方案"""
    srt_path = TEMP_DIR / "fallback_empty.srt"
    srt_path.write_text("", encoding="utf-8")
    return str(srt_path), ""
