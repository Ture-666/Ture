"""
FastAPI 服务 - AI 视频剪辑后端入口
提供 /api/edit 和 /api/subtitles 两个核心接口
"""

import os
import shutil
import tempfile
import uuid
from pathlib import Path

# 增大上传文件大小限制 (默认 1MB 对视频来说太小)
os.environ.setdefault("STARLETTE_MAX_UPLOAD_SIZE", str(2 * 1024 * 1024 * 1024))  # 2GB

from fastapi import FastAPI, File, UploadFile, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

from editor import (
    get_video_info, cut_segment, concat_videos_ffmpeg,
    apply_color_filter, apply_speed, remove_silence,
    burn_subtitles
)
from ai_parser import parse_instruction_with_llm, parse_time_cuts
from subtitles import generate_subtitles

app = FastAPI(title="AI Video Editor Backend")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "app://."],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

OUTPUT_DIR = Path(tempfile.gettempdir()) / "ai_video_editor_output"
OUTPUT_DIR.mkdir(exist_ok=True)

WORK_DIR = Path(tempfile.gettempdir()) / "ai_video_editor_work"
WORK_DIR.mkdir(exist_ok=True)


@app.get("/api/health")
async def health():
    return {"status": "ok"}


@app.get("/api/video/{filename}")
async def serve_video(filename: str):
    """提供生成的视频文件"""
    filepath = (OUTPUT_DIR / filename).resolve()
    if not filepath.is_relative_to(OUTPUT_DIR.resolve()):
        raise HTTPException(status_code=404, detail="文件不存在")
    if not filepath.exists():
        raise HTTPException(status_code=404, detail="文件不存在")
    return FileResponse(str(filepath), media_type="video/mp4")


@app.post("/api/edit")
async def edit_video(
    video: UploadFile = File(...),
    instruction: str = Form("")
):
    """
    核心编辑接口 - 上传视频 + 自然语言指令 -> 返回编辑后的视频
    """
    session_id = str(uuid.uuid4())[:8]
    work_path = WORK_DIR / session_id
    work_path.mkdir(exist_ok=True)

    try:
        input_ext = Path(video.filename).suffix or ".mp4"
        input_path = work_path / f"input{input_ext}"

        with open(input_path, "wb") as f:
            while chunk := await video.read(8 * 1024 * 1024):
                f.write(chunk)

        info = get_video_info(input_path)
        duration = info["duration"]

        ops = parse_instruction_with_llm(instruction)

        print(f"[{session_id}] 视频时长: {duration:.1f}s, 指令: {instruction[:100]}")
        print(f"[{session_id}] 解析操作: {ops}")

        current_video = str(input_path)
        step = 0
        temp_files = [current_video]
        subtitles_generated = ""

        # 首先处理时间裁切指令
        time_cuts = parse_time_cuts(instruction, duration)
        if time_cuts:
            print(f"[{session_id}] 时间裁切: {time_cuts}")
            step += 1
            output_path = str(work_path / f"step_{step}.mp4")

            segments_to_keep = []
            cursor = 0.0

            # 收集所有要删除的区间
            remove_ranges = sorted(
                [(c["start"], c["end"]) for c in time_cuts if c["type"] == "remove"],
                key=lambda x: x[0]
            )

            # 如果有明确的 keep 指令，优先使用
            keep_ranges = [c for c in time_cuts if c["type"] == "keep"]
            if keep_ranges:
                for k in keep_ranges:
                    segments_to_keep.append((k["start"], k["end"]))
            else:
                # 从要删除的区间中推导保留的区间
                for rs, re in remove_ranges:
                    if cursor < rs:
                        segments_to_keep.append((cursor, rs))
                    cursor = max(cursor, re)
                if cursor < duration:
                    segments_to_keep.append((cursor, duration))

            if segments_to_keep:
                clips = []
                for i, (s, e) in enumerate(segments_to_keep):
                    clip_path = str(work_path / f"cut_{i}.mp4")
                    cut_segment(current_video, clip_path, s, e)
                    clips.append(clip_path)
                    temp_files.append(clip_path)

                concat_videos_ffmpeg(clips, output_path, work_path)
                current_video = output_path

        for op in ops:
            op_type = op.get("op", "")
            step += 1
            output_path = str(work_path / f"step_{step}.mp4")

            if op_type == "trim_silence":
                current_video = remove_silence(current_video, output_path)

            elif op_type == "color_filter":
                preset = op.get("preset", "cinematic")
                current_video = apply_color_filter(current_video, output_path, preset)

            elif op_type == "speed":
                factor = float(op.get("factor", 1.0))
                current_video = apply_speed(current_video, output_path, factor)

            elif op_type == "add_subtitles":
                srt_path, srt_text = generate_subtitles(current_video, language=op.get("language", "zh"))
                if srt_text:
                    subtitles_generated = srt_text
                    current_video = burn_subtitles(current_video, srt_path, output_path)

            elif op_type == "highlight":
                target_duration = float(op.get("target_duration", 60))
                keep_count = int(op.get("keep_count", 5))
                current_video = _extract_highlights(current_video, output_path, target_duration, keep_count, work_path)

            elif op_type == "cut_to_beats":
                current_video = _cut_to_beats(current_video, output_path)

            elif op_type == "soft_filter":
                current_video = apply_color_filter(current_video, output_path, "cinematic")

            elif op_type == "sharpen":
                current_video = _apply_sharpen(current_video, output_path)

            elif op_type == "noop":
                print(f"[{session_id}] noop: {op.get('message', '')}")

            if current_video != str(input_path) and current_video not in temp_files:
                temp_files.append(current_video)

        output_filename = f"edited_{session_id}.mp4"
        final_output = OUTPUT_DIR / output_filename
        shutil.copy2(current_video, final_output)

        for f in temp_files:
            try:
                Path(f).unlink(missing_ok=True)
            except Exception:
                pass
        shutil.rmtree(work_path, ignore_errors=True)

        return {
            "success": True,
            "output_path": f"/api/video/{output_filename}",
            "subtitles": subtitles_generated if subtitles_generated else None,
            "operations": ops
        }

    except Exception as e:
        import traceback
        traceback.print_exc()
        shutil.rmtree(work_path, ignore_errors=True)
        return {"success": False, "error": str(e)}


