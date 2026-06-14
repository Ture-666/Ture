"""
视频编辑引擎 - 基于 FFmpeg 和 MoviePy
支持：剪切、拼接、转场、滤镜、调色、字幕烧录
"""

import os
import shlex
import subprocess
import tempfile
import json
from pathlib import Path

TEMP_DIR = Path(tempfile.gettempdir()) / "ai_video_editor"
TEMP_DIR.mkdir(exist_ok=True)


def get_video_info(video_path):
    cmd = [
        "ffprobe", "-v", "quiet", "-print_format", "json",
        "-show_format", "-show_streams", str(video_path)
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"ffprobe failed: {result.stderr}")
    info = json.loads(result.stdout)
    duration = float(info.get("format", {}).get("duration", 0))
    video_stream = next((s for s in info.get("streams", []) if s["codec_type"] == "video"), {})
    width = video_stream.get("width", 1920)
    height = video_stream.get("height", 1080)
    return {"duration": duration, "width": width, "height": height}


def cut_segment(input_path, output_path, start, end):
    """剪切视频片段"""
    cmd = [
        "ffmpeg", "-y",
        "-ss", str(start),
        "-to", str(end),
        "-i", str(input_path),
        "-c", "copy",
        "-avoid_negative_ts", "make_zero",
        str(output_path)
    ]
    subprocess.run(cmd, capture_output=True, check=True)
    return output_path


def apply_color_filter(input_path, output_path, preset="warm"):
    """应用调色滤镜"""
    filters = {
        "warm": "colorbalance=rs=0.1:gs=-0.05:bs=-0.15,eq=brightness=0.02:saturation=1.2",
        "cool": "colorbalance=rs=-0.1:gs=0.0:bs=0.1,eq=brightness=-0.02:saturation=1.1",
        "cinematic": "eq=contrast=1.2:brightness=-0.05:saturation=1.3,unsharp=5:5:0.8,hue=s=0",
        "vivid": "eq=brightness=0.05:saturation=1.5:contrast=1.1",
        "vintage": "colorbalance=rs=0.15:gs=-0.05:bs=-0.1,eq=brightness=-0.03:saturation=0.8,curves=vintage",
        "bw": "hue=s=0",
    }

    filter_str = filters.get(preset, filters["warm"])
    cmd = [
        "ffmpeg", "-y",
        "-i", str(input_path),
        "-vf", filter_str,
        "-c:a", "copy",
        str(output_path)
    ]
    subprocess.run(cmd, capture_output=True, check=True)
    return output_path


def apply_speed(input_path, output_path, speed=1.0):
    """变速处理"""
    if speed == 1.0:
        return input_path

    speed_factor = 1.0 / speed
    cmd = [
        "ffmpeg", "-y",
        "-i", str(input_path),
        "-filter_complex", f"[0:v]setpts={speed_factor}*PTS[v];[0:a]atempo={speed}[a]",
        "-map", "[v]", "-map", "[a]",
        str(output_path)
    ]
    subprocess.run(cmd, capture_output=True, check=True)
    return output_path


def add_transition(clip1_path, clip2_path, output_path, transition_type="fade", duration=0.5):
    """在两个片段之间添加转场效果"""
    info1 = get_video_info(clip1_path)
    info2 = get_video_info(clip2_path)
    d1 = info1["duration"]
    d2 = info2["duration"]
    transition_duration = min(duration, d1 / 2, d2 / 2)

    if transition_type == "fade":
        filter_complex = (
            f"[0:v]trim=0:{d1},setpts=PTS-STARTPTS[v0];"
            f"[1:v]trim=0:{d2},setpts=PTS-STARTPTS+{d1}/TB[v1];"
            f"[v0][v1]concat=n=2:v=1:a=0,format=yuv420p[v];"
            f"[0:a]atrim=0:{d1},asetpts=PTS-STARTPTS[a0];"
            f"[1:a]atrim=0:{d2},asetpts=PTS-STARTPTS+{d1}/TB[a1];"
            f"[a0][a1]concat=n=2:v=0:a=1[a]"
        )

    elif transition_type == "dissolve":
        t_start = d1 - transition_duration
        t_end = d1
        filter_complex = (
            f"[0:v]trim=0:{t_start},setpts=PTS-STARTPTS[pre];"
            f"[0:v]trim={t_start}:{d1},setpts=PTS-STARTPTS[fadeout];"
            f"[1:v]trim=0:{transition_duration},setpts=PTS-STARTPTS[fadein];"
            f"[1:v]trim={transition_duration}:{d2},setpts=PTS-STARTPTS[clip2_rest];"
            f"[fadeout][fadein]overlay=0:0:enable='between(t,0,{transition_duration})'[trans];"
            f"[pre][trans]concat=n=2:v=1:a=0[joined];"
            f"[joined][clip2_rest]concat=n=2:v=1:a=0[v];"
            f"[0:a]atrim=0:{t_start},asetpts=PTS-STARTPTS[a0pre];"
            f"[1:a]atrim=0:{transition_duration},asetpts=PTS-STARTPTS[a0trans];"
            f"[a0pre][a0trans]concat=n=2:v=0:a=1[across];"
            f"[1:a]atrim={transition_duration}:{d2},asetpts=PTS-STARTPTS[a2rest];"
            f"[across][a2rest]concat=n=2:v=0:a=1[a]"
        )

    else:
        return concat_videos_ffmpeg([clip1_path, clip2_path], output_path)

    cmd = [
        "ffmpeg", "-y",
        "-i", str(clip1_path),
        "-i", str(clip2_path),
        "-filter_complex", filter_complex,
        "-map", "[v]", "-map", "[a]",
        str(output_path)
    ]
    subprocess.run(cmd, capture_output=True, check=True)
    return output_path


def concat_videos_ffmpeg(clip_paths, output_path, work_dir=None):
    """直接拼接多个视频"""
    import uuid
    work_dir = Path(work_dir) if work_dir else TEMP_DIR
    concat_file = work_dir / f"concat_{uuid.uuid4().hex[:8]}.txt"
    with open(concat_file, "w", encoding="utf-8") as f:
        for p in clip_paths:
            f.write(f"file '{Path(p).as_posix()}'\n")

    cmd = [
        "ffmpeg", "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", str(concat_file),
        "-c", "copy",
        str(output_path)
    ]
    subprocess.run(cmd, capture_output=True, check=True)
    concat_file.unlink(missing_ok=True)
    return output_path


def burn_subtitles(video_path, srt_path, output_path):
    """将字幕烧录到视频中"""
    srt_path_str = shlex.quote(str(Path(srt_path).resolve()))
    cmd = [
        "ffmpeg", "-y",
        "-i", str(video_path),
        "-vf", f"subtitles={srt_path_str}:force_style='FontName=PingFang SC,FontSize=18,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,Outline=2,Shadow=1,MarginV=30'",
        "-c:a", "copy",
        str(output_path)
    ]
    subprocess.run(cmd, capture_output=True, check=True)
    return output_path


def detect_silence(video_path, silence_threshold=-30, min_silence_duration=1.0):
    """检测视频中的静音片段"""
    cmd = [
        "ffmpeg", "-i", str(video_path),
        "-af", f"silencedetect=noise={silence_threshold}dB:d={min_silence_duration}",
        "-f", "null", "-"
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    
    silence_starts = []
    silence_ends = []
    for line in result.stderr.split("\n"):
        if "silence_start" in line:
            silence_starts.append(float(line.split("silence_start: ")[1].split(" ")[0]))
        if "silence_end" in line:
            silence_ends.append(float(line.split("silence_end: ")[1].split(" ")[0]))

    # 计算有内容的片段 (非静音部分)
    info = get_video_info(video_path)
    total_duration = info["duration"]

    silences = list(zip(silence_starts, silence_ends))
    if len(silence_starts) > len(silence_ends):
        silences.append((silence_starts[-1], total_duration))
    silences.sort(key=lambda x: x[0])

    segments = []
    last_end = 0.0
    for start, end in silences:
        if start > last_end + 0.5:
            segments.append((last_end, start))
        last_end = max(last_end, end)
    if total_duration > last_end + 0.5:
        segments.append((last_end, total_duration))

    return segments


def remove_silence(video_path, output_path):
    """删除视频中的静音片段"""
    segments = detect_silence(video_path)
    if not segments or len(segments) <= 1:
        return video_path

    temp_clips = []
    for i, (start, end) in enumerate(segments):
        clip_path = TEMP_DIR / f"segment_{i}_{os.path.basename(video_path)}"
        cut_segment(video_path, clip_path, start, end)
        temp_clips.append(clip_path)

    result = concat_videos_ffmpeg(temp_clips, output_path)

    for clip in temp_clips:
        clip.unlink(missing_ok=True)

    return output_path