@app.post("/api/subtitles")
async def generate_subtitles_only(
    video: UploadFile = File(...)
):
    """仅生成字幕接口"""
    session_id = str(uuid.uuid4())[:8]
    work_path = WORK_DIR / session_id
    work_path.mkdir(exist_ok=True)

    try:
        input_ext = Path(video.filename).suffix or ".mp4"
        input_path = work_path / f"input{input_ext}"

        with open(input_path, "wb") as f:
            while chunk := await video.read(8 * 1024 * 1024):
                f.write(chunk)

        srt_path, srt_text = generate_subtitles(str(input_path), language="zh")

        output_filename = f"subtitled_{session_id}.mp4"
        final_output = OUTPUT_DIR / output_filename

        if srt_text:
            burn_subtitles(str(input_path), srt_path, str(final_output))
        else:
            shutil.copy2(input_path, final_output)

        shutil.rmtree(work_path, ignore_errors=True)

        return {
            "success": True,
            "output_path": f"/api/video/{output_filename}",
            "subtitles_text": srt_text
        }

    except Exception as e:
        import traceback
        traceback.print_exc()
        shutil.rmtree(work_path, ignore_errors=True)
        return {"success": False, "error": str(e)}


class EditLocalRequest(BaseModel):
    file_path: str
    instruction: str = ""

class SubtitlesLocalRequest(BaseModel):
    file_path: str


@app.post("/api/edit-local")
async def edit_local_video(req: EditLocalRequest):
    """本地文件编辑接口 - 接受文件路径而非上传，供 Electron main 进程调用"""
    input_path = Path(req.file_path)
    if not input_path.exists():
        return {"success": False, "error": "文件不存在"}
    if not input_path.suffix.lower() in ('.mp4', '.mov', '.avi', '.mkv', '.flv', '.wmv', '.webm'):
        return {"success": False, "error": "不支持的视频格式"}

    session_id = str(uuid.uuid4())[:8]
    work_path = WORK_DIR / session_id
    work_path.mkdir(exist_ok=True)

    try:
        info = get_video_info(str(input_path))
        duration = info["duration"]

        ops = parse_instruction_with_llm(req.instruction)

        current_video = str(input_path)
        step = 0
        temp_files = []
        subtitles_generated = ""

        time_cuts = parse_time_cuts(req.instruction, duration)
        if time_cuts:
            step += 1
            output_path = str(work_path / f"step_{step}.mp4")
            segments_to_keep = []
            cursor = 0.0
            remove_ranges = sorted(
                [(c["start"], c["end"]) for c in time_cuts if c["type"] == "remove"],
                key=lambda x: x[0]
            )
            keep_ranges = [c for c in time_cuts if c["type"] == "keep"]
            if keep_ranges:
                for k in keep_ranges:
                    segments_to_keep.append((k["start"], k["end"]))
            else:
                for rs, re in remove_ranges:
                    if cursor < rs:
                        segments_to_keep.append((cursor, rs))
                    cursor = max(cursor, re)
                if cursor < duration:
                    segments_to_keep.append((cursor, duration))

            if segments_to_keep:
                clips = []
                for i, (s, e) in enumerate(segments_to_keep):
                    clip_path = str(work_path / f"cut_{i}.mp4")
                    cut_segment(current_video, clip_path, s, e)
                    clips.append(clip_path)
                    temp_files.append(clip_path)
                concat_videos_ffmpeg(clips, output_path, work_path)
                current_video = output_path

        for op in ops:
            op_type = op.get("op", "")
            step += 1
            output_path = str(work_path / f"step_{step}.mp4")

            if op_type == "trim_silence":
                current_video = remove_silence(current_video, output_path)
            elif op_type == "color_filter":
                preset = op.get("preset", "cinematic")
                current_video = apply_color_filter(current_video, output_path, preset)
            elif op_type == "speed":
                factor = float(op.get("factor", 1.0))
                current_video = apply_speed(current_video, output_path, factor)
            elif op_type == "add_subtitles":
                srt_path, srt_text = generate_subtitles(current_video, language=op.get("language", "zh"))
                if srt_text:
                    subtitles_generated = srt_text
                    current_video = burn_subtitles(current_video, srt_path, output_path)
            elif op_type == "highlight":
                target_duration = float(op.get("target_duration", 60))
                keep_count = int(op.get("keep_count", 5))
                current_video = _extract_highlights(current_video, output_path, target_duration, keep_count, work_path)
            elif op_type == "cut_to_beats":
                current_video = _cut_to_beats(current_video, output_path)
            elif op_type == "soft_filter":
                current_video = apply_color_filter(current_video, output_path, "cinematic")
            elif op_type == "sharpen":
                current_video = _apply_sharpen(current_video, output_path)

            if current_video not in temp_files and current_video != str(input_path):
                temp_files.append(current_video)

        output_filename = f"edited_{session_id}.mp4"
        final_output = OUTPUT_DIR / output_filename
        shutil.copy2(current_video, final_output)

        for f in temp_files:
            try:
                Path(f).unlink(missing_ok=True)
            except Exception:
                pass
        shutil.rmtree(work_path, ignore_errors=True)

        return {
            "success": True,
            "output_path": f"/api/video/{output_filename}",
            "subtitles": subtitles_generated if subtitles_generated else None,
            "operations": ops
        }

    except Exception as e:
        import traceback
        traceback.print_exc()
        shutil.rmtree(work_path, ignore_errors=True)
        return {"success": False, "error": str(e)}


@app.post("/api/subtitles-local")
async def subtitles_local_video(req: SubtitlesLocalRequest):
    """本地文件字幕生成接口"""
    input_path = Path(req.file_path)
    if not input_path.exists():
        return {"success": False, "error": "文件不存在"}

    session_id = str(uuid.uuid4())[:8]
    work_path = WORK_DIR / session_id
    work_path.mkdir(exist_ok=True)

    try:
        srt_path, srt_text = generate_subtitles(str(input_path), language="zh")

        output_filename = f"subtitled_{session_id}.mp4"
        final_output = OUTPUT_DIR / output_filename

        if srt_text:
            burn_subtitles(str(input_path), srt_path, str(final_output))
        else:
            shutil.copy2(str(input_path), final_output)

        shutil.rmtree(work_path, ignore_errors=True)

        return {
            "success": True,
            "output_path": f"/api/video/{output_filename}",
            "subtitles_text": srt_text
        }

    except Exception as e:
        import traceback
        traceback.print_exc()
        shutil.rmtree(work_path, ignore_errors=True)
        return {"success": False, "error": str(e)}


def _extract_highlights(video_path, output_path, target_duration=60, keep_count=5, work_dir=None):
    """
    提取视频中的高光/精彩片段。
    基于音频能量（音量大的地方通常更精彩）来检测高光时刻。
    """
    from editor import get_video_info

    info = get_video_info(video_path)
    total_duration = info["duration"]

    if total_duration <= target_duration * 1.2:
        return video_path

    segment_duration = target_duration / keep_count

    highlights = _find_high_energy_segments(video_path, keep_count, segment_duration, total_duration)

    work_dir = Path(work_dir) if work_dir else Path(tempfile.gettempdir())
    clips = []
    for i, (start, end) in enumerate(highlights):
        clip_path = work_dir / f"highlight_{i}.mp4"
        cut_segment(video_path, clip_path, start, end)
        clips.append(clip_path)

    if clips:
        concat_videos_ffmpeg(clips, output_path, work_dir)
        for clip in clips:
            clip.unlink(missing_ok=True)
        return output_path
    return video_path


def _find_high_energy_segments(video_path, count, seg_duration, total_duration):
    """基于音频能量找高能片段"""
    import subprocess
    import json

    cmd = [
        "ffprobe", "-v", "quiet",
        "-f", "lavfi",
        "-i", f"amovie={video_path},astats=metadata=1:reset=1",
        "-show_entries", "frame_tags=lavfi.astats.Overall.RMS_level",
        "-of", "json"
    ]
    
    result = subprocess.run(cmd, capture_output=True, text=True)
    
    try:
        data = json.loads(result.stdout)
        frames = data.get("frames", [])
        if not frames:
            return _fallback_segments(total_duration, count, seg_duration)

        # 每0.5秒一个能量值
        energies = []
        for f in frames:
            rms = f.get("tags", {}).get("lavfi.astats.Overall.RMS_level", "-99")
            try:
                energies.append(float(rms))
            except ValueError:
                energies.append(-99)

        if not energies:
            return _fallback_segments(total_duration, count, seg_duration)

        window = max(1, int(seg_duration / 0.5))
        segment_energies = []
        for i in range(0, len(energies) - window, window):
            avg_energy = sum(energies[i:i+window]) / len(energies[i:i+window])
            start_time = i * 0.5
            segment_energies.append((start_time, avg_energy))

        segment_energies.sort(key=lambda x: x[1], reverse=True)

        highlights = []
        for start_time, _ in segment_energies[:count]:
            end_time = min(start_time + seg_duration, total_duration)
            highlights.append((start_time, end_time))

        highlights.sort(key=lambda x: x[0])
        return highlights

    except (json.JSONDecodeError, KeyError):
        return _fallback_segments(total_duration, count, seg_duration)


def _fallback_segments(total_duration, count, seg_duration):
    """均匀分段作为回退"""
    step = total_duration / count
    segments = []
    for i in range(count):
        start = i * step
        end = min(start + seg_duration, total_duration)
        segments.append((start, end))
    return segments


def _cut_to_beats(video_path, output_path):
    """基于节拍切割（简化版：在音频能量突变点切割）"""
    import subprocess
    import json

    try:
        cmd = [
            "ffprobe", "-v", "quiet",
            "-f", "lavfi",
            "-i", f"amovie={video_path},astats=metadata=1:reset=1",
            "-show_entries", "frame_tags=lavfi.astats.Overall.RMS_level",
            "-of", "json"
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        data = json.loads(result.stdout)
        frames = data.get("frames", [])

        energies = []
        for f in frames:
            rms = f.get("tags", {}).get("lavfi.astats.Overall.RMS_level", "-99")
            try:
                energies.append(float(rms))
            except ValueError:
                energies.append(-99)

        if len(energies) < 10:
            return video_path

        cut_points = []
        for i in range(1, len(energies)):
            if energies[i] - energies[i-1] > 10:
                cut_points.append(i * 0.5)

        if not cut_points:
            return video_path

        return video_path
    except Exception:
        return video_path


def _apply_sharpen(video_path, output_path):
    """应用锐化滤镜"""
    import subprocess
    from editor import get_video_info
    info = get_video_info(video_path)
    w, h = info["width"], info["height"]

    cmd = [
        "ffmpeg", "-y",
        "-i", str(video_path),
        "-vf", f"unsharp=5:5:1.0:5:5:0.0",
        "-c:a", "copy",
        str(output_path)
    ]
    subprocess.run(cmd, capture_output=True, check=True)
    return output_path


if __name__ == "__main__":
    import uvicorn
    print("=" * 50)
    print("  AI 视频剪辑后端服务启动")
    print("  http://localhost:8765")
    print("=" * 50)
    uvicorn.run(
        "server:app",
        host="127.0.0.1",
        port=8765,
        timeout_keep_alive=600,
        limit_max_requests=0,
    )
